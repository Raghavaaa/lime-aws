"use client";

import React, { useState, useEffect, useRef, useCallback } from "react";
import { Send, User, RotateCcw, Minus, Plus, Scale } from "lucide-react";
import { useCRM } from "@/contexts/CRMContext";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { apiBase, getAuthHeadersAsync } from "@/lib/config";
import { v4 as uuidv4 } from "uuid";
import { saveHistoryItem } from "@/lib/historyStorage";
import JudgmentViewer from "./JudgmentViewer";

type ResearchMode = "general" | "case_discussion" | "case_research_2" | "case_research_3" | "research_gen";

interface Citation {
  case_name: string;
  year?: number;
  citation: string;
  court?: string;
  principle?: string;
}

interface Message {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  timestamp: number;
  citations?: Citation[];
  followup_questions?: string[];
}

interface Judgment {
  doc_id: string;
  title: string;
  court: string;
  date: string;
  citation: string;
  headline: string;
  snippet: string;
  full_text?: string;
  word_count?: number;
  indiakanoon_url?: string;
  relevance_score?: number;
}

interface ResearchThread {
  id: string;
  title: string;
  messages: Message[];
  thread_id?: string;
  session_id?: string;
  timestamp: number;
  mode: ResearchMode;
  currentHint?: string;
  is_complete?: boolean;
  // UDRHE-specific fields
  stage_number?: number;
  stage_name?: string;
  decision_dimensions?: Record<string, any>;
  decision_voids?: Array<any>;
  hinges?: Array<any>;
  strategies?: Array<any>;
  min_words?: number;
  is_critical?: boolean;
  // TCRE-specific fields
  iteration?: number;
  max_iterations?: number;
  dimensions_status?: Record<string, string>;
  facts_extracted?: Array<any>;
  has_converged?: boolean;
  // Research Gen specific fields
  research_gen_stage?: string;
  progress_percent?: number;
  decomposition?: any;
}

// Format content: convert markdown to proper HTML formatting
function formatContent(content: string, fontSize: number = 14): React.ReactNode {
  if (!content) return null;

  // Helper to process inline bold formatting
  const processInlineFormatting = (text: string): React.ReactNode[] => {
    const result: React.ReactNode[] = [];
    let remaining = text;
    let keyIndex = 0;

    while (remaining.length > 0) {
      const boldStart = remaining.indexOf('**');
      if (boldStart === -1) {
        // No more bold markers, add remaining text
        if (remaining) {
          result.push(<span key={keyIndex++}>{remaining}</span>);
        }
        break;
      }

      // Add text before bold marker
      if (boldStart > 0) {
        result.push(<span key={keyIndex++}>{remaining.slice(0, boldStart)}</span>);
      }

      // Find closing bold marker
      const boldEnd = remaining.indexOf('**', boldStart + 2);
      if (boldEnd === -1) {
        // No closing marker, add rest as plain text (without the opening **)
        result.push(<span key={keyIndex++}>{remaining.slice(boldStart + 2)}</span>);
        break;
      }

      // Extract bold text and add as strong element
      const boldText = remaining.slice(boldStart + 2, boldEnd);
      result.push(<strong key={keyIndex++} className="font-semibold">{boldText}</strong>);

      // Continue with remaining text after closing **
      remaining = remaining.slice(boldEnd + 2);
    }

    return result;
  };

  // Split by lines to handle paragraphs and headings
  const lines = content.split('\n');
  const elements: React.ReactNode[] = [];

  lines.forEach((line, lineIndex) => {
    // Skip empty lines but add spacing
    if (!line.trim()) {
      elements.push(<div key={`space-${lineIndex}`} className="h-2" />);
      return;
    }

    // Check for headings (### Heading) - remove any ** from heading text
    const h3Match = line.match(/^###\s+(.+)$/);
    if (h3Match) {
      const headingText = h3Match[1].replace(/\*\*/g, '');
      elements.push(
        <h3 key={lineIndex} className="font-bold text-neutral-900 dark:text-white mt-4 mb-2" style={{ fontSize: fontSize + 2 }}>
          {headingText}
        </h3>
      );
      return;
    }

    const h2Match = line.match(/^##\s+(.+)$/);
    if (h2Match) {
      const headingText = h2Match[1].replace(/\*\*/g, '');
      elements.push(
        <h2 key={lineIndex} className="font-bold text-neutral-900 dark:text-white mt-4 mb-2" style={{ fontSize: fontSize + 4 }}>
          {headingText}
        </h2>
      );
      return;
    }

    const h1Match = line.match(/^#\s+(.+)$/);
    if (h1Match) {
      const headingText = h1Match[1].replace(/\*\*/g, '');
      elements.push(
        <h1 key={lineIndex} className="font-bold text-neutral-900 dark:text-white mt-4 mb-2" style={{ fontSize: fontSize + 6 }}>
          {headingText}
        </h1>
      );
      return;
    }

    // Check if it's a bullet point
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

    // Check for numbered list items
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

    // Regular paragraph - process inline formatting
    elements.push(
      <p key={lineIndex} className="my-1 leading-relaxed">
        {processInlineFormatting(line)}
      </p>
    );
  });

  return <div style={{ fontSize }}>{elements}</div>;
}

export default function ResearchModule() {
  const { selectedClientId, loadedHistoryItem } = useCRM();
  const [mode, setMode] = useState<ResearchMode>("general");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [thread, setThread] = useState<ResearchThread | null>(null);
  const [streamingText, setStreamingText] = useState("");
  const [isTyping, setIsTyping] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const typingIntervalRef = useRef<NodeJS.Timeout | null>(null);

  // Judgment viewer state
  const [showJudgmentViewer, setShowJudgmentViewer] = useState(false);
  const [viewingJudgmentStage, setViewingJudgmentStage] = useState<number>(0);
  const [pendingJudgments, setPendingJudgments] = useState<Judgment[]>([]);

  // Font size control
  const [fontSize, setFontSize] = useState(14);

  // Marker state - stores marked text ranges per message
  const [markers, setMarkers] = useState<Record<string, Array<{start: number, end: number}>>>({});
  const messagesContainerRef = useRef<HTMLDivElement>(null);

  // Handle M key for marking text
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'm' || e.key === 'M') {
        const selection = window.getSelection();
        if (selection && selection.toString().trim()) {
          // Find the message element this selection is in
          const anchorNode = selection.anchorNode;
          if (anchorNode) {
            let element = anchorNode.parentElement;
            while (element && !element.dataset.messageId) {
              element = element.parentElement;
            }
            if (element && element.dataset.messageId) {
              const messageId = element.dataset.messageId;
              const selectedText = selection.toString();
              const messageContent = element.textContent || '';
              const start = messageContent.indexOf(selectedText);
              if (start >= 0) {
                setMarkers(prev => ({
                  ...prev,
                  [messageId]: [...(prev[messageId] || []), { start, end: start + selectedText.length }]
                }));
              }
            }
          }
          selection.removeAllRanges();
        }
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, []);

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

  // Load from history - but don't interrupt active requests
  useEffect(() => {
    if (loadedHistoryItem && loadedHistoryItem.tool === "research" && loadedHistoryItem.data) {
      // Don't interrupt if currently loading or typing
      if (loading || isTyping) {
        return;
      }
      const loadedThread: ResearchThread = {
        id: loadedHistoryItem.id,
        title: loadedHistoryItem.title,
        messages: loadedHistoryItem.data.messages || [],
        thread_id: loadedHistoryItem.data.thread_id,
        session_id: loadedHistoryItem.data.session_id,
        timestamp: typeof loadedHistoryItem.timestamp === "string"
          ? new Date(loadedHistoryItem.timestamp).getTime()
          : loadedHistoryItem.timestamp || Date.now(),
        mode: loadedHistoryItem.data.mode || "general",
        currentHint: loadedHistoryItem.data.currentHint,
        is_complete: loadedHistoryItem.data.is_complete,
      };
      setThread(loadedThread);
      setMode(loadedThread.mode);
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
      tool: "research",
      type: "research",
      scope: selectedClientId ? `client:${selectedClientId}` : "general",
      timestamp: threadToSave.timestamp,
      preview: threadToSave.messages[threadToSave.messages.length - 1]?.content.substring(0, 200) || "",
      data: {
        thread_id: threadToSave.thread_id,
        session_id: threadToSave.session_id,
        messages: threadToSave.messages,
        mode: threadToSave.mode,
        currentHint: threadToSave.currentHint,
        is_complete: threadToSave.is_complete,
      },
    });

    if (typeof window !== "undefined") {
      window.dispatchEvent(new Event("researchHistoryRefresh"));
      window.dispatchEvent(new Event("historyRefresh"));
    }
  };

  async function runGeneralResearch() {
    if (!query.trim() || loading) return;

    const userQuery = query.trim();
    setQuery("");
    setLoading(true);
    setError(null);

    const currentThreadId = thread?.thread_id || uuidv4();

    const userMessage: Message = {
      id: uuidv4(),
      role: "user",
      content: userQuery,
      timestamp: Date.now(),
    };

    const updatedThread: ResearchThread = thread || {
      id: currentThreadId,
      title: userQuery.substring(0, 60),
      messages: [],
      thread_id: currentThreadId,
      timestamp: Date.now(),
      mode: "general",
    };

    updatedThread.messages = [...updatedThread.messages, userMessage];
    setThread({ ...updatedThread });

    try {
      const url = `${apiBase}/api/v1/research/`;
      const headers = await getAuthHeadersAsync();

      const response = await fetch(url, {
        method: "POST",
        headers,
        body: JSON.stringify({
          query: userQuery,
          client_id: selectedClientId || null,
          thread_id: currentThreadId,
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
          citations: data.citations || [],
          followup_questions: data.followup_questions || [],
        };

        const finalThread = {
          ...updatedThread,
          messages: [...updatedThread.messages, assistantMessage],
        };
        setThread(finalThread);
        saveThread(finalThread);
      });

    } catch (error: any) {
      console.error("[Research] Error:", error);
      setError(error.message || "Research failed");
      updatedThread.messages = updatedThread.messages.slice(0, -1);
      setThread({ ...updatedThread });
      setLoading(false);
    }
  }

  async function runCaseDiscussion() {
    if (!query.trim() || loading || isTyping) return;

    const userQuery = query.trim();
    setQuery("");
    setLoading(true);
    setError(null);

    const userMessage: Message = {
      id: uuidv4(),
      role: "user",
      content: userQuery,
      timestamp: Date.now(),
    };

    // Starting new or continuing?
    const isNewSession = !thread?.session_id;

    if (isNewSession) {
      // Start new consultation
      try {
        const url = `${apiBase}/api/v3/consultation/`;
        const headers = await getAuthHeadersAsync();

        const response = await fetch(url, {
          method: "POST",
          headers,
          body: JSON.stringify({
            initial_query: userQuery,
            client_id: selectedClientId || null,
          }),
        });

        if (!response.ok) {
          const errorData = await response.json().catch(() => ({}));
          throw new Error(errorData.detail || `HTTP ${response.status}`);
        }

        const data = await response.json();
        const analysisText = data.initial_analysis || "Session started.";

        const newThread: ResearchThread = {
          id: data.session_id,
          title: userQuery.substring(0, 60),
          messages: [userMessage],
          session_id: data.session_id,
          timestamp: Date.now(),
          mode: "case_discussion",
          currentHint: data.hint || "",
          is_complete: false,
        };

        setThread(newThread);
        setLoading(false);

        typeText(analysisText, () => {
          const assistantMessage: Message = {
            id: uuidv4(),
            role: "assistant",
            content: analysisText,
            timestamp: Date.now(),
          };

          const finalThread = {
            ...newThread,
            messages: [...newThread.messages, assistantMessage],
          };
          setThread(finalThread);
          saveThread(finalThread);
        });

      } catch (error: any) {
        console.error("[Case Discussion] Start error:", error);
        setError(error.message || "Failed to start");
        setLoading(false);
      }
    } else {
      // Continue existing session
      const updatedThread = {
        ...thread!,
        messages: [...thread!.messages, userMessage],
      };
      setThread(updatedThread);

      try {
        const url = `${apiBase}/api/v3/consultation/${thread!.session_id}/respond`;
        const headers = await getAuthHeadersAsync();

        const response = await fetch(url, {
          method: "POST",
          headers,
          body: JSON.stringify({ response: userQuery }),
        });

        if (!response.ok) {
          const errorData = await response.json().catch(() => ({}));
          throw new Error(errorData.detail || `HTTP ${response.status}`);
        }

        const data = await response.json();
        const analysisText = data.ai_analysis || "";

        setLoading(false);

        // Check if judgments were retrieved (after Q5 or Q7)
        if (data.offer_judgments && data.judgments && data.judgments.length > 0) {
          setPendingJudgments(data.judgments);
          setViewingJudgmentStage(data.stage_number);
        }

        const threadWithHint = {
          ...updatedThread,
          currentHint: data.next_hint || "",
          is_complete: data.is_complete || false,
        };
        setThread(threadWithHint);

        typeText(analysisText, () => {
          const assistantMessage: Message = {
            id: uuidv4(),
            role: "assistant",
            content: analysisText,
            timestamp: Date.now(),
          };

          let finalThread = {
            ...threadWithHint,
            messages: [...threadWithHint.messages, assistantMessage],
          };

          // Add judgment notification if judgments retrieved
          if (data.offer_judgments && data.judgments && data.judgments.length > 0) {
            const judgmentMessage: Message = {
              id: uuidv4(),
              role: "system",
              content: data.judgment_message || `Found ${data.judgments.length} relevant judgment(s). Click the button below to view.`,
              timestamp: Date.now(),
            };
            finalThread = {
              ...finalThread,
              messages: [...finalThread.messages, judgmentMessage],
            };
          }

          // Add final summary if complete
          if (data.is_complete && data.final_summary) {
            const summaryMessage: Message = {
              id: uuidv4(),
              role: "system",
              content: data.final_summary,
              timestamp: Date.now(),
            };
            finalThread = {
              ...finalThread,
              messages: [...finalThread.messages, summaryMessage],
            };
          }

          setThread(finalThread);
          saveThread(finalThread);
        });

      } catch (error: any) {
        console.error("[Case Discussion] Respond error:", error);
        setError(error.message || "Failed to respond");
        setThread({
          ...updatedThread,
          messages: updatedThread.messages.slice(0, -1),
        });
        setLoading(false);
      }
    }
  }

  async function runCaseResearch2() {
    if (!query.trim() || loading || isTyping) return;

    const userQuery = query.trim();
    setQuery("");
    setLoading(true);
    setError(null);

    const userMessage: Message = {
      id: uuidv4(),
      role: "user",
      content: userQuery,
      timestamp: Date.now(),
    };

    // Starting new or continuing UDRHE session?
    const isNewSession = !thread?.session_id;

    if (isNewSession) {
      // Start new UDRHE consultation
      try {
        const url = `${apiBase}/api/udrhe/`;
        const headers = await getAuthHeadersAsync();

        const response = await fetch(url, {
          method: "POST",
          headers,
          body: JSON.stringify({
            initial_query: userQuery,
            client_id: selectedClientId || null,
          }),
        });

        if (!response.ok) {
          const errorData = await response.json().catch(() => ({}));
          throw new Error(errorData.detail || `HTTP ${response.status}`);
        }

        const data = await response.json();
        const analysisText = data.initial_analysis || data.greeting || "Session started.";

        const newThread: ResearchThread = {
          id: data.session_id,
          title: userQuery.substring(0, 60),
          messages: [userMessage],
          session_id: data.session_id,
          timestamp: Date.now(),
          mode: "case_research_2",
          currentHint: data.hint || "",
          is_complete: false,
          stage_number: data.stage_number,
          stage_name: data.stage_name,
          min_words: data.min_words,
          is_critical: data.is_critical,
        };

        setThread(newThread);
        setLoading(false);

        typeText(analysisText, () => {
          const assistantMessage: Message = {
            id: uuidv4(),
            role: "assistant",
            content: analysisText,
            timestamp: Date.now(),
          };

          const finalThread = {
            ...newThread,
            messages: [...newThread.messages, assistantMessage],
          };
          setThread(finalThread);
          saveThread(finalThread);
        });

      } catch (error: any) {
        console.error("[UDRHE] Start error:", error);
        setError(error.message || "Failed to start");
        setLoading(false);
      }
    } else {
      // Continue existing UDRHE session
      const updatedThread = {
        ...thread!,
        messages: [...thread!.messages, userMessage],
      };
      setThread(updatedThread);

      try {
        const url = `${apiBase}/api/udrhe/${thread!.session_id}/respond`;
        const headers = await getAuthHeadersAsync();

        const response = await fetch(url, {
          method: "POST",
          headers,
          body: JSON.stringify({ response: userQuery }),
        });

        if (!response.ok) {
          const errorData = await response.json().catch(() => ({}));
          throw new Error(errorData.detail || `HTTP ${response.status}`);
        }

        const data = await response.json();

        // Check if word count was rejected
        if (data.status === "word_count_insufficient") {
          setLoading(false);
          const rejectionMessage: Message = {
            id: uuidv4(),
            role: "system",
            content: data.rejection_prompt || `Response needs at least ${data.min_words} words. You provided ${data.word_count}.`,
            timestamp: Date.now(),
          };
          const threadWithRejection = {
            ...updatedThread,
            messages: [...updatedThread.messages, rejectionMessage],
          };
          setThread(threadWithRejection);
          saveThread(threadWithRejection);
          return;
        }

        const analysisText = data.ai_analysis || "";

        setLoading(false);

        const threadWithUpdates = {
          ...updatedThread,
          currentHint: data.hint || "",
          is_complete: data.is_complete || false,
          stage_number: data.stage_number,
          stage_name: data.stage_name,
          decision_dimensions: data.decision_dimensions,
          decision_voids: data.decision_voids,
          hinges: data.hinges,
          strategies: data.strategies,
          min_words: data.min_words,
          is_critical: data.is_critical,
        };
        setThread(threadWithUpdates);

        typeText(analysisText, () => {
          const assistantMessage: Message = {
            id: uuidv4(),
            role: "assistant",
            content: analysisText,
            timestamp: Date.now(),
          };

          let finalThread = {
            ...threadWithUpdates,
            messages: [...threadWithUpdates.messages, assistantMessage],
          };

          // Add friction prompt if present
          if (data.friction_prompt) {
            const frictionMessage: Message = {
              id: uuidv4(),
              role: "system",
              content: data.friction_prompt,
              timestamp: Date.now(),
            };
            finalThread = {
              ...finalThread,
              messages: [...finalThread.messages, frictionMessage],
            };
          }

          // Add memory summary if complete
          if (data.is_complete && data.memory_summary) {
            const summaryMessage: Message = {
              id: uuidv4(),
              role: "system",
              content: `**Consultation Complete**\n\nMatter: ${data.memory_summary.matter_type || 'Legal matter'}\nKey Facts: ${data.memory_summary.key_facts?.join(', ') || 'Captured'}\nSelected Strategy: ${data.memory_summary.strategy_selected || 'Determined'}`,
              timestamp: Date.now(),
            };
            finalThread = {
              ...finalThread,
              messages: [...finalThread.messages, summaryMessage],
            };
          }

          setThread(finalThread);
          saveThread(finalThread);
        });

      } catch (error: any) {
        console.error("[UDRHE] Respond error:", error);
        setError(error.message || "Failed to respond");
        setThread({
          ...updatedThread,
          messages: updatedThread.messages.slice(0, -1),
        });
        setLoading(false);
      }
    }
  }

  async function runCaseResearch3() {
    if (!query.trim() || loading || isTyping) return;

    const userQuery = query.trim();
    setQuery("");
    setLoading(true);
    setError(null);

    const userMessage: Message = {
      id: uuidv4(),
      role: "user",
      content: userQuery,
      timestamp: Date.now(),
    };

    // Starting new or continuing TCRE session?
    const isNewSession = !thread?.session_id;

    if (isNewSession) {
      // Start new TCRE consultation
      try {
        const url = `${apiBase}/api/research/3/`;
        const headers = await getAuthHeadersAsync();

        const response = await fetch(url, {
          method: "POST",
          headers,
          body: JSON.stringify({
            query: userQuery,
            client_id: selectedClientId || null,
            domain: "general",
          }),
        });

        if (!response.ok) {
          const errorData = await response.json().catch(() => ({}));
          throw new Error(errorData.detail || `HTTP ${response.status}`);
        }

        const data = await response.json();
        const analysisText = data.answer || data.result || "Session started.";

        const newThread: ResearchThread = {
          id: data.session_id,
          title: userQuery.substring(0, 60),
          messages: [userMessage],
          session_id: data.session_id,
          timestamp: Date.now(),
          mode: "case_research_3",
          currentHint: data.next_query || "",
          is_complete: data.is_final || false,
          iteration: data.iteration,
          max_iterations: data.max_iterations || 8,
          dimensions_status: data.dimensions_status,
          facts_extracted: data.facts_extracted,
          has_converged: data.has_converged,
        };

        setThread(newThread);
        setLoading(false);

        typeText(analysisText, () => {
          const assistantMessage: Message = {
            id: uuidv4(),
            role: "assistant",
            content: analysisText,
            timestamp: Date.now(),
          };

          const finalThread = {
            ...newThread,
            messages: [...newThread.messages, assistantMessage],
          };
          setThread(finalThread);
          saveThread(finalThread);
        });

      } catch (error: any) {
        console.error("[TCRE] Start error:", error);
        setError(error.message || "Failed to start");
        setLoading(false);
      }
    } else {
      // Continue existing TCRE session
      const updatedThread = {
        ...thread!,
        messages: [...thread!.messages, userMessage],
      };
      setThread(updatedThread);

      try {
        const url = `${apiBase}/api/research/3/`;
        const headers = await getAuthHeadersAsync();

        const response = await fetch(url, {
          method: "POST",
          headers,
          body: JSON.stringify({
            query: userQuery,
            session_id: thread!.session_id,
            client_id: selectedClientId || null,
          }),
        });

        if (!response.ok) {
          const errorData = await response.json().catch(() => ({}));
          throw new Error(errorData.detail || `HTTP ${response.status}`);
        }

        const data = await response.json();
        const analysisText = data.answer || "";

        setLoading(false);

        const threadWithUpdates = {
          ...updatedThread,
          currentHint: data.next_query || "",
          is_complete: data.is_final || false,
          iteration: data.iteration,
          dimensions_status: data.dimensions_status,
          facts_extracted: data.facts_extracted,
          has_converged: data.has_converged,
        };
        setThread(threadWithUpdates);

        typeText(analysisText, () => {
          const assistantMessage: Message = {
            id: uuidv4(),
            role: "assistant",
            content: analysisText,
            timestamp: Date.now(),
          };

          let finalThread = {
            ...threadWithUpdates,
            messages: [...threadWithUpdates.messages, assistantMessage],
          };

          // Add synthesis summary if complete
          if (data.is_final && data.synthesis) {
            const summaryMessage: Message = {
              id: uuidv4(),
              role: "system",
              content: `**Truth Convergence Complete**\n\n${data.synthesis}`,
              timestamp: Date.now(),
            };
            finalThread = {
              ...finalThread,
              messages: [...finalThread.messages, summaryMessage],
            };
          }

          setThread(finalThread);
          saveThread(finalThread);
        });

      } catch (error: any) {
        console.error("[TCRE] Respond error:", error);
        setError(error.message || "Failed to respond");
        setThread({
          ...updatedThread,
          messages: updatedThread.messages.slice(0, -1),
        });
        setLoading(false);
      }
    }
  }

  async function runResearchGen() {
    if (!query.trim() || loading || isTyping) return;

    const userQuery = query.trim();
    setQuery("");
    setLoading(true);
    setError(null);

    const userMessage: Message = {
      id: uuidv4(),
      role: "user",
      content: userQuery,
      timestamp: Date.now(),
    };

    const currentThread = thread || {
      id: uuidv4(),
      title: userQuery.substring(0, 60),
      messages: [],
      timestamp: Date.now(),
      mode: "research_gen" as ResearchMode,
      research_gen_stage: "initial",
      progress_percent: 0,
    };

    const updatedThread = {
      ...currentThread,
      messages: [...currentThread.messages, userMessage],
    };
    setThread(updatedThread);

    try {
      const url = `${apiBase}/api/research-gen/`;
      const headers = await getAuthHeadersAsync();

      const response = await fetch(url, {
        method: "POST",
        headers,
        body: JSON.stringify({
          query: userQuery,
          session_id: currentThread.session_id,
          client_id: selectedClientId || null,
        }),
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.detail || `HTTP ${response.status}`);
      }

      const data = await response.json();
      const analysisText = data.answer || data.result || "Analysis complete.";

      setLoading(false);

      const threadWithUpdates = {
        ...updatedThread,
        session_id: data.session_id,
        research_gen_stage: data.stage || "initial",
        progress_percent: data.progress_percent || 0,
        is_complete: data.is_complete || false,
        decomposition: data.decomposition,
        currentHint: data.is_complete ? "" : "Type 'proceed' to continue or add more details",
      };
      setThread(threadWithUpdates);

      typeText(analysisText, () => {
        const assistantMessage: Message = {
          id: uuidv4(),
          role: "assistant",
          content: analysisText,
          timestamp: Date.now(),
        };

        const finalThread = {
          ...threadWithUpdates,
          messages: [...threadWithUpdates.messages, assistantMessage],
        };
        setThread(finalThread);
        saveThread(finalThread);
      });

    } catch (error: any) {
      console.error("[Research Gen] Error:", error);
      setError(error.message || "Research Gen failed");
      setThread({
        ...updatedThread,
        messages: updatedThread.messages.slice(0, -1),
      });
      setLoading(false);
    }
  }

  function handleSubmit() {
    if (isTyping) return;
    if (mode === "general") {
      runGeneralResearch();
    } else if (mode === "case_discussion") {
      runCaseDiscussion();
    } else if (mode === "case_research_2") {
      runCaseResearch2();
    } else if (mode === "case_research_3") {
      runCaseResearch3();
    } else if (mode === "research_gen") {
      runResearchGen();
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

  function handleFollowupClick(followup: string) {
    setQuery(followup);
  }

  const isComplete = (mode === "case_discussion" || mode === "case_research_2" || mode === "case_research_3" || mode === "research_gen") && thread?.is_complete;

  // Render text with yellow markers
  const renderMarkedText = (content: string, messageId: string) => {
    const messageMarkers = markers[messageId] || [];
    if (messageMarkers.length === 0) {
      return formatContent(content, fontSize);
    }

    // Sort markers and merge overlapping ones
    const sortedMarkers = [...messageMarkers].sort((a, b) => a.start - b.start);
    let result: React.ReactNode[] = [];
    let lastEnd = 0;

    sortedMarkers.forEach((marker, idx) => {
      if (marker.start > lastEnd) {
        result.push(<span key={`text-${idx}`}>{content.slice(lastEnd, marker.start)}</span>);
      }
      result.push(
        <mark key={`mark-${idx}`} className="bg-yellow-300 dark:bg-yellow-500/50 px-0.5 rounded">
          {content.slice(marker.start, marker.end)}
        </mark>
      );
      lastEnd = marker.end;
    });

    if (lastEnd < content.length) {
      result.push(<span key="text-end">{content.slice(lastEnd)}</span>);
    }

    return <div style={{ fontSize }}>{result}</div>;
  };

  return (
    <div className="flex flex-col h-full relative bg-white dark:bg-black selection:bg-neutral-300 dark:selection:bg-neutral-600">
      {/* Header with Mode Toggle and Font Size */}
      <div className="flex items-center justify-between px-3 py-2">
        <div className="flex items-center gap-3">
          {/* Mode Toggle */}
          <div className="flex items-center gap-1 p-1 bg-neutral-200 dark:bg-neutral-800 rounded-lg border border-neutral-300 dark:border-neutral-700">
            <button
              onClick={() => { if (!thread) setMode("general"); }}
              className={`px-4 py-2 text-sm font-medium rounded-md transition-all ${
                mode === "general"
                  ? "bg-white dark:bg-neutral-600 text-neutral-900 dark:text-white shadow-md border border-neutral-300 dark:border-neutral-500"
                  : "text-neutral-600 dark:text-neutral-300 hover:text-neutral-900 dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-neutral-700"
              } ${thread ? "opacity-50 cursor-not-allowed" : ""}`}
              disabled={!!thread}
            >
              General Research
            </button>
            <button
              onClick={() => { if (!thread) setMode("case_discussion"); }}
              className={`px-4 py-2 text-sm font-medium rounded-md transition-all ${
                mode === "case_discussion"
                  ? "bg-white dark:bg-neutral-600 text-neutral-900 dark:text-white shadow-md border border-neutral-300 dark:border-neutral-500"
                  : "text-neutral-600 dark:text-neutral-300 hover:text-neutral-900 dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-neutral-700"
              } ${thread ? "opacity-50 cursor-not-allowed" : ""}`}
              disabled={!!thread}
            >
              Case Discussion
            </button>
            <button
              onClick={() => { if (!thread) setMode("case_research_2"); }}
              className={`px-4 py-2 text-sm font-medium rounded-md transition-all ${
                mode === "case_research_2"
                  ? "bg-white dark:bg-neutral-600 text-neutral-900 dark:text-white shadow-md border border-neutral-300 dark:border-neutral-500"
                  : "text-neutral-600 dark:text-neutral-300 hover:text-neutral-900 dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-neutral-700"
              } ${thread ? "opacity-50 cursor-not-allowed" : ""}`}
              disabled={!!thread}
            >
              Case Discussion 2
            </button>
          </div>

          {/* Font Size Control */}
          <div className="flex items-center gap-1 bg-neutral-100 dark:bg-neutral-900 rounded-lg px-2 py-1">
            <button
              onClick={() => setFontSize(prev => Math.max(10, prev - 1))}
              className="p-1 text-neutral-500 dark:text-neutral-400 hover:text-neutral-700 dark:hover:text-white"
              title="Decrease font size"
            >
              <Minus className="w-3 h-3" />
            </button>
            <span className="text-xs text-neutral-500 dark:text-neutral-400 w-6 text-center">{fontSize}</span>
            <button
              onClick={() => setFontSize(prev => Math.min(24, prev + 1))}
              className="p-1 text-neutral-500 dark:text-neutral-400 hover:text-neutral-700 dark:hover:text-white"
              title="Increase font size"
            >
              <Plus className="w-3 h-3" />
            </button>
          </div>
        </div>

        {thread && (
          <Button
            variant="ghost"
            size="sm"
            onClick={startNewThread}
            className="h-9 px-4 text-sm font-medium text-neutral-600 dark:text-neutral-300 hover:text-neutral-900 dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-neutral-800 rounded-lg"
          >
            <RotateCcw className="w-4 h-4 mr-2" />
            New
          </Button>
        )}
      </div>

      {/* Messages Container */}
      <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4 bg-white dark:bg-black" style={{ paddingBottom: '100px' }}>
        {!thread && !loading && (
          <div className="flex items-center justify-center h-full text-center px-4">
            <div className="space-y-3 max-w-md">
              <h3 className="text-lg font-medium text-neutral-700 dark:text-neutral-200">
                {mode === "general" ? "General Research" : mode === "case_discussion" ? "Case Discussion" : "Case Discussion 2"}
              </h3>

            </div>
          </div>
        )}

        {thread && thread.messages.map((message) => (
          <div
            key={message.id}
            className={`flex gap-3 ${message.role === "user" ? "justify-end" : "justify-start"}`}
          >
            {message.role !== "user" && (
              <div className="flex-shrink-0 w-7 h-7 rounded-full flex items-center justify-center mt-1 bg-neutral-200 dark:bg-neutral-800 border border-neutral-300 dark:border-neutral-700">
                <span className="text-xs font-medium text-neutral-600 dark:text-neutral-400">AI</span>
              </div>
            )}

            <div
              data-message-id={message.id}
              className={`max-w-[80%] ${
                message.role === "user"
                  ? "bg-neutral-800 dark:bg-neutral-700 text-white rounded-2xl rounded-br-md px-4 py-2.5"
                  : message.role === "system"
                  ? "bg-neutral-50 dark:bg-neutral-900 text-neutral-800 dark:text-neutral-100 rounded-2xl rounded-bl-md px-4 py-3 border border-neutral-200 dark:border-neutral-700"
                  : "bg-white dark:bg-neutral-900 text-neutral-800 dark:text-neutral-100 rounded-2xl rounded-bl-md px-4 py-3 border border-neutral-200 dark:border-neutral-700"
              }`}
            >
              {message.role === "user" ? (
                <div className="whitespace-pre-wrap leading-relaxed" style={{ fontSize }}>
                  {message.content}
                </div>
              ) : (
                <div className="leading-relaxed">
                  {renderMarkedText(message.content, message.id)}
                </div>
              )}

              {/* Citations for general research */}
              {message.citations && message.citations.length > 0 && (
                <div className="mt-3 pt-2 border-t border-neutral-200 dark:border-neutral-700">
                  <p className="text-[10px] font-medium text-neutral-400 dark:text-neutral-500 mb-1.5">
                    Citations ({message.citations.length})
                  </p>
                  <div className="space-y-1">
                    {message.citations.slice(0, 3).map((citation, idx) => (
                      <div key={idx} className="text-[11px] text-neutral-500 dark:text-neutral-400">
                        {citation.case_name} {citation.year && `(${citation.year})`}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Follow-up questions */}
              {message.followup_questions && message.followup_questions.length > 0 && (
                <div className="mt-3 pt-2 border-t border-neutral-200 dark:border-neutral-700">
                  <p className="text-[10px] font-medium text-neutral-400 dark:text-neutral-500 mb-1.5">
                    Related
                  </p>
                  <div className="flex flex-wrap gap-1">
                    {message.followup_questions.slice(0, 3).map((followup, idx) => (
                      <button
                        key={idx}
                        onClick={() => handleFollowupClick(followup)}
                        className="text-[10px] px-2 py-1 bg-neutral-200/50 dark:bg-neutral-700/50 text-neutral-600 dark:text-neutral-300 rounded-full hover:bg-neutral-200 dark:hover:bg-neutral-700 transition-colors"
                      >
                        {followup.length > 40 ? followup.substring(0, 40) + "..." : followup}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {message.role === "user" && (
              <div className="flex-shrink-0 w-7 h-7 rounded-full bg-neutral-600 dark:bg-neutral-500 flex items-center justify-center mt-1">
                <User className="w-4 h-4 text-white" />
              </div>
            )}
          </div>
        ))}

        {/* Streaming text */}
        {isTyping && streamingText && (
          <div className="flex gap-3 justify-start">
            <div className="flex-shrink-0 w-7 h-7 rounded-full bg-neutral-200 dark:bg-neutral-800 border border-neutral-300 dark:border-neutral-700 flex items-center justify-center mt-1">
              <span className="text-xs font-medium text-neutral-600 dark:text-neutral-400">AI</span>
            </div>
            <div className="max-w-[80%] bg-white dark:bg-neutral-900 text-neutral-800 dark:text-neutral-100 rounded-2xl rounded-bl-md px-4 py-3 border border-neutral-200 dark:border-neutral-700">
              <div className="whitespace-pre-wrap leading-relaxed">
                {formatContent(streamingText, fontSize)}
                <span className="inline-block w-1.5 h-4 bg-neutral-500 dark:bg-neutral-400 ml-0.5 animate-pulse" />
              </div>
            </div>
          </div>
        )}

        {/* Loading animation - Clean and minimal */}
        {loading && !isTyping && (
          <div className="flex gap-3 justify-start">
            <div className="flex-shrink-0 w-7 h-7 rounded-full bg-neutral-200 dark:bg-neutral-800 border border-neutral-300 dark:border-neutral-700 flex items-center justify-center mt-1">
              <span className="text-xs font-medium text-neutral-600 dark:text-neutral-400">AI</span>
            </div>
            <div className="bg-neutral-100 dark:bg-neutral-900 rounded-2xl rounded-bl-md px-4 py-3 border border-neutral-200 dark:border-neutral-800">
              <div className="flex items-center gap-2">
                <div className="flex gap-1">
                  <div className="w-2 h-2 rounded-full bg-neutral-400 dark:bg-neutral-500 animate-pulse" style={{ animationDelay: '0ms' }}></div>
                  <div className="w-2 h-2 rounded-full bg-neutral-400 dark:bg-neutral-500 animate-pulse" style={{ animationDelay: '150ms' }}></div>
                  <div className="w-2 h-2 rounded-full bg-neutral-400 dark:bg-neutral-500 animate-pulse" style={{ animationDelay: '300ms' }}></div>
                </div>
                <span className="text-sm text-neutral-500 dark:text-neutral-400">
                  {mode === "general" ? "Researching" : mode === "case_discussion" ? "Analyzing" : "Processing UDRHE"}
                </span>
              </div>
            </div>
          </div>
        )}

        {/* Current hint for case discussion, case research 2, research 3, and research gen */}
        {(mode === "case_discussion" || mode === "case_research_2" || mode === "case_research_3" || mode === "research_gen") && thread && thread.currentHint && !isTyping && !loading && !isComplete && (
          <div className="flex justify-center py-2">
            <div className="inline-flex items-center gap-2 px-3 py-1.5 bg-neutral-50 dark:bg-neutral-800 border border-neutral-200 dark:border-neutral-700 rounded-full">
              <div className="w-1.5 h-1.5 rounded-full bg-neutral-400 dark:bg-neutral-500 animate-pulse"></div>
              <p className="text-xs text-neutral-600 dark:text-neutral-400">
                {thread.currentHint}
              </p>
              {mode === "case_research_2" && thread.stage_name && (
                <span className="text-[10px] text-neutral-400 dark:text-neutral-500 ml-1">
                  • Stage {thread.stage_number}: {thread.stage_name}
                </span>
              )}
              {mode === "case_research_3" && thread.iteration && (
                <span className="text-[10px] text-neutral-400 dark:text-neutral-500 ml-1">
                  • Iteration {thread.iteration}/{thread.max_iterations || 8}
                </span>
              )}
              {mode === "research_gen" && thread.research_gen_stage && (
                <span className="text-[10px] text-neutral-400 dark:text-neutral-500 ml-1">
                  • Stage: {thread.research_gen_stage} ({thread.progress_percent?.toFixed(0) || 0}%)
                </span>
              )}
            </div>
          </div>
        )}

        {/* Pending Judgments Button */}
        {pendingJudgments.length > 0 && !isTyping && !loading && (
          <div className="flex justify-center py-3">
            <button
              onClick={() => setShowJudgmentViewer(true)}
              className="inline-flex items-center gap-2 px-4 py-2 bg-neutral-800 dark:bg-neutral-700 text-white text-sm font-medium rounded-lg hover:bg-neutral-700 dark:hover:bg-neutral-600 transition-colors shadow-sm"
            >
              <Scale className="w-4 h-4" />
              View {pendingJudgments.length} Relevant Judgment{pendingJudgments.length !== 1 ? 's' : ''}
            </button>
          </div>
        )}

        {/* TCRE Dimensions Status Panel */}
        {mode === "case_research_3" && thread?.dimensions_status && Object.keys(thread.dimensions_status).length > 0 && !isTyping && !loading && (
          <div className="mx-4 p-4 bg-neutral-50 dark:bg-neutral-800/50 rounded-xl border border-neutral-200 dark:border-neutral-700">
            <div className="flex items-center justify-between mb-3">
              <h4 className="text-sm font-medium text-neutral-700 dark:text-neutral-300">
                Dimensional Status
              </h4>
              <span className="text-[10px] text-neutral-500 dark:text-neutral-400">
                Iteration {thread.iteration || 1}/{thread.max_iterations || 8}
              </span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              {Object.entries(thread.dimensions_status).map(([dim, status]) => {
                const statusColors: Record<string, string> = {
                  'OPEN': 'bg-amber-100 dark:bg-amber-900/30 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800',
                  'PARTIAL': 'bg-blue-100 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800',
                  'AMBIGUOUS': 'bg-orange-100 dark:bg-orange-900/30 text-orange-700 dark:text-orange-300 border-orange-200 dark:border-orange-800',
                  'CLOSED': 'bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-300 border-green-200 dark:border-green-800',
                  'CLOSED_WITH_UNCERTAINTY': 'bg-yellow-100 dark:bg-yellow-900/30 text-yellow-700 dark:text-yellow-300 border-yellow-200 dark:border-yellow-800',
                };
                const colorClass = statusColors[status as string] || 'bg-neutral-100 dark:bg-neutral-700 text-neutral-600 dark:text-neutral-400 border-neutral-200 dark:border-neutral-600';

                return (
                  <div
                    key={dim}
                    className={`px-3 py-2 rounded-lg border text-xs font-medium ${colorClass}`}
                  >
                    <div className="font-semibold capitalize">{dim.toLowerCase()}</div>
                    <div className="text-[10px] opacity-75 mt-0.5">{(status as string).replace(/_/g, ' ')}</div>
                  </div>
                );
              })}
            </div>
            {thread.facts_extracted && thread.facts_extracted.length > 0 && (
              <div className="mt-3 pt-3 border-t border-neutral-200 dark:border-neutral-700">
                <p className="text-[10px] text-neutral-500 dark:text-neutral-400 mb-1">
                  Canonical Facts: {thread.facts_extracted.length}
                </p>
              </div>
            )}
          </div>
        )}

        {/* Strategies Panel for Case Research 2 */}
        {mode === "case_research_2" && thread?.strategies && thread.strategies.length > 0 && !isTyping && !loading && (
          <div className="mx-4 p-4 bg-neutral-50 dark:bg-neutral-800/50 rounded-xl border border-neutral-200 dark:border-neutral-700">
            <h4 className="text-sm font-medium text-neutral-700 dark:text-neutral-300 mb-3">
              Generated Strategies
            </h4>
            <div className="space-y-3">
              {thread.strategies.map((strategy: any, idx: number) => (
                <div
                  key={idx}
                  className="p-3 bg-white dark:bg-neutral-800 rounded-lg border border-neutral-200 dark:border-neutral-700"
                >
                  <div className="flex items-start justify-between gap-2 mb-2">
                    <span className="text-sm font-medium text-neutral-800 dark:text-neutral-200">
                      {strategy.name || `Strategy ${idx + 1}`}
                    </span>
                    {strategy.success_probability && (
                      <span className="text-[10px] px-2 py-0.5 bg-neutral-100 dark:bg-neutral-700 text-neutral-600 dark:text-neutral-400 rounded-full">
                        {Math.round(strategy.success_probability * 100)}% success
                      </span>
                    )}
                  </div>
                  {strategy.description && (
                    <p className="text-xs text-neutral-600 dark:text-neutral-400 mb-2">
                      {strategy.description}
                    </p>
                  )}
                  <div className="flex flex-wrap gap-2 text-[10px]">
                    {strategy.timeline && (
                      <span className="px-2 py-0.5 bg-neutral-100 dark:bg-neutral-700 text-neutral-500 dark:text-neutral-400 rounded">
                        {strategy.timeline}
                      </span>
                    )}
                    {strategy.archetype && (
                      <span className="px-2 py-0.5 bg-neutral-100 dark:bg-neutral-700 text-neutral-500 dark:text-neutral-400 rounded">
                        {strategy.archetype}
                      </span>
                    )}
                  </div>
                </div>
              ))}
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

      {/* Input Area - At bottom */}
      <div className="absolute bottom-4 left-4 right-4 max-w-4xl mx-auto">
        <div className="flex items-end gap-3 bg-white dark:bg-neutral-800 rounded-2xl border-2 border-neutral-300 dark:border-neutral-500 p-3 shadow-xl dark:shadow-2xl">
          <Textarea
            placeholder={
              isComplete
                ? "Session complete. Start a new thread."
                : thread
                ? "Continue the conversation..."
                : mode === "general"
                ? "Ask a legal research question..."
                : "Describe your legal matter..."
            }
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="flex-1 min-h-[48px] max-h-[140px] text-sm resize-none border-0 bg-transparent focus-visible:ring-0 focus-visible:ring-offset-0 text-neutral-800 dark:text-neutral-100 placeholder:text-neutral-400 dark:placeholder:text-neutral-400"
            disabled={loading || isTyping || isComplete}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                if (query.trim() && !loading && !isTyping && !isComplete) {
                  handleSubmit();
                }
              }
            }}
          />
          <Button
            onClick={handleSubmit}
            disabled={loading || isTyping || !query.trim() || isComplete}
            size="sm"
            className="h-10 w-10 p-0 bg-neutral-800 dark:bg-neutral-600 hover:bg-neutral-700 dark:hover:bg-neutral-500 text-white rounded-xl disabled:opacity-30 transition-all"
          >
            <Send className="w-5 h-5" />
          </Button>
        </div>
      </div>

      {/* Judgment Viewer Modal */}
      <JudgmentViewer
        judgments={pendingJudgments}
        isOpen={showJudgmentViewer}
        onClose={() => {
          setShowJudgmentViewer(false);
        }}
        stage={viewingJudgmentStage}
      />
    </div>
  );
}
