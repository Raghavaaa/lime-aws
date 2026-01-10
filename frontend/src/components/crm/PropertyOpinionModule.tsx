/**
 * Property Opinion Module - PO3 with Decision Flow
 * Upload -> Process -> Decision (Approve/Reject/Add Docs)
 */

"use client";

import React, { useState, useRef, useEffect } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Input } from "@/components/ui/input";
import { apiBase, getAuthHeadersAsync } from "@/lib/config";
import { saveHistoryItem } from "@/lib/historyStorage";
import { useUser } from "@clerk/nextjs";

type Stage = "idle" | "uploading" | "processing" | "decision" | "awaiting_docs" | "approved" | "error";
type ActionType = "approve" | "reject" | "add_docs";

interface SessionState {
  sessionId: string;
  currentIteration: number;
  opinion: string;
  verdict: string;
  totalPages: number;
}

export default function PropertyOpinionModule() {
  const { user: clerkUser } = useUser();
  const [stage, setStage] = useState<Stage>("idle");
  const [session, setSession] = useState<SessionState | null>(null);
  const [error, setError] = useState("");
  const [filename, setFilename] = useState("");
  const [progress, setProgress] = useState("");

  // Decision state
  const [selectedAction, setSelectedAction] = useState<ActionType>("approve");
  const [promptText, setPromptText] = useState("");

  // Letterhead config
  const [letterheadConfig, setLetterheadConfig] = useState({
    lawyer_name: "",
    designation: "Advocate",
    enrollment_no: "",
    address: "",
    contact: ""
  });

  // Additional docs
  const [additionalFiles, setAdditionalFiles] = useState<File[]>([]);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const addDocsInputRef = useRef<HTMLInputElement>(null);

  // Fetch user profile
  useEffect(() => {
    async function fetchUserProfile() {
      try {
        const headers = await getAuthHeadersAsync();
        const res = await fetch(`${apiBase}/api/crm/profile`, {
          headers: { Authorization: headers.Authorization },
        });
        if (res.ok) {
          const data = await res.json();
          setLetterheadConfig(prev => ({
            ...prev,
            lawyer_name: data.full_name || clerkUser?.fullName || "",
            enrollment_no: data.enrollment_no || data.bar_enrollment || "",
            address: data.address || "",
            contact: data.phone || ""
          }));
        }
      } catch {
        if (clerkUser?.fullName) {
          setLetterheadConfig(prev => ({
            ...prev,
            lawyer_name: clerkUser.fullName || ""
          }));
        }
      }
    }
    fetchUserProfile();
  }, [clerkUser]);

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
        currentIteration: processData.iteration || 1,
        opinion: processData.opinion,
        verdict: processData.verdict,
        totalPages: totalPages
      });
      setStage("decision");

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

  async function handleDecision() {
    if (!session) return;

    const headers = await getAuthHeadersAsync();

    if (selectedAction === "approve") {
      setStage("processing");
      setProgress("Generating letterhead...");

      try {
        const res = await fetch(`${apiBase}/api/property-opinion-3/decide`, {
          method: "POST",
          headers: {
            Authorization: headers.Authorization,
            "Content-Type": "application/json"
          },
          body: JSON.stringify({
            session_id: session.sessionId,
            action: "approve",
            prompt: promptText || null,
            ...letterheadConfig
          }),
        });

        if (!res.ok) throw new Error("Approval failed");
        setStage("approved");
        setPromptText("");

      } catch (err: any) {
        setError(err.message);
        setStage("error");
      }

    } else if (selectedAction === "reject") {
      if (!promptText.trim()) return;

      setStage("processing");
      setProgress("Regenerating opinion...");

      try {
        const res = await fetch(`${apiBase}/api/property-opinion-3/decide`, {
          method: "POST",
          headers: {
            Authorization: headers.Authorization,
            "Content-Type": "application/json"
          },
          body: JSON.stringify({
            session_id: session.sessionId,
            action: "reject",
            prompt: promptText
          }),
        });

        if (!res.ok) throw new Error("Regeneration failed");
        const data = await res.json();

        setSession({
          ...session,
          currentIteration: data.iteration,
          opinion: data.opinion,
          verdict: data.verdict
        });
        setStage("decision");
        setPromptText("");

      } catch (err: any) {
        setError(err.message);
        setStage("error");
      }

    } else if (selectedAction === "add_docs") {
      setStage("processing");
      setProgress("Marking for additional documents...");

      try {
        const res = await fetch(`${apiBase}/api/property-opinion-3/decide`, {
          method: "POST",
          headers: {
            Authorization: headers.Authorization,
            "Content-Type": "application/json"
          },
          body: JSON.stringify({
            session_id: session.sessionId,
            action: "add_docs",
            prompt: promptText || null
          }),
        });

        if (!res.ok) throw new Error("Request failed");
        setStage("awaiting_docs");
        setPromptText("");

      } catch (err: any) {
        setError(err.message);
        setStage("error");
      }
    }
  }

  async function handleAddDocsAndRegenerate() {
    if (!session || additionalFiles.length === 0) return;

    setStage("processing");
    setProgress("Processing additional documents...");

    try {
      const headers = await getAuthHeadersAsync();
      const formData = new FormData();
      formData.append("session_id", session.sessionId);
      additionalFiles.forEach(f => formData.append("files", f));
      formData.append("regenerate", "true");
      if (promptText) formData.append("prompt", promptText);

      const res = await fetch(`${apiBase}/api/property-opinion-3/add-documents`, {
        method: "POST",
        headers: { Authorization: headers.Authorization },
        body: formData,
      });

      if (!res.ok) throw new Error("Upload failed");
      const data = await res.json();

      setSession({
        ...session,
        currentIteration: data.iteration,
        opinion: data.opinion,
        verdict: data.verdict
      });
      setStage("decision");
      setAdditionalFiles([]);
      setPromptText("");

    } catch (err: any) {
      setError(err.message);
      setStage("error");
    }
  }

  function handleReset() {
    setStage("idle");
    setSession(null);
    setError("");
    setFilename("");
    setProgress("");
    setSelectedAction("approve");
    setPromptText("");
    setAdditionalFiles([]);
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

  function getPlaceholder() {
    switch (selectedAction) {
      case "approve": return "Add any notes for the letterhead (optional)...";
      case "reject": return "What needs to be changed or corrected...";
      case "add_docs": return "Notes about documents to add (optional)...";
    }
  }

  function canSubmit() {
    if (!session) return false;
    if (selectedAction === "reject" && !promptText.trim()) return false;
    return true;
  }

  return (
    <div className="h-full flex flex-col bg-white dark:bg-black">
      {/* Header */}
      {session && stage !== "idle" && (
        <div className="flex items-center justify-between px-4 py-2 border-b border-neutral-200 dark:border-neutral-800">
          <div className="flex items-center gap-3">
            <span className="text-sm font-medium text-neutral-900 dark:text-white">
              {filename.replace(/\.[^/.]+$/, "")}
            </span>
            {session.verdict && (
              <span className={`px-2 py-0.5 rounded text-xs ${getVerdictStyle(session.verdict)}`}>
                {session.verdict.replace(/_/g, " ")}
              </span>
            )}
            <span className="text-xs text-neutral-400">v{session.currentIteration}</span>
          </div>
          <Button onClick={handleReset} variant="ghost" size="sm">New</Button>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 overflow-y-auto" style={{ paddingBottom: stage === "decision" ? "200px" : "0" }}>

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

        {/* DECISION - Opinion with action selection */}
        {stage === "decision" && session && (
          <div className="p-4">
            <div className="max-w-4xl mx-auto">
              <div className="bg-neutral-50 dark:bg-neutral-900 rounded-lg p-6">
                <div className="whitespace-pre-wrap text-sm leading-relaxed text-neutral-800 dark:text-neutral-200">
                  {session.opinion}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* AWAITING DOCS */}
        {stage === "awaiting_docs" && session && (
          <div className="flex items-center justify-center h-full p-6">
            <div className="max-w-md w-full">
              <h3 className="text-sm font-medium text-neutral-900 dark:text-white mb-4">
                Upload Additional Documents
              </h3>
              <div
                onClick={() => addDocsInputRef.current?.click()}
                className="border-2 border-dashed border-neutral-300 dark:border-neutral-700 rounded-lg p-6 text-center cursor-pointer hover:border-neutral-400 mb-4"
              >
                {additionalFiles.length > 0 ? (
                  <div className="space-y-1">
                    {additionalFiles.map((f, i) => (
                      <p key={i} className="text-sm text-neutral-600 dark:text-neutral-400">{f.name}</p>
                    ))}
                  </div>
                ) : (
                  <p className="text-sm text-neutral-500">Click to select PDF files</p>
                )}
              </div>
              <input
                ref={addDocsInputRef}
                type="file"
                accept=".pdf"
                multiple
                onChange={(e) => setAdditionalFiles(Array.from(e.target.files || []))}
                className="hidden"
              />
              <Textarea
                value={promptText}
                onChange={(e) => setPromptText(e.target.value)}
                placeholder="Notes about these documents (optional)..."
                className="mb-4 text-sm"
              />
              <Button
                onClick={handleAddDocsAndRegenerate}
                disabled={additionalFiles.length === 0}
                className="w-full"
              >
                Upload & Regenerate
              </Button>
            </div>
          </div>
        )}

        {/* APPROVED */}
        {stage === "approved" && session && (
          <div className="p-4">
            <div className="max-w-4xl mx-auto">
              <div className="text-center mb-4">
                <span className="inline-block px-3 py-1 bg-green-100 dark:bg-green-900/30 text-green-800 dark:text-green-400 text-sm rounded-full">
                  Approved
                </span>
              </div>
              <div className="bg-neutral-50 dark:bg-neutral-900 rounded-lg p-6">
                <div className="whitespace-pre-wrap text-sm leading-relaxed text-neutral-800 dark:text-neutral-200">
                  {session.opinion}
                </div>
              </div>
              <div className="mt-4 text-center">
                <a
                  href={`${apiBase}/api/property-opinion-3/download/${session.sessionId}`}
                  className="inline-flex items-center px-4 py-2 bg-neutral-900 dark:bg-white text-white dark:text-black text-sm rounded-lg hover:opacity-90"
                >
                  Download PDF
                </a>
              </div>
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

      {/* BOTTOM ACTION BAR - Only in decision stage */}
      {stage === "decision" && session && (
        <div className="absolute bottom-0 left-0 right-0 bg-white dark:bg-neutral-900 border-t border-neutral-200 dark:border-neutral-800 p-4">
          {/* Action Selection */}
          <div className="flex gap-2 mb-3">
            <button
              onClick={() => setSelectedAction("approve")}
              className={`px-3 py-1.5 text-sm rounded-lg transition-colors ${
                selectedAction === "approve"
                  ? "bg-green-600 text-white"
                  : "bg-neutral-100 dark:bg-neutral-800 text-neutral-600 dark:text-neutral-400 hover:bg-neutral-200 dark:hover:bg-neutral-700"
              }`}
            >
              Approve
            </button>
            <button
              onClick={() => setSelectedAction("reject")}
              className={`px-3 py-1.5 text-sm rounded-lg transition-colors ${
                selectedAction === "reject"
                  ? "bg-neutral-800 dark:bg-neutral-200 text-white dark:text-black"
                  : "bg-neutral-100 dark:bg-neutral-800 text-neutral-600 dark:text-neutral-400 hover:bg-neutral-200 dark:hover:bg-neutral-700"
              }`}
            >
              Reject & Modify
            </button>
            <button
              onClick={() => setSelectedAction("add_docs")}
              className={`px-3 py-1.5 text-sm rounded-lg transition-colors ${
                selectedAction === "add_docs"
                  ? "bg-neutral-800 dark:bg-neutral-200 text-white dark:text-black"
                  : "bg-neutral-100 dark:bg-neutral-800 text-neutral-600 dark:text-neutral-400 hover:bg-neutral-200 dark:hover:bg-neutral-700"
              }`}
            >
              Add Documents
            </button>
          </div>

          {/* Letterhead Config for Approve */}
          {selectedAction === "approve" && (
            <div className="grid grid-cols-2 gap-2 mb-3">
              <Input
                placeholder="Advocate Name"
                value={letterheadConfig.lawyer_name}
                onChange={(e) => setLetterheadConfig({ ...letterheadConfig, lawyer_name: e.target.value })}
                className="text-sm h-9"
              />
              <Input
                placeholder="Enrollment No."
                value={letterheadConfig.enrollment_no}
                onChange={(e) => setLetterheadConfig({ ...letterheadConfig, enrollment_no: e.target.value })}
                className="text-sm h-9"
              />
            </div>
          )}

          {/* Prompt Input */}
          <div className="flex gap-2">
            <Textarea
              value={promptText}
              onChange={(e) => setPromptText(e.target.value)}
              placeholder={getPlaceholder()}
              className="flex-1 min-h-[48px] max-h-[100px] text-sm resize-none"
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey && canSubmit()) {
                  e.preventDefault();
                  handleDecision();
                }
              }}
            />
            <Button
              onClick={handleDecision}
              disabled={!canSubmit()}
              className={`h-12 px-6 ${
                selectedAction === "approve"
                  ? "bg-green-600 hover:bg-green-700 text-white"
                  : ""
              }`}
            >
              {selectedAction === "approve" ? "Approve" : selectedAction === "reject" ? "Regenerate" : "Continue"}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
