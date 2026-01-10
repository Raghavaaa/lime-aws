/**
 * Property Opinion Module - PO3 Pipeline
 * Upload PDF → Process → View Opinion
 */

"use client";

import React, { useState, useRef } from "react";
import { Button } from "@/components/ui/button";
import { apiBase, getAuthHeadersAsync } from "@/lib/config";
import { saveHistoryItem } from "@/lib/historyStorage";

type Stage = "idle" | "uploading" | "processing" | "done" | "error";

interface SessionState {
  sessionId: string;
  opinion: string;
  verdict: string;
  totalPages: number;
  processingTime: number;
}

export default function PropertyOpinionModule() {
  const [stage, setStage] = useState<Stage>("idle");
  const [session, setSession] = useState<SessionState | null>(null);
  const [error, setError] = useState("");
  const [filename, setFilename] = useState("");
  const [progress, setProgress] = useState("");

  const fileInputRef = useRef<HTMLInputElement>(null);

  async function uploadAndGenerate(file: File) {
    setFilename(file.name);
    setStage("uploading");
    setProgress("Uploading PDF...");
    setError("");

    try {
      const headers = await getAuthHeadersAsync();

      // Upload PDF
      const formData = new FormData();
      formData.append("file", file);

      const uploadRes = await fetch(`${apiBase}/api/property-opinion-3/upload`, {
        method: "POST",
        headers: { Authorization: headers.Authorization },
        body: formData,
      });

      if (!uploadRes.ok) {
        const err = await uploadRes.text();
        throw new Error(err || "Upload failed");
      }
      const uploadData = await uploadRes.json();
      const sid = uploadData.session_id;
      const totalPages = uploadData.total_pages;

      // Process pipeline
      setStage("processing");
      setProgress(`Processing ${totalPages} pages...`);

      const processForm = new FormData();
      processForm.append("session_id", sid);
      processForm.append("language", "english");

      const processRes = await fetch(`${apiBase}/api/property-opinion-3/process`, {
        method: "POST",
        headers: { Authorization: headers.Authorization },
        body: processForm,
      });

      if (!processRes.ok) {
        const err = await processRes.text();
        throw new Error(err || "Processing failed");
      }
      const processData = await processRes.json();

      setSession({
        sessionId: sid,
        opinion: processData.opinion,
        verdict: processData.verdict,
        totalPages: totalPages,
        processingTime: processData.total_processing_time_seconds
      });
      setStage("done");

      // Save to history
      saveHistoryItem({
        id: sid,
        title: file.name.replace(/\.[^/.]+$/, "") || "Property Opinion",
        tool: "property_opinion",
        type: "property_opinion",
        timestamp: Date.now(),
        preview: processData.opinion?.substring(0, 200) || "",
        data: { session_id: sid, verdict: processData.verdict }
      });
      window.dispatchEvent(new Event("historyRefresh"));

    } catch (err: any) {
      setError(err.message || "Something went wrong");
      setStage("error");
    }
  }

  function handleReset() {
    setStage("idle");
    setSession(null);
    setError("");
    setFilename("");
    setProgress("");
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  function getVerdictStyle(v: string) {
    switch (v) {
      case "SAFE_TO_BUY": return "bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-400";
      case "PROCEED_WITH_CAUTION": return "bg-yellow-100 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-400";
      case "HIGH_RISK": return "bg-orange-100 text-orange-800 dark:bg-orange-900/30 dark:text-orange-400";
      case "DO_NOT_BUY": return "bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-400";
      default: return "bg-neutral-100 text-neutral-800 dark:bg-neutral-800 dark:text-neutral-300";
    }
  }

  return (
    <div className="h-full flex flex-col bg-white dark:bg-black">
      {/* Header */}
      {session && stage === "done" && (
        <div className="flex items-center justify-between px-4 py-2 border-b border-neutral-200 dark:border-neutral-800">
          <div className="flex items-center gap-3">
            <span className="text-sm font-medium text-neutral-900 dark:text-white">
              {filename.replace(/\.[^/.]+$/, "")}
            </span>
            <span className={`px-2 py-0.5 rounded text-xs ${getVerdictStyle(session.verdict)}`}>
              {session.verdict.replace(/_/g, " ")}
            </span>
            <span className="text-xs text-neutral-400">{session.totalPages} pages</span>
          </div>
          <Button onClick={handleReset} variant="ghost" size="sm">New</Button>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 overflow-y-auto">

        {/* IDLE - Upload */}
        {stage === "idle" && (
          <div className="flex items-center justify-center h-full p-6">
            <div
              onClick={() => fileInputRef.current?.click()}
              className="max-w-md w-full border-2 border-dashed border-neutral-300 dark:border-neutral-700 rounded-lg p-12 text-center hover:border-neutral-400 dark:hover:border-neutral-600 cursor-pointer transition-colors"
            >
              <p className="text-neutral-600 dark:text-neutral-300 mb-1">Upload Property Document</p>
              <p className="text-xs text-neutral-400">PDF (Max 50MB)</p>
            </div>
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf"
              onChange={(e) => e.target.files?.[0] && uploadAndGenerate(e.target.files[0])}
              className="hidden"
            />
          </div>
        )}

        {/* PROCESSING */}
        {(stage === "uploading" || stage === "processing") && (
          <div className="flex items-center justify-center h-full">
            <div className="text-center">
              <div className="flex justify-center gap-1 mb-3">
                <div className="w-2 h-2 rounded-full bg-neutral-400 animate-pulse" />
                <div className="w-2 h-2 rounded-full bg-neutral-400 animate-pulse" style={{ animationDelay: "150ms" }} />
                <div className="w-2 h-2 rounded-full bg-neutral-400 animate-pulse" style={{ animationDelay: "300ms" }} />
              </div>
              <p className="text-sm text-neutral-500">{progress}</p>
            </div>
          </div>
        )}

        {/* DONE - Show Opinion */}
        {stage === "done" && session && (
          <div className="p-4">
            <div className="max-w-4xl mx-auto">
              <div className="bg-neutral-50 dark:bg-neutral-900 rounded-lg p-6">
                <div className="whitespace-pre-wrap text-sm leading-relaxed text-neutral-800 dark:text-neutral-200">
                  {session.opinion}
                </div>
              </div>
              {session.processingTime && (
                <p className="text-xs text-neutral-400 mt-2 text-right">
                  Processed in {session.processingTime}s
                </p>
              )}
            </div>
          </div>
        )}

        {/* ERROR */}
        {stage === "error" && (
          <div className="flex items-center justify-center h-full p-6">
            <div className="text-center">
              <p className="text-red-600 dark:text-red-400 mb-4">{error}</p>
              <Button onClick={handleReset} variant="outline" size="sm">Try Again</Button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
