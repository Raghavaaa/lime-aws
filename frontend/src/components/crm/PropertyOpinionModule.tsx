/**
 * Property Opinion Module - Clean Architecture
 * Pipeline: Upload → Process (Split + Gemini OCR + Filter + DeepSeek Opinion)
 */

"use client";

import React, { useState, useRef } from "react";
import { Button } from "@/components/ui/button";
import { apiBase } from "@/lib/config";
import { saveHistoryItem } from "@/lib/historyStorage";

type Stage = "idle" | "uploading" | "processing" | "complete" | "error";

export default function PropertyOpinionModule() {
  const [stage, setStage] = useState<Stage>("idle");
  const [sessionId, setSessionId] = useState<string>("");
  const [opinion, setOpinion] = useState<string>("");
  const [verdict, setVerdict] = useState<string>("");
  const [error, setError] = useState<string>("");
  const [filename, setFilename] = useState<string>("");
  const [progress, setProgress] = useState<string>("");
  const [totalPages, setTotalPages] = useState<number>(0);
  const fileInputRef = useRef<HTMLInputElement>(null);

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const files = e.target.files;
    if (!files || files.length === 0) return;

    const file = files[0];
    if (file.size > 50 * 1024 * 1024) {
      setError("File exceeds 50MB limit");
      setStage("error");
      return;
    }

    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setError("Only PDF files are accepted");
      setStage("error");
      return;
    }

    setFilename(file.name);
    setStage("uploading");
    setProgress("Uploading document...");
    setError("");

    try {
      // Stage 1: Upload PDF
      const formData = new FormData();
      formData.append("file", file);

      const uploadRes = await fetch(`${apiBase}/api/property-opinion-3/upload`, {
        method: "POST",
        body: formData,
      });

      if (!uploadRes.ok) {
        const err = await uploadRes.json().catch(() => ({ detail: "Upload failed" }));
        throw new Error(err.detail || "Upload failed");
      }

      const uploadData = await uploadRes.json();
      const sid = uploadData.session_id;
      setSessionId(sid);
      setTotalPages(uploadData.total_pages);
      setProgress(`Uploaded ${uploadData.total_pages} page(s). Processing...`);

      // Stage 2: Process (OCR + Filter + Generate Opinion)
      setStage("processing");
      setProgress("Running OCR and generating opinion...");

      const processForm = new FormData();
      processForm.append("session_id", sid);
      processForm.append("language", "english");

      const processRes = await fetch(`${apiBase}/api/property-opinion-3/process`, {
        method: "POST",
        body: processForm,
      });

      if (!processRes.ok) {
        const err = await processRes.json().catch(() => ({ detail: "Processing failed" }));
        throw new Error(err.detail || "Processing failed");
      }

      const processData = await processRes.json();
      setOpinion(processData.opinion || "");
      setVerdict(processData.verdict || "");
      setStage("complete");

      // Save to history
      saveHistoryItem({
        id: sid,
        title: file.name.replace(/\.[^/.]+$/, "") || "Property Opinion",
        tool: "property_opinion",
        type: "property_opinion",
        scope: "general",
        timestamp: Date.now(),
        preview: (processData.opinion || "").substring(0, 200),
        data: {
          session_id: sid,
          content: processData.opinion,
          verdict: processData.verdict,
          filename: file.name
        }
      });

      window.dispatchEvent(new Event("historyRefresh"));

    } catch (err: any) {
      console.error("Pipeline error:", err);
      setError(err.message || "Something went wrong");
      setStage("error");
    }
  }

  function handleReset() {
    setStage("idle");
    setSessionId("");
    setOpinion("");
    setVerdict("");
    setError("");
    setFilename("");
    setProgress("");
    setTotalPages(0);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  }

  function getVerdictColor(v: string) {
    switch (v) {
      case "SAFE_TO_BUY": return "bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-400";
      case "PROCEED_WITH_CAUTION": return "bg-yellow-100 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-400";
      case "HIGH_RISK": return "bg-orange-100 text-orange-800 dark:bg-orange-900/30 dark:text-orange-400";
      case "DO_NOT_BUY": return "bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-400";
      default: return "bg-neutral-100 text-neutral-800 dark:bg-neutral-800 dark:text-neutral-300";
    }
  }

  return (
    <div className="h-full flex flex-col bg-neutral-50 dark:bg-neutral-950">
      {/* Header when complete */}
      {stage === "complete" && (
        <div className="flex items-center justify-between px-6 py-4 border-b border-neutral-200 dark:border-neutral-800">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-full bg-green-100 dark:bg-green-900/30 flex items-center justify-center">
              <span className="text-green-600 dark:text-green-400 font-bold">✓</span>
            </div>
            <div>
              <h2 className="font-semibold text-neutral-900 dark:text-white">
                {filename.replace(/\.[^/.]+$/, "") || "Property Opinion"}
              </h2>
              <p className="text-sm text-neutral-500">{totalPages} page(s) analyzed</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            {verdict && (
              <span className={`px-3 py-1 rounded-full text-sm font-medium ${getVerdictColor(verdict)}`}>
                {verdict.replace(/_/g, " ")}
              </span>
            )}
            <Button onClick={handleReset} variant="outline" size="sm">
              New Opinion
            </Button>
          </div>
        </div>
      )}

      {/* Main content */}
      <div className="flex-1 overflow-y-auto p-6">
        {/* Idle - Upload */}
        {stage === "idle" && (
          <div className="max-w-xl mx-auto mt-20">
            <div className="text-center mb-8">
              <h2 className="text-2xl font-semibold text-neutral-900 dark:text-white mb-2">
                Property Opinion
              </h2>
              <p className="text-neutral-500 dark:text-neutral-400">
                Upload property documents to generate a legal opinion
              </p>
            </div>

            <div
              onClick={() => fileInputRef.current?.click()}
              className="border-2 border-dashed border-neutral-300 dark:border-neutral-700 rounded-xl p-12 text-center hover:border-neutral-400 dark:hover:border-neutral-600 cursor-pointer transition-colors bg-white dark:bg-neutral-900"
            >
              <p className="font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                Click to upload document
              </p>
              <p className="text-sm text-neutral-500">
                PDF files (Max 50MB)
              </p>
            </div>

            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf"
              onChange={handleUpload}
              className="hidden"
            />
          </div>
        )}

        {/* Processing stages */}
        {(stage === "uploading" || stage === "processing") && (
          <div className="max-w-xl mx-auto mt-20">
            <div className="bg-white dark:bg-neutral-900 rounded-xl p-8 border border-neutral-200 dark:border-neutral-800">
              {/* Progress indicator */}
              <div className="flex items-center justify-between mb-8">
                <Step num={1} label="Upload" active={stage === "uploading"} done={stage === "processing"} />
                <div className={`flex-1 h-0.5 mx-2 ${stage === "processing" ? "bg-green-500" : "bg-neutral-200 dark:bg-neutral-700"}`} />
                <Step num={2} label="Process" active={stage === "processing"} done={false} />
              </div>

              <div className="text-center">
                <div className="flex justify-center gap-1 mb-4">
                  <div className="w-2 h-2 rounded-full bg-neutral-600 animate-pulse" style={{ animationDelay: '0ms' }} />
                  <div className="w-2 h-2 rounded-full bg-neutral-600 animate-pulse" style={{ animationDelay: '150ms' }} />
                  <div className="w-2 h-2 rounded-full bg-neutral-600 animate-pulse" style={{ animationDelay: '300ms' }} />
                </div>
                <h3 className="font-medium text-neutral-900 dark:text-white mb-1">
                  {progress}
                </h3>
                {filename && (
                  <p className="text-sm text-neutral-500">{filename}</p>
                )}
                {stage === "processing" && (
                  <p className="text-xs text-neutral-400 mt-2">
                    This may take 30-60 seconds...
                  </p>
                )}
              </div>
            </div>
          </div>
        )}

        {/* Complete - Show opinion */}
        {stage === "complete" && opinion && (
          <div className="max-w-3xl mx-auto">
            <div className="bg-white dark:bg-neutral-900 rounded-xl border border-neutral-200 dark:border-neutral-800 overflow-hidden">
              <div className="p-6">
                <div className="prose prose-neutral dark:prose-invert max-w-none">
                  <div className="whitespace-pre-wrap text-sm leading-relaxed">
                    {opinion}
                  </div>
                </div>
              </div>
              <div className="px-6 py-4 bg-neutral-50 dark:bg-neutral-800/50 border-t border-neutral-200 dark:border-neutral-700">
                <div className="flex items-center justify-between text-sm text-neutral-500">
                  <span>{opinion.length.toLocaleString()} characters</span>
                  <span>{opinion.split(/\s+/).length.toLocaleString()} words</span>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Error */}
        {stage === "error" && (
          <div className="max-w-xl mx-auto mt-20">
            <div className="bg-red-50 dark:bg-red-900/20 rounded-xl p-8 text-center border border-red-200 dark:border-red-800">
              <h3 className="font-medium text-red-800 dark:text-red-300 mb-2">
                {error || "Something went wrong"}
              </h3>
              <Button onClick={handleReset} variant="outline" className="mt-4">
                Try Again
              </Button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function Step({ num, label, active, done }: { num: number; label: string; active: boolean; done: boolean }) {
  return (
    <div className="flex flex-col items-center">
      <div className={`
        w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium transition-colors
        ${done ? "bg-green-500 text-white" : active ? "bg-neutral-800 dark:bg-neutral-200 text-white dark:text-black" : "bg-neutral-200 dark:bg-neutral-700 text-neutral-500"}
      `}>
        {done ? "✓" : num}
      </div>
      <span className={`text-xs mt-1 ${active || done ? "text-neutral-600 dark:text-neutral-300" : "text-neutral-400"}`}>
        {label}
      </span>
    </div>
  );
}
