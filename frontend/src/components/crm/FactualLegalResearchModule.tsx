"use client";

import React, { useState, useEffect, useRef, useCallback } from "react";
import { useCRM } from "@/contexts/CRMContext";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { apiBase, getAuthHeadersAsync } from "@/lib/config";
import { v4 as uuidv4 } from "uuid";
import { saveHistoryItem } from "@/lib/historyStorage";

// ============================================================================
// Types for Factual Legal Research Algorithm V3
// ============================================================================

type QueryType = "BINARY" | "FACTUAL" | "PROCESS" | "TEMPORAL" | "IMPLICIT_BINARY";

interface ConversationAnchor {
  topic: string;
  stage: string | null;
  key_facts: string[];
  absent: string[];
  query_count: number;
}

interface Citation {
  case_name: string;
  court: string;
  year: number;
  ratio: string;
}

interface FollowUp {
  type: "EXTENDED" | "ADJACENT" | "SOLUTION";
  question: string;
}

interface Message {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  timestamp: number;
  query_type?: QueryType;
  citations?: Citation[];
  followups?: FollowUp[];
  domain?: string;
  citation_required?: boolean;
}

interface ResearchThread {
  id: string;
  title: string;
  messages: Message[];
  anchor: ConversationAnchor;
  timestamp: number;
}

// ============================================================================
// Algorithm Constants
// ============================================================================

const QUERY_MARKERS = {
  binary: ["does", "can", "is", "whether", "eligible", "maintainable", "allowed", "permitted", "valid", "possible"],
  factual: ["what", "which", "who", "where", "threshold", "limit", "amount"],
  process: ["how", "steps", "procedure", "process", "method"],
  temporal: ["when", "timeline", "deadline", "limitation", "period"]
};

const CONTINUATION_MARKERS = [
  "what to do", "what next", "then", "if denied", "if rejected",
  "it's", "its", "that", "this", "and", "but", "however", "also"
];

const STAGE_MARKERS: Record<string, string> = {
  "denied": "rejected",
  "rejected": "rejected",
  "granted": "granted",
  "filed": "pending",
  "HC": "HC_level",
  "High Court": "HC_level",
  "SC": "SC_level",
  "Supreme Court": "SC_level",
  "SLP": "SLP_filed",
  "appeal": "appeal_pending"
};

const DOMAINS: Record<string, string[]> = {
  "IBC": ["insolvency", "CIRP", "NCLT", "creditor", "Section 7", "Section 9"],
  "TRADEMARK": ["trademark", "passing off", "mark", "brand", "infringement"],
  "CRIMINAL": ["IPC", "CrPC", "bail", "FIR", "arrest", "custody", "498A"],
  "FAMILY": ["divorce", "maintenance", "custody", "HMA", "dowry"],
  "CIVIL": ["suit", "CPC", "decree", "injunction", "damages"],
  "CONSTITUTIONAL": ["Article", "writ", "fundamental right", "PIL"],
  "PROPERTY": ["land", "title", "deed", "possession", "mutation"],
  "CORPORATE": ["company", "director", "shareholder", "Companies Act"],
  "LABOUR": ["termination", "gratuity", "PF", "Industrial Disputes"],
  "TAXATION": ["GST", "Income Tax", "assessment", "demand"]
};

// ============================================================================
// Algorithm Functions (Client-side helpers)
// ============================================================================

function classifyQueryIntent(query: string): QueryType {
  const lowerQuery = query.toLowerCase();

  for (const marker of QUERY_MARKERS.binary) {
    if (lowerQuery.includes(marker)) return "BINARY";
  }
  for (const marker of QUERY_MARKERS.factual) {
    if (lowerQuery.includes(marker)) return "FACTUAL";
  }
  for (const marker of QUERY_MARKERS.process) {
    if (lowerQuery.includes(marker)) return "PROCESS";
  }
  for (const marker of QUERY_MARKERS.temporal) {
    if (lowerQuery.includes(marker)) return "TEMPORAL";
  }

  // Check for implicit binary (contains amounts or dates)
  if (/\d+/.test(query)) return "IMPLICIT_BINARY";

  return "FACTUAL";
}

function detectDomain(query: string): string {
  const lowerQuery = query.toLowerCase();
  let maxScore = 0;
  let detectedDomain = "GENERAL";

  for (const [domain, keywords] of Object.entries(DOMAINS)) {
    const score = keywords.filter(k => lowerQuery.includes(k.toLowerCase())).length;
    if (score > maxScore) {
      maxScore = score;
      detectedDomain = domain;
    }
  }

  return detectedDomain;
}

function isContinuation(query: string, hasAnchor: boolean): boolean {
  if (!hasAnchor) return false;

  const lowerQuery = query.toLowerCase();
  const markerCount = CONTINUATION_MARKERS.filter(m => lowerQuery.includes(m)).length;

  // Check if query has a complete legal subject
  const hasFullSubject = Object.values(DOMAINS).flat().some(k =>
    lowerQuery.includes(k.toLowerCase())
  );

  return markerCount >= 1 && !hasFullSubject;
}

function resolveQuery(query: string, anchor: ConversationAnchor): string {
  if (!anchor.topic) return query;

  let resolved = query;

  // Pronoun replacement
  resolved = resolved.replace(/\bit's\b/gi, anchor.topic);
  resolved = resolved.replace(/\bits\b/gi, `${anchor.topic}'s`);
  resolved = resolved.replace(/\bthat\b/gi, anchor.topic);

  // Subject injection for queries lacking subject
  const lacksSubject = !Object.values(DOMAINS).flat().some(k =>
    resolved.toLowerCase().includes(k.toLowerCase())
  );

  if (lacksSubject && anchor.topic) {
    resolved = `${resolved} regarding ${anchor.topic}`;
  }

  // Stage append
  if (anchor.stage) {
    resolved = `${resolved} at ${anchor.stage} stage`;
  }

  return resolved;
}

function updateAnchor(
  query: string,
  prevAnchor: ConversationAnchor,
  isContinuationQuery: boolean
): ConversationAnchor {
  const newAnchor: ConversationAnchor = { ...prevAnchor };
  newAnchor.query_count = prevAnchor.query_count + 1;

  // Update topic
  if (!isContinuationQuery) {
    // Extract topic from query
    const words = query.toLowerCase().split(/\s+/);
    const legalTerms = Object.values(DOMAINS).flat().map(t => t.toLowerCase());
    const topicWords = words.filter(w => legalTerms.includes(w) || w.length > 3);
    if (topicWords.length > 0) {
      newAnchor.topic = topicWords.slice(0, 4).join(" ");
    }
  }

  // Update stage
  for (const [marker, stage] of Object.entries(STAGE_MARKERS)) {
    if (query.toLowerCase().includes(marker.toLowerCase())) {
      newAnchor.stage = stage;
      break;
    }
  }

  // Update key facts (append new ones)
  const newFacts = query.match(/\b(Section \d+[A-Z]?|Article \d+|Rs\.? \d+|[A-Z]{2,})\b/g) || [];
  newAnchor.key_facts = [...new Set([...prevAnchor.key_facts, ...newFacts])];

  return newAnchor;
}

function citationRequired(queryCount: number): boolean {
  return queryCount % 2 === 1; // Odd queries require citation
}

// ============================================================================
// Format Content Helper
// ============================================================================

function formatContent(content: string, fontSize: number = 14): React.ReactNode {
  if (!content) return null;

  const processInlineFormatting = (text: string): React.ReactNode[] => {
    const result: React.ReactNode[] = [];
    let remaining = text;
    let keyIndex = 0;

    while (remaining.length > 0) {
      const boldStart = remaining.indexOf('**');
      if (boldStart === -1) {
        if (remaining) {
          result.push(<span key={keyIndex++}>{remaining}</span>);
        }
        break;
      }

      if (boldStart > 0) {
        result.push(<span key={keyIndex++}>{remaining.slice(0, boldStart)}</span>);
      }

      const boldEnd = remaining.indexOf('**', boldStart + 2);
      if (boldEnd === -1) {
        result.push(<span key={keyIndex++}>{remaining.slice(boldStart + 2)}</span>);
        break;
      }

      const boldText = remaining.slice(boldStart + 2, boldEnd);
      result.push(<strong key={keyIndex++} className="font-semibold">{boldText}</strong>);
      remaining = remaining.slice(boldEnd + 2);
    }

    return result;
  };

  const lines = content.split('\n');
  const elements: React.ReactNode[] = [];

  lines.forEach((line, lineIndex) => {
    if (!line.trim()) {
      elements.push(<div key={`space-${lineIndex}`} className="h-2" />);
      return;
    }

    // Headings
    const h3Match = line.match(/^###\s+(.+)$/);
    if (h3Match) {
      elements.push(
        <h3 key={lineIndex} className="font-bold text-neutral-900 dark:text-white mt-4 mb-2" style={{ fontSize: fontSize + 2 }}>
          {h3Match[1].replace(/\*\*/g, '')}
        </h3>
      );
      return;
    }

    const h2Match = line.match(/^##\s+(.+)$/);
    if (h2Match) {
      elements.push(
        <h2 key={lineIndex} className="font-bold text-neutral-900 dark:text-white mt-4 mb-2" style={{ fontSize: fontSize + 4 }}>
          {h2Match[1].replace(/\*\*/g, '')}
        </h2>
      );
      return;
    }

    // Bullet points
    const bulletMatch = line.match(/^[-•]\s+(.+)$/);
    if (bulletMatch) {
      elements.push(
        <div key={lineIndex} className="flex gap-2 ml-2 my-1">
          <span className="text-neutral-400">•</span>
          <span>{processInlineFormatting(bulletMatch[1])}</span>
        </div>
      );
      return;
    }

    // Numbered list
    const numberedMatch = line.match(/^(\d+)[.)]\s+(.+)$/);
    if (numberedMatch) {
      elements.push(
        <div key={lineIndex} className="flex gap-2 ml-2 my-1">
          <span className="text-neutral-500 min-w-[1.5rem]">{numberedMatch[1]}.</span>
          <span>{processInlineFormatting(numberedMatch[2])}</span>
        </div>
      );
      return;
    }

    // Regular paragraph
    elements.push(
      <p key={lineIndex} className="my-1 leading-relaxed">
        {processInlineFormatting(line)}
      </p>
    );
  });

  return <div style={{ fontSize }}>{elements}</div>;
}

// ============================================================================
// Main Component
// ============================================================================

export default function FactualLegalResearchModule() {
  const { selectedClientId, loadedHistoryItem } = useCRM();
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [thread, setThread] = useState<ResearchThread | null>(null);
  const [streamingText, setStreamingText] = useState("");
  const [isTyping, setIsTyping] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const typingIntervalRef = useRef<NodeJS.Timeout | null>(null);

  // Font size control
  const [fontSize, setFontSize] = useState(14);

  // Create empty anchor
  const createEmptyAnchor = (): ConversationAnchor => ({
    topic: "",
    stage: null,
    key_facts: [],
    absent: [],
    query_count: 0
  });

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [thread?.messages, streamingText]);

  useEffect(() => {
    return () => {
      if (typingIntervalRef.current) {
        clearInterval(typingIntervalRef.current);
      }
    };
  }, []);

  // Load from history
  useEffect(() => {
    if (loadedHistoryItem && loadedHistoryItem.tool === "factual_research" && loadedHistoryItem.data) {
      if (loading || isTyping) return;

      const loadedThread: ResearchThread = {
        id: loadedHistoryItem.id,
        title: loadedHistoryItem.title,
        messages: loadedHistoryItem.data.messages || [],
        anchor: loadedHistoryItem.data.anchor || createEmptyAnchor(),
        timestamp: typeof loadedHistoryItem.timestamp === "string"
          ? new Date(loadedHistoryItem.timestamp).getTime()
          : loadedHistoryItem.timestamp || Date.now(),
      };
      setThread(loadedThread);
    }
  }, [loadedHistoryItem, loading, isTyping]);

  const typeText = (fullText: string, onComplete: () => void) => {
    setIsTyping(true);
    setStreamingText("");
    let index = 0;
    const chunkSize = 4;
    const speed = 12;

    typingIntervalRef.current = setInterval(() => {
      if (index < fullText.length) {
        const nextIndex = Math.min(index + chunkSize, fullText.length);
        setStreamingText(fullText.substring(0, nextIndex));
        index = nextIndex;
      } else {
        if (typingIntervalRef.current) {
          clearInterval(typingIntervalRef.current);
        }
        setIsTyping(false);
        setStreamingText("");
        onComplete();
      }
    }, speed);
  };

  const saveThread = (threadToSave: ResearchThread) => {
    const firstUserMsg = threadToSave.messages.find(m => m.role === "user");
    const title = firstUserMsg?.content.substring(0, 60) || threadToSave.title;

    saveHistoryItem({
      id: threadToSave.id,
      title: title,
      tool: "factual_research",
      type: "factual_research",
      scope: selectedClientId ? `client:${selectedClientId}` : "general",
      timestamp: threadToSave.timestamp,
      preview: threadToSave.messages[threadToSave.messages.length - 1]?.content.substring(0, 200) || "",
      data: {
        messages: threadToSave.messages,
        anchor: threadToSave.anchor,
      },
    });

    if (typeof window !== "undefined") {
      window.dispatchEvent(new Event("historyRefresh"));
    }
  };

  async function handleSubmit() {
    if (!query.trim() || loading || isTyping) return;

    const userQuery = query.trim();
    setQuery("");
    setLoading(true);
    setError(null);

    // Get or create anchor
    const prevAnchor = thread?.anchor || createEmptyAnchor();

    // Algorithm 8: Check if continuation
    const isContinuationQuery = isContinuation(userQuery, !!prevAnchor.topic);

    // Resolve query with context
    const resolvedQuery = isContinuationQuery
      ? resolveQuery(userQuery, prevAnchor)
      : userQuery;

    // Update anchor
    const newAnchor = updateAnchor(userQuery, prevAnchor, isContinuationQuery);

    // Algorithm 1: Classify intent
    const queryType = classifyQueryIntent(resolvedQuery);

    // Algorithm 6: Detect domain
    const domain = detectDomain(resolvedQuery);

    // Algorithm 3: Check if citation required
    const needsCitation = citationRequired(newAnchor.query_count);

    const userMessage: Message = {
      id: uuidv4(),
      role: "user",
      content: userQuery,
      timestamp: Date.now(),
      query_type: queryType,
      domain: domain,
      citation_required: needsCitation,
    };

    const currentThreadId = thread?.id || uuidv4();

    const updatedThread: ResearchThread = thread || {
      id: currentThreadId,
      title: userQuery.substring(0, 60),
      messages: [],
      anchor: createEmptyAnchor(),
      timestamp: Date.now(),
    };

    updatedThread.messages = [...updatedThread.messages, userMessage];
    updatedThread.anchor = newAnchor;
    setThread({ ...updatedThread });

    try {
      // Call backend API for Factual Legal Research V3
      const url = `${apiBase}/api/v1/factual-research/`;
      const headers = await getAuthHeadersAsync();

      const response = await fetch(url, {
        method: "POST",
        headers,
        body: JSON.stringify({
          query: userQuery,
          resolved_query: resolvedQuery,
          client_id: selectedClientId || null,
          thread_id: currentThreadId,
          anchor: newAnchor,
          query_type: queryType,
          domain: domain,
          citation_required: needsCitation,
        }),
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.detail || `HTTP ${response.status}`);
      }

      const data = await response.json();
      const answer = data.answer || data.result || "";

      if (!answer) throw new Error("Empty response received");

      setLoading(false);

      typeText(answer, () => {
        const assistantMessage: Message = {
          id: data.id || uuidv4(),
          role: "assistant",
          content: answer,
          timestamp: Date.now(),
          query_type: queryType,
          citations: data.citations || [],
          followups: data.followups || data.followup_questions?.map((q: string, i: number) => ({
            type: i === 0 ? "EXTENDED" : i === 1 ? "ADJACENT" : "SOLUTION",
            question: q
          })) || [],
          domain: domain,
        };

        const finalThread = {
          ...updatedThread,
          messages: [...updatedThread.messages, assistantMessage],
          anchor: data.anchor || newAnchor,
        };
        setThread(finalThread);
        saveThread(finalThread);
      });

    } catch (error: any) {
      console.error("[Factual Research] Error:", error);
      setError(error.message || "Research failed");
      updatedThread.messages = updatedThread.messages.slice(0, -1);
      setThread({ ...updatedThread });
      setLoading(false);
    }
  }

  function startNewThread() {
    if (typingIntervalRef.current) {
      clearInterval(typingIntervalRef.current);
    }
    setThread(null);
    setQuery("");
    setError(null);
    setStreamingText("");
    setIsTyping(false);
  }

  function handleFollowupClick(followup: FollowUp) {
    setQuery(followup.question);
  }

  // Get follow-up type color
  const getFollowupTypeColor = (type: string) => {
    switch (type) {
      case "EXTENDED": return "bg-blue-100 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300";
      case "ADJACENT": return "bg-purple-100 dark:bg-purple-900/30 text-purple-700 dark:text-purple-300";
      case "SOLUTION": return "bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-300";
      default: return "bg-neutral-100 dark:bg-neutral-800 text-neutral-600 dark:text-neutral-400";
    }
  };

  return (
    <div className="flex flex-col h-full relative bg-white dark:bg-black selection:bg-neutral-300 dark:selection:bg-neutral-600">
      {/* Header - minimal */}
      {thread && (
        <div className="flex items-center justify-end px-4 py-2 border-b border-neutral-200 dark:border-neutral-800">
          <Button
            variant="ghost"
            size="sm"
            onClick={startNewThread}
            className="h-8 px-3 text-sm text-neutral-600 dark:text-neutral-300 hover:text-neutral-900 dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-neutral-800 rounded-lg"
          >
            New
          </Button>
        </div>
      )}

      {/* Messages Container */}
      <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4 bg-white dark:bg-black" style={{ paddingBottom: '100px' }}>
        {!thread && !loading && (
          <div className="flex items-center justify-center h-full">
            <p className="text-sm text-neutral-400 dark:text-neutral-500">Ask a legal research question</p>
          </div>
        )}

        {thread && thread.messages.map((message) => (
          <div
            key={message.id}
            className={`flex ${message.role === "user" ? "justify-end" : "justify-start"}`}
          >
            <div
              className={`max-w-[85%] ${
                message.role === "user"
                  ? "bg-neutral-800 dark:bg-neutral-700 text-white rounded-2xl rounded-br-md px-4 py-2.5"
                  : "bg-neutral-50 dark:bg-neutral-900 text-neutral-800 dark:text-neutral-100 rounded-2xl rounded-bl-md px-4 py-3"
              }`}
            >
              {message.role === "user" ? (
                <div className="whitespace-pre-wrap leading-relaxed" style={{ fontSize }}>
                  {message.content}
                </div>
              ) : (
                <div className="leading-relaxed">
                  {formatContent(message.content, fontSize)}
                </div>
              )}

              {/* Citations */}
              {message.citations && message.citations.length > 0 && (
                <div className="mt-3 pt-2 border-t border-neutral-200 dark:border-neutral-700">
                  <p className="text-[10px] font-medium text-neutral-400 dark:text-neutral-500 mb-1.5">
                    Cited Authority
                  </p>
                  <div className="space-y-1">
                    {message.citations.map((citation, idx) => (
                      <div key={idx} className="text-[11px] text-neutral-600 dark:text-neutral-400 bg-neutral-50 dark:bg-neutral-800 px-2 py-1 rounded">
                        <span className="font-medium">{citation.case_name}</span>
                        <span className="text-neutral-400 dark:text-neutral-500"> ({citation.court}, {citation.year})</span>
                        {citation.ratio && (
                          <span className="block mt-0.5 text-neutral-500 dark:text-neutral-400 italic">
                            {citation.ratio}
                          </span>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Follow-up questions (Algorithm 9) */}
              {message.followups && message.followups.length > 0 && (
                <div className="mt-3 pt-2 border-t border-neutral-200 dark:border-neutral-700">
                  <p className="text-[10px] font-medium text-neutral-400 dark:text-neutral-500 mb-2">
                    You may also want to know:
                  </p>
                  <div className="space-y-1.5">
                    {message.followups.map((followup, idx) => (
                      <button
                        key={idx}
                        onClick={() => handleFollowupClick(followup)}
                        className="w-full text-left flex items-start gap-2 p-2 bg-neutral-50 dark:bg-neutral-800 hover:bg-neutral-100 dark:hover:bg-neutral-700 rounded-lg transition-colors group"
                      >
                        <span className={`text-[9px] px-1.5 py-0.5 rounded shrink-0 mt-0.5 ${getFollowupTypeColor(followup.type)}`}>
                          {followup.type === "EXTENDED" ? "Deeper" : followup.type === "ADJACENT" ? "Related" : "Action"}
                        </span>
                        <span className="text-xs text-neutral-600 dark:text-neutral-300 group-hover:text-neutral-900 dark:group-hover:text-white">
                          {followup.question}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        ))}

        {/* Streaming text */}
        {isTyping && streamingText && (
          <div className="flex justify-start">
            <div className="max-w-[85%] bg-neutral-50 dark:bg-neutral-900 text-neutral-800 dark:text-neutral-100 rounded-2xl rounded-bl-md px-4 py-3">
              <div className="whitespace-pre-wrap leading-relaxed">
                {formatContent(streamingText, fontSize)}
                <span className="inline-block w-1.5 h-4 bg-neutral-500 dark:bg-neutral-400 ml-0.5 animate-pulse" />
              </div>
            </div>
          </div>
        )}

        {/* Loading animation */}
        {loading && !isTyping && (
          <div className="flex justify-start">
            <div className="bg-neutral-50 dark:bg-neutral-900 rounded-2xl rounded-bl-md px-4 py-3">
              <div className="flex gap-1">
                <div className="w-2 h-2 rounded-full bg-neutral-400 dark:bg-neutral-500 animate-pulse" style={{ animationDelay: '0ms' }}></div>
                <div className="w-2 h-2 rounded-full bg-neutral-400 dark:bg-neutral-500 animate-pulse" style={{ animationDelay: '150ms' }}></div>
                <div className="w-2 h-2 rounded-full bg-neutral-400 dark:bg-neutral-500 animate-pulse" style={{ animationDelay: '300ms' }}></div>
              </div>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Error Display */}
      {error && (
        <div className="absolute bottom-24 left-4 right-4 z-20 max-w-4xl mx-auto">
          <div className="bg-white dark:bg-neutral-800 text-neutral-600 dark:text-neutral-300 px-4 py-3 rounded-xl text-sm border border-neutral-300 dark:border-neutral-600">
            {error}
          </div>
        </div>
      )}

      {/* Input Area - Full Bottom */}
      <div className="absolute bottom-0 left-0 right-0 bg-white dark:bg-neutral-900 border-t border-neutral-200 dark:border-neutral-800 p-4">
        <div className="flex items-end gap-3">
          <Textarea
            placeholder="Ask a legal research question..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="flex-1 min-h-[48px] max-h-[140px] text-sm resize-none border border-neutral-300 dark:border-neutral-600 rounded-lg bg-white dark:bg-neutral-800 focus-visible:ring-1 focus-visible:ring-neutral-400 text-neutral-800 dark:text-neutral-100 placeholder:text-neutral-400 dark:placeholder:text-neutral-400 px-3 py-2"
            disabled={loading || isTyping}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                if (query.trim() && !loading && !isTyping) {
                  handleSubmit();
                }
              }
            }}
          />
          <Button
            onClick={handleSubmit}
            disabled={loading || isTyping || !query.trim()}
            size="sm"
            className="h-10 px-4 bg-neutral-800 dark:bg-neutral-600 hover:bg-neutral-700 dark:hover:bg-neutral-500 text-white rounded-lg disabled:opacity-30 transition-all"
          >
            Send
          </Button>
        </div>
      </div>
    </div>
  );
}
