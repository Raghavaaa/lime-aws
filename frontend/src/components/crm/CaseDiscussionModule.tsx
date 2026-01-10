"use client";

import React, { useState, useEffect, useRef } from "react";
import { useCRM } from "@/contexts/CRMContext";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { apiBase, getAuthHeadersAsync } from "@/lib/config";
import { v4 as uuidv4 } from "uuid";
import { saveHistoryItem } from "@/lib/historyStorage";

interface Message {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  timestamp: number;
}

interface CaseThread {
  id: string;
  title: string;
  messages: Message[];
  session_id?: string;
  timestamp: number;
  is_complete?: boolean;
  iteration?: number;
  max_iterations?: number;
}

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

    elements.push(
      <p key={lineIndex} className="my-1 leading-relaxed">
        {processInlineFormatting(line)}
      </p>
    );
  });

  return <div style={{ fontSize }}>{elements}</div>;
}

export default function CaseDiscussionModule() {
  const { selectedClientId } = useCRM();
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [thread, setThread] = useState<CaseThread | null>(null);
  const [streamingText, setStreamingText] = useState("");
  const [isTyping, setIsTyping] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const typingIntervalRef = useRef<NodeJS.Timeout | null>(null);
  const [fontSize, setFontSize] = useState(14);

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

  const saveThread = (threadToSave: CaseThread) => {
    const firstUserMsg = threadToSave.messages.find(m => m.role === "user");
    const title = firstUserMsg?.content.substring(0, 60) || threadToSave.title;

    saveHistoryItem({
      id: threadToSave.id,
      title: title,
      tool: "case_discussion",
      type: "case_discussion",
      scope: selectedClientId ? `client:${selectedClientId}` : "general",
      timestamp: threadToSave.timestamp,
      preview: threadToSave.messages[threadToSave.messages.length - 1]?.content.substring(0, 200) || "",
      data: {
        session_id: threadToSave.session_id,
        messages: threadToSave.messages,
        is_complete: threadToSave.is_complete,
        iteration: threadToSave.iteration,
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

    const userMessage: Message = {
      id: uuidv4(),
      role: "user",
      content: userQuery,
      timestamp: Date.now(),
    };

    const isNewSession = !thread?.session_id;

    if (isNewSession) {
      try {
        const url = `${apiBase}/api/case-discussion/sessions`;
        const headers = await getAuthHeadersAsync();

        const response = await fetch(url, {
          method: "POST",
          headers,
          body: JSON.stringify({
            initial_query: userQuery,
          }),
        });

        if (!response.ok) {
          const errorData = await response.json().catch(() => ({}));
          throw new Error(errorData.detail || `HTTP ${response.status}`);
        }

        const data = await response.json();
        const analysisText = data.response_text || "Session started.";

        const newThread: CaseThread = {
          id: data.session_id,
          title: userQuery.substring(0, 60),
          messages: [userMessage],
          session_id: data.session_id,
          timestamp: Date.now(),
          is_complete: data.is_complete || false,
          iteration: data.iteration,
          max_iterations: 9,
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
      const updatedThread = {
        ...thread!,
        messages: [...thread!.messages, userMessage],
      };
      setThread(updatedThread);

      try {
        const url = `${apiBase}/api/case-discussion/sessions/${thread!.session_id}/turn`;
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
        const analysisText = data.response_text || "";

        setLoading(false);

        const threadWithUpdates = {
          ...updatedThread,
          is_complete: data.is_complete || false,
          iteration: data.iteration,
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

          if (data.is_complete) {
            const summaryMessage: Message = {
              id: uuidv4(),
              role: "system",
              content: "**Consultation Complete** - All 9 iterations finished. Start a new thread for another consultation.",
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

  const isComplete = thread?.is_complete;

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
            <p className="text-sm text-neutral-400 dark:text-neutral-500">Describe your legal matter</p>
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
            placeholder={
              isComplete
                ? "Session complete. Start a new thread."
                : thread
                ? "Continue the conversation..."
                : "Describe your legal matter..."
            }
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="flex-1 min-h-[48px] max-h-[140px] text-sm resize-none border border-neutral-300 dark:border-neutral-600 rounded-lg bg-white dark:bg-neutral-800 focus-visible:ring-1 focus-visible:ring-neutral-400 text-neutral-800 dark:text-neutral-100 placeholder:text-neutral-400 dark:placeholder:text-neutral-400 px-3 py-2"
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
            className="h-10 px-4 bg-neutral-800 dark:bg-neutral-600 hover:bg-neutral-700 dark:hover:bg-neutral-500 text-white rounded-lg disabled:opacity-30 transition-all"
          >
            Send
          </Button>
        </div>
      </div>
    </div>
  );
}
