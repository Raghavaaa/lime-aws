/**
 * Judgment Discussion Module - Simple chat with inline upload
 */

"use client";

import { useState, useEffect, useRef } from "react";
import { apiBase, getAuthHeadersAsync } from "@/lib/config";
import {
  Upload,
  Send,
  RotateCcw,
  Loader2,
  Scale,
  User,
  CheckCircle,
  X,
} from "lucide-react";

interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: Array<{
    para_id: string;
    case_name: string;
    para_number: number;
    validated: boolean;
  }>;
}

interface Judgment {
  id: string;
  case_name: string;
  court: string;
  paragraph_count: number;
}

export default function JudgmentDiscussionModule() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const [judgments, setJudgments] = useState<Judgment[]>([]);
  const [threadId, setThreadId] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const chatEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    loadJudgments();
  }, []);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function loadJudgments() {
    try {
      const res = await fetch(`${apiBase}/api/judgment-discussion/judgments`, {
        headers: await getAuthHeadersAsync(),
      });
      if (res.ok) {
        const data = await res.json();
        setJudgments(data.judgments || []);
      }
    } catch (err) {
      console.error("Failed to load judgments:", err);
    }
  }

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;

    try {
      setUploading(true);
      setError("");

      const formData = new FormData();
      formData.append("file", file);

      const headers = await getAuthHeadersAsync();

      const res = await fetch(`${apiBase}/api/judgment-discussion/judgments/upload-pdf`, {
        method: "POST",
        headers: { Authorization: headers.Authorization },
        body: formData,
      });

      if (res.ok) {
        loadJudgments();
      } else {
        const err = await res.json();
        setError(err.detail || "Upload failed");
      }
    } catch (err) {
      setError("Upload failed");
    } finally {
      setUploading(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  }

  async function sendMessage() {
    if (!query.trim() || loading) return;

    const userQuery = query.trim();
    setQuery("");
    setLoading(true);
    setError("");

    const userMessage: Message = {
      id: Date.now().toString(),
      role: "user",
      content: userQuery,
    };
    setMessages(prev => [...prev, userMessage]);

    try {
      let currentThreadId = threadId;

      if (!currentThreadId && judgments.length > 0) {
        const threadRes = await fetch(`${apiBase}/api/judgment-discussion/threads`, {
          method: "POST",
          headers: await getAuthHeadersAsync(),
          body: JSON.stringify({
            title: userQuery.substring(0, 50),
            judgment_ids: judgments.map(j => j.id),
          }),
        });

        if (threadRes.ok) {
          const threadData = await threadRes.json();
          currentThreadId = threadData.thread_id;
          setThreadId(currentThreadId);
        } else {
          throw new Error("Failed to create thread");
        }
      }

      if (!currentThreadId) {
        throw new Error("Upload a judgment first");
      }

      const turnRes = await fetch(`${apiBase}/api/judgment-discussion/threads/${currentThreadId}/turn`, {
        method: "POST",
        headers: await getAuthHeadersAsync(),
        body: JSON.stringify({ query: userQuery, top_k: 15 }),
      });

      if (turnRes.ok) {
        const turnData = await turnRes.json();
        const turn = turnData.turn;

        const assistantMessage: Message = {
          id: turn.id,
          role: "assistant",
          content: turn.response_text || "No relevant information found.",
          citations: turn.citations || [],
        };

        setMessages(prev => [...prev, assistantMessage]);
      } else {
        const err = await turnRes.json();
        throw new Error(err.detail || "Failed to process");
      }
    } catch (err: any) {
      setError(err.message || "Failed");
      setMessages(prev => prev.slice(0, -1));
    } finally {
      setLoading(false);
    }
  }

  function startNew() {
    setMessages([]);
    setThreadId(null);
    setError("");
  }

  return (
    <div className="flex flex-col h-full bg-white dark:bg-black">
      {/* Header */}
      <div className="flex-shrink-0 h-12 px-4 flex items-center justify-between border-b border-neutral-200 dark:border-neutral-800">
        <div className="flex items-center gap-2">
          <Scale className="w-4 h-4 text-neutral-500" />
          <span className="text-sm font-medium text-neutral-700 dark:text-neutral-300">
            Judgment Discussion
          </span>
          {judgments.length > 0 && (
            <span className="text-xs text-neutral-400">
              ({judgments.length})
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf"
            onChange={handleFileUpload}
            className="hidden"
          />
          <button
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading}
            className="h-8 px-3 text-sm font-medium text-neutral-600 dark:text-neutral-300 hover:text-neutral-900 dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-neutral-800 rounded-lg transition-colors disabled:opacity-50"
          >
            {uploading ? (
              <Loader2 className="w-4 h-4 inline animate-spin" />
            ) : (
              <>
                <Upload className="w-4 h-4 inline mr-1.5" />
                Upload
              </>
            )}
          </button>
          {messages.length > 0 && (
            <button
              onClick={startNew}
              className="h-8 px-3 text-sm font-medium text-neutral-600 dark:text-neutral-300 hover:text-neutral-900 dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-neutral-800 rounded-lg transition-colors"
            >
              <RotateCcw className="w-4 h-4 inline mr-1.5" />
              New
            </button>
          )}
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4" style={{ paddingBottom: "100px" }}>
        {messages.length === 0 && !loading && (
          <div className="flex items-center justify-center h-full text-center px-4">
            <div className="space-y-3 max-w-md">
              <Scale className="w-10 h-10 mx-auto text-neutral-300 dark:text-neutral-600" />
              <h3 className="text-lg font-medium text-neutral-700 dark:text-neutral-200">
                Judgment Discussion
              </h3>
              <p className="text-sm text-neutral-500 dark:text-neutral-400">
                {judgments.length === 0
                  ? "Upload judgment PDFs, then ask questions."
                  : "Ask questions about your uploaded judgments."}
              </p>
            </div>
          </div>
        )}

        {messages.map((message) => (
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
              className={`max-w-[80%] ${
                message.role === "user"
                  ? "bg-neutral-800 dark:bg-neutral-700 text-white rounded-2xl rounded-br-md px-4 py-2.5"
                  : "bg-white dark:bg-neutral-900 text-neutral-800 dark:text-neutral-100 rounded-2xl rounded-bl-md px-4 py-3 border border-neutral-200 dark:border-neutral-700"
              }`}
            >
              <div className="whitespace-pre-wrap leading-relaxed text-sm">
                {message.content}
              </div>

              {message.citations && message.citations.length > 0 && (
                <div className="mt-3 pt-2 border-t border-neutral-200 dark:border-neutral-700">
                  <p className="text-[10px] font-medium text-neutral-400 dark:text-neutral-500 mb-1.5">
                    Citations ({message.citations.length})
                  </p>
                  <div className="space-y-1">
                    {message.citations.slice(0, 5).map((cit, idx) => (
                      <div
                        key={idx}
                        className="flex items-center gap-1.5 text-[11px] text-neutral-500 dark:text-neutral-400"
                      >
                        <CheckCircle className="w-3 h-3 text-green-500" />
                        <span>{cit.case_name}, Para {cit.para_number}</span>
                      </div>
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

        {loading && (
          <div className="flex gap-3 justify-start">
            <div className="flex-shrink-0 w-7 h-7 rounded-full bg-neutral-200 dark:bg-neutral-800 border border-neutral-300 dark:border-neutral-700 flex items-center justify-center mt-1">
              <span className="text-xs font-medium text-neutral-600 dark:text-neutral-400">AI</span>
            </div>
            <div className="bg-neutral-100 dark:bg-neutral-900 rounded-2xl rounded-bl-md px-4 py-3 border border-neutral-200 dark:border-neutral-800">
              <div className="flex items-center gap-2">
                <div className="flex gap-1">
                  <div className="w-2 h-2 rounded-full bg-neutral-400 animate-pulse" />
                  <div className="w-2 h-2 rounded-full bg-neutral-400 animate-pulse" style={{ animationDelay: "150ms" }} />
                  <div className="w-2 h-2 rounded-full bg-neutral-400 animate-pulse" style={{ animationDelay: "300ms" }} />
                </div>
                <span className="text-sm text-neutral-500">Analyzing</span>
              </div>
            </div>
          </div>
        )}

        {error && (
          <div className="flex justify-center">
            <div className="px-4 py-2 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg text-red-600 dark:text-red-400 text-sm flex items-center gap-2">
              {error}
              <button onClick={() => setError("")} className="hover:text-red-800 dark:hover:text-red-200">
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>
        )}

        <div ref={chatEndRef} />
      </div>

      {/* Input */}
      <div className="flex-shrink-0 p-4 border-t border-neutral-200 dark:border-neutral-800 bg-white dark:bg-black">
        <div className="max-w-3xl mx-auto flex items-end gap-3">
          <textarea
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                sendMessage();
              }
            }}
            placeholder={judgments.length === 0 ? "Upload a judgment first..." : "Ask about the judgments..."}
            disabled={loading || judgments.length === 0}
            rows={1}
            className="flex-1 px-4 py-2.5 border border-neutral-200 dark:border-neutral-700 rounded-xl bg-white dark:bg-neutral-900 text-neutral-800 dark:text-neutral-200 text-sm resize-none focus:outline-none focus:ring-2 focus:ring-neutral-400 disabled:opacity-50 disabled:cursor-not-allowed"
          />
          <button
            onClick={sendMessage}
            disabled={!query.trim() || loading || judgments.length === 0}
            className="flex items-center justify-center w-10 h-10 bg-neutral-800 dark:bg-neutral-200 text-white dark:text-neutral-800 rounded-xl hover:bg-neutral-700 dark:hover:bg-neutral-300 disabled:opacity-50 transition-colors"
          >
            {loading ? (
              <Loader2 className="w-5 h-5 animate-spin" />
            ) : (
              <Send className="w-5 h-5" />
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
