/**
 * Property Opinion V2 Enhanced Module
 * Same flow as Property IQ, uses V2 Enhanced backend
 */

"use client";

import React, { useState, useEffect, useRef } from "react";
import {
  Upload, FileText, Edit2, Save, X, Plus, RefreshCw, RotateCcw,
  CheckCircle2, XCircle, AlertTriangle, BarChart3, AlertCircle
} from "lucide-react";
import { useCRM } from "@/contexts/CRMContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { apiBase, getAuthHeadersAsync } from "@/lib/config";
import { saveHistoryItem } from "@/lib/historyStorage";

type ProcessingStatus = "idle" | "uploading" | "processing" | "generating" | "ready" | "failed";

interface V2Metadata {
  completeness_score: number;
  confidence_level: string;
  documents_classified: any[];
  missing_documents: string[];
  legal_validity_score: number;
}

interface Opinion {
  content: string;
  created_at: string;
  title?: string;
  filename?: string;
  opinion_id?: string;
  file_ids?: string[];
  v2_metadata?: V2Metadata;
}

interface UploadedFile {
  file_id: string;
  filename: string;
  size: number;
  status: "uploading" | "processing" | "ready" | "failed";
}

function formatContent(content: string): React.ReactNode {
  if (!content) return null;
  const parts = content.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      const boldText = part.slice(2, -2);
      return <strong key={index} className="font-semibold text-neutral-800 dark:text-neutral-100">{boldText}</strong>;
    }
    return <span key={index}>{part.replace(/\*/g, '')}</span>;
  });
}

function ConfidenceBadge({ level, score }: { level: string; score: number }) {
  const colors: Record<string, string> = {
    high: "bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-400",
    medium: "bg-yellow-100 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-400",
    low: "bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-400"
  };
  const icons: Record<string, React.ReactNode> = {
    high: <CheckCircle2 className="w-3.5 h-3.5" />,
    medium: <AlertTriangle className="w-3.5 h-3.5" />,
    low: <XCircle className="w-3.5 h-3.5" />
  };

  return (
    <div className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium ${colors[level] || colors.low}`}>
      {icons[level] || icons.low}
      <span>{level.toUpperCase()}</span>
      <span className="opacity-70">({score.toFixed(0)}%)</span>
    </div>
  );
}

export default function PropertyOpinionV2Module() {
  const { loadedHistoryItem } = useCRM();

  const [processingStatus, setProcessingStatus] = useState<ProcessingStatus>("idle");
  const [statusMessage, setStatusMessage] = useState("");
  const [opinion, setOpinion] = useState<Opinion | null>(null);
  const [uploadedFiles, setUploadedFiles] = useState<UploadedFile[]>([]);
  const [opinionTitle, setOpinionTitle] = useState<string>("");
  const [isEditingTitle, setIsEditingTitle] = useState(false);
  const [titleEditValue, setTitleEditValue] = useState("");
  const [showAddFilesDialog, setShowAddFilesDialog] = useState(false);
  const [showRegenerateDialog, setShowRegenerateDialog] = useState(false);
  const [isRegenerating, setIsRegenerating] = useState(false);
  const [streamingText, setStreamingText] = useState("");
  const [isTyping, setIsTyping] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const addFilesInputRef = useRef<HTMLInputElement>(null);
  const typingIntervalRef = useRef<NodeJS.Timeout | null>(null);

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
    const chunkSize = 5;
    const speed = 10;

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

  // Restore from history
  useEffect(() => {
    if (!loadedHistoryItem) return;

    const toolType = loadedHistoryItem.tool || loadedHistoryItem.type || "";
    if (toolType !== "property_opinion_v2" && toolType !== "opinion_v2") return;

    const historyData = loadedHistoryItem.data || {};
    // Check multiple possible field names for content
    const opinionContent = historyData.full_content || historyData.answer || historyData.content || historyData.opinion || "";
    const filename = historyData.filename || loadedHistoryItem.title || "Property Opinion V2";

    if (opinionContent) {
      setOpinion({
        content: opinionContent,
        created_at: new Date(loadedHistoryItem.timestamp || Date.now()).toISOString(),
        title: filename.replace(/\.[^/.]+$/, ""),
        filename: filename,
        opinion_id: historyData.draft_id || loadedHistoryItem.id,
        file_ids: historyData.file_ids || [],
        v2_metadata: {
          completeness_score: historyData.completeness_score || 0,
          confidence_level: historyData.confidence_level || "low",
          documents_classified: [],
          missing_documents: [],
          legal_validity_score: 0
        }
      });
      setOpinionTitle(filename.replace(/\.[^/.]+$/, ""));
      setProcessingStatus("ready");

      if (historyData.file_ids) {
        setUploadedFiles(historyData.file_ids.map((id: string) => ({
          file_id: id,
          filename: filename,
          size: 0,
          status: "ready" as const
        })));
      }
    }
  }, [loadedHistoryItem]);

  // SAME AS PROPERTY IQ - Single file upload
  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const selectedFiles = e.target.files;
    if (!selectedFiles || selectedFiles.length === 0) return;

    const file = selectedFiles[0];
    if (file.size > 10 * 1024 * 1024) {
      alert("File exceeds 10MB limit");
      return;
    }

    setProcessingStatus("uploading");
    setStatusMessage("Uploading document...");
    setOpinion(null);

    const newFile: UploadedFile = {
      file_id: "",
      filename: file.name,
      size: file.size,
      status: "uploading"
    };
    setUploadedFiles([newFile]);
    setOpinionTitle(file.name.replace(/\.[^/.]+$/, ""));

    try {
      const formData = new FormData();
      formData.append("file", file);

      // SAME ENDPOINT AS PROPERTY IQ
      const uploadResponse = await fetch(`${apiBase}/api/storage/upload`, {
        method: "POST",
        headers: {
          Authorization: (await getAuthHeadersAsync()).Authorization,
        },
        body: formData,
      });

      if (!uploadResponse.ok) {
        throw new Error("Upload failed");
      }

      const uploadData = await uploadResponse.json();
      const fileId = uploadData.file_id;

      setUploadedFiles([{
        file_id: fileId,
        filename: uploadData.filename || file.name,
        size: file.size,
        status: "processing"
      }]);

      setProcessingStatus("processing");
      setStatusMessage("Analyzing document with OCR...");

      // Poll for completion - SAME AS PROPERTY IQ
      pollProcessing(fileId);

    } catch (error: any) {
      console.error("Upload error:", error);
      setProcessingStatus("failed");
      setStatusMessage("Upload failed. Please try again.");
    }
  }

  // SAME POLLING AS PROPERTY IQ
  async function pollProcessing(fileId: string, retries = 60) {
    try {
      const response = await fetch(
        `${apiBase}/api/ocr/status/${fileId}`,
        { headers: await getAuthHeadersAsync() }
      );

      if (response.ok) {
        const data = await response.json();
        const ocrStatus = data.ocr_status || data.status || "pending";
        const isCompleted = ocrStatus === "completed" || ocrStatus === "processed" || data.status === "processed";
        const isFailed = ocrStatus === "failed" || data.status === "failed";

        if (isCompleted) {
          setUploadedFiles(prev => prev.map(f =>
            f.file_id === fileId ? { ...f, status: "ready" as const } : f
          ));
          generateOpinionV2(fileId);
        } else if (isFailed) {
          setProcessingStatus("failed");
          setStatusMessage("Document processing failed.");
        } else if (retries > 0) {
          setTimeout(() => pollProcessing(fileId, retries - 1), 3000);
        } else {
          setProcessingStatus("failed");
          setStatusMessage("Processing timeout. Please try again.");
        }
      } else if (retries > 0) {
        setTimeout(() => pollProcessing(fileId, retries - 1), 3000);
      } else {
        setProcessingStatus("failed");
        setStatusMessage("Processing failed. Please try again.");
      }
    } catch (e) {
      if (retries > 0) {
        setTimeout(() => pollProcessing(fileId, retries - 1), 3000);
      } else {
        setProcessingStatus("failed");
        setStatusMessage("Connection error. Please try again.");
      }
    }
  }

  // V2 ENHANCED GENERATION - Different endpoint
  async function generateOpinionV2(fileId: string) {
    setProcessingStatus("generating");
    setStatusMessage("Generating enhanced legal opinion...");

    try {
      // V2 ENHANCED ENDPOINT
      const response = await fetch(`${apiBase}/api/v2/property-opinion-enhanced/generate`, {
        method: "POST",
        headers: await getAuthHeadersAsync(),
        body: JSON.stringify({
          files: [fileId],
          enable_preprocessing: true,
          enable_table_extraction: true,
          enable_entity_anchors: true,
          enable_completeness_scoring: true
        }),
      });

      if (response.ok) {
        const data = await response.json();
        const opinionContent = data.content || "Opinion generated";
        const filename = uploadedFiles[0]?.filename || "Property Opinion V2";

        const v2Metadata: V2Metadata = {
          completeness_score: data.completeness_score || 0,
          confidence_level: data.confidence_level || "low",
          documents_classified: data.documents_classified || [],
          missing_documents: data.missing_documents || [],
          legal_validity_score: data.legal_validity_score || 0
        };

        const generatedOpinion: Opinion = {
          content: opinionContent,
          created_at: new Date().toISOString(),
          title: opinionTitle || filename.replace(/\.[^/.]+$/, ""),
          filename: filename,
          opinion_id: data.draft_id || `opinion_v2_${Date.now()}`,
          file_ids: [fileId],
          v2_metadata: v2Metadata
        };

        // Save to history
        saveHistoryItem({
          id: generatedOpinion.opinion_id!,
          title: `${filename} (${v2Metadata.confidence_level})`,
          tool: "property_opinion_v2",
          type: "property_opinion_v2",
          scope: "general",
          timestamp: Date.now(),
          preview: opinionContent.substring(0, 200),
          data: {
            draft_id: generatedOpinion.opinion_id,
            content: opinionContent,
            filename: filename,
            file_ids: [fileId],
            completeness_score: v2Metadata.completeness_score,
            confidence_level: v2Metadata.confidence_level
          }
        });

        if (typeof window !== "undefined") {
          window.dispatchEvent(new Event("historyRefresh"));
        }

        typeText(opinionContent, () => {
          setOpinion(generatedOpinion);
          setProcessingStatus("ready");
        });

      } else {
        const errorData = await response.json().catch(() => ({}));
        console.error("Generation failed:", response.status, errorData);
        setProcessingStatus("failed");
        setStatusMessage(errorData.detail || "Opinion generation failed.");
      }
    } catch (error) {
      console.error("Generation error:", error);
      setProcessingStatus("failed");
      setStatusMessage("Connection error during generation.");
    }
  }

  function handleStartNew() {
    if (typingIntervalRef.current) {
      clearInterval(typingIntervalRef.current);
    }
    setProcessingStatus("idle");
    setOpinion(null);
    setUploadedFiles([]);
    setOpinionTitle("");
    setIsEditingTitle(false);
    setStreamingText("");
    setIsTyping(false);
    setStatusMessage("");
  }

  async function handleRenameTitle() {
    if (!opinion || !titleEditValue.trim()) return;
    const newTitle = titleEditValue.trim();
    setOpinion({ ...opinion, title: newTitle });
    setOpinionTitle(newTitle);
    setIsEditingTitle(false);
  }

  async function handleRegenerate() {
    if (!opinion?.file_ids?.length) return;

    setShowRegenerateDialog(false);
    setIsRegenerating(true);
    setProcessingStatus("generating");
    setStatusMessage("Regenerating opinion...");

    try {
      const response = await fetch(`${apiBase}/api/v2/property-opinion-enhanced/generate`, {
        method: "POST",
        headers: await getAuthHeadersAsync(),
        body: JSON.stringify({
          files: opinion.file_ids
        }),
      });

      if (response.ok) {
        const data = await response.json();
        const opinionContent = data.content || "Opinion regenerated";

        const v2Metadata: V2Metadata = {
          completeness_score: data.completeness_score || 0,
          confidence_level: data.confidence_level || "low",
          documents_classified: data.documents_classified || [],
          missing_documents: data.missing_documents || [],
          legal_validity_score: data.legal_validity_score || 0
        };

        typeText(opinionContent, () => {
          setOpinion({
            ...opinion,
            content: opinionContent,
            created_at: new Date().toISOString(),
            v2_metadata: v2Metadata
          });
          setProcessingStatus("ready");
        });
      } else {
        setProcessingStatus("failed");
        setStatusMessage("Regeneration failed.");
      }
    } catch (error) {
      setProcessingStatus("failed");
      setStatusMessage("Connection error.");
    } finally {
      setIsRegenerating(false);
    }
  }

  async function handleAddFiles(e: React.ChangeEvent<HTMLInputElement>) {
    const selectedFiles = e.target.files;
    if (!selectedFiles || !opinion) return;

    const files = Array.from(selectedFiles);
    const newFileIds: string[] = [];

    for (const file of files) {
      if (file.size > 10 * 1024 * 1024) {
        alert(`File ${file.name} exceeds 10MB limit`);
        continue;
      }

      try {
        const formData = new FormData();
        formData.append("file", file);

        const uploadResponse = await fetch(`${apiBase}/api/storage/upload`, {
          method: "POST",
          headers: { Authorization: (await getAuthHeadersAsync()).Authorization },
          body: formData,
        });

        if (uploadResponse.ok) {
          const uploadData = await uploadResponse.json();
          newFileIds.push(uploadData.file_id);
          setUploadedFiles(prev => [...prev, {
            file_id: uploadData.file_id,
            filename: file.name,
            size: file.size,
            status: "ready"
          }]);
        }
      } catch (error) {
        console.error(`Error uploading ${file.name}:`, error);
      }
    }

    if (newFileIds.length > 0) {
      setOpinion({
        ...opinion,
        file_ids: [...(opinion.file_ids || []), ...newFileIds]
      });
      setShowAddFilesDialog(false);
    }
  }

  const v2Meta = opinion?.v2_metadata;

  return (
    <div className="flex flex-col h-full bg-neutral-50 dark:bg-neutral-900">
      {/* Header - shown when ready */}
      {(processingStatus === "ready" || isTyping) && (
        <div className="flex items-center justify-between px-4 py-3 border-b border-neutral-200 dark:border-neutral-800">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-full bg-gradient-to-br from-blue-500 to-purple-600 flex items-center justify-center">
              <FileText className="w-4 h-4 text-white" />
            </div>
            {isEditingTitle ? (
              <div className="flex items-center gap-2">
                <Input
                  value={titleEditValue}
                  onChange={(e) => setTitleEditValue(e.target.value)}
                  className="h-8 w-64"
                  autoFocus
                  onKeyDown={(e) => {
                    if (e.key === "Enter") handleRenameTitle();
                    if (e.key === "Escape") setIsEditingTitle(false);
                  }}
                />
                <Button size="sm" variant="ghost" onClick={handleRenameTitle} className="h-8 w-8 p-0">
                  <Save className="w-4 h-4" />
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setIsEditingTitle(false)} className="h-8 w-8 p-0">
                  <X className="w-4 h-4" />
                </Button>
              </div>
            ) : (
              <div className="flex items-center gap-3 group">
                <h2 className="font-medium text-neutral-800 dark:text-neutral-200">
                  {opinion?.title || opinionTitle || "Property Opinion V2"}
                </h2>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => {
                    setTitleEditValue(opinion?.title || opinionTitle);
                    setIsEditingTitle(true);
                  }}
                  className="h-6 w-6 p-0 opacity-0 group-hover:opacity-100"
                >
                  <Edit2 className="w-3 h-3" />
                </Button>
                {v2Meta && (
                  <ConfidenceBadge level={v2Meta.confidence_level} score={v2Meta.completeness_score} />
                )}
              </div>
            )}
          </div>
          <div className="flex items-center gap-2">
            <Button variant="ghost" size="sm" onClick={() => setShowAddFilesDialog(true)}>
              <Plus className="w-4 h-4 mr-1" /> Add Docs
            </Button>
            <Button variant="ghost" size="sm" onClick={() => setShowRegenerateDialog(true)} disabled={isRegenerating}>
              <RefreshCw className={`w-4 h-4 mr-1 ${isRegenerating ? 'animate-spin' : ''}`} /> Regenerate
            </Button>
            <Button variant="ghost" size="sm" onClick={handleStartNew}>
              <RotateCcw className="w-4 h-4 mr-1" /> New
            </Button>
          </div>
        </div>
      )}

      {/* Content Area */}
      <div className="flex-1 overflow-y-auto px-6 py-6">
        {/* Idle State */}
        {processingStatus === "idle" && (
          <div className="max-w-2xl mx-auto">
            <div className="text-center mb-8">
              <div className="inline-flex items-center gap-2 px-3 py-1 bg-gradient-to-r from-blue-500/10 to-purple-500/10 rounded-full mb-4">
                <span className="text-xs font-medium text-blue-600 dark:text-blue-400">V2 ENHANCED</span>
              </div>
              <h2 className="text-xl font-semibold text-neutral-800 dark:text-neutral-200 mb-2">
                Property Opinion V2
              </h2>
              <p className="text-neutral-500 dark:text-neutral-400">
                Upload property documents for enhanced analysis with document classification and completeness scoring
              </p>
            </div>
            <div
              onClick={() => fileInputRef.current?.click()}
              className="border-2 border-dashed border-neutral-300 dark:border-neutral-700 bg-white dark:bg-neutral-800 rounded-xl p-16 text-center hover:border-blue-400 dark:hover:border-blue-500 transition-all cursor-pointer"
            >
              <Upload className="w-12 h-12 mx-auto mb-4 text-neutral-400" />
              <p className="font-medium text-neutral-700 dark:text-neutral-300 mb-2">
                Click to upload document
              </p>
              <p className="text-sm text-neutral-500 dark:text-neutral-400">
                PDF, Images, or Scanned Documents (Max 10MB)
              </p>
            </div>
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.doc,.docx,.jpg,.jpeg,.png"
              onChange={handleFileUpload}
              className="hidden"
            />
          </div>
        )}

        {/* Processing States */}
        {(processingStatus === "uploading" || processingStatus === "processing" || processingStatus === "generating") && !isTyping && (
          <div className="max-w-2xl mx-auto">
            <div className="bg-white dark:bg-neutral-800 rounded-xl p-12 text-center border border-neutral-200 dark:border-neutral-700">
              <div className="flex items-center justify-center gap-3 mb-6">
                <div className="flex gap-1">
                  <div className="w-2.5 h-2.5 rounded-full bg-blue-500 animate-pulse" style={{ animationDelay: '0ms' }}></div>
                  <div className="w-2.5 h-2.5 rounded-full bg-purple-500 animate-pulse" style={{ animationDelay: '150ms' }}></div>
                  <div className="w-2.5 h-2.5 rounded-full bg-blue-500 animate-pulse" style={{ animationDelay: '300ms' }}></div>
                </div>
                <div className="flex items-center gap-1 px-2 py-0.5 bg-gradient-to-r from-blue-500/10 to-purple-500/10 rounded-full">
                  <span className="text-[10px] font-medium text-blue-600">V2</span>
                </div>
              </div>
              <h3 className="text-lg font-medium text-neutral-800 dark:text-neutral-200 mb-2">
                {statusMessage}
              </h3>
              {uploadedFiles.length > 0 && (
                <div className="mt-4 p-3 bg-neutral-50 dark:bg-neutral-900 rounded-lg">
                  <div className="flex items-center gap-2 text-sm text-neutral-600 dark:text-neutral-400">
                    <FileText className="w-4 h-4" />
                    <span>{uploadedFiles[0].filename}</span>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {/* Typing */}
        {isTyping && streamingText && (
          <div className="max-w-3xl mx-auto">
            <div className="bg-white dark:bg-neutral-800 rounded-xl p-6 border border-neutral-200 dark:border-neutral-700">
              <div className="prose prose-sm max-w-none dark:prose-invert">
                <div className="text-sm leading-relaxed whitespace-pre-wrap text-neutral-700 dark:text-neutral-300">
                  {formatContent(streamingText)}
                  <span className="inline-block w-1.5 h-4 bg-blue-500 ml-0.5 animate-pulse" />
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Ready State */}
        {processingStatus === "ready" && opinion && !isTyping && (
          <div className="max-w-3xl mx-auto space-y-4">
            {/* Files */}
            {uploadedFiles.length > 0 && (
              <div className="bg-neutral-100 dark:bg-neutral-800 rounded-lg p-3">
                <div className="flex items-center gap-2 text-sm text-neutral-600 dark:text-neutral-400">
                  <FileText className="w-4 h-4" />
                  <span>{uploadedFiles.length} document{uploadedFiles.length !== 1 ? 's' : ''}</span>
                  <span className="text-neutral-400">•</span>
                  <span>{uploadedFiles.map(f => f.filename).join(', ')}</span>
                </div>
              </div>
            )}

            {/* Missing Documents Alert */}
            {v2Meta?.missing_documents && v2Meta.missing_documents.length > 0 && (
              <div className="bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800 rounded-lg p-4">
                <div className="flex items-start gap-3">
                  <AlertTriangle className="w-5 h-5 text-yellow-600 dark:text-yellow-500 flex-shrink-0 mt-0.5" />
                  <div>
                    <h4 className="text-sm font-medium text-yellow-800 dark:text-yellow-200">Missing Documents</h4>
                    <p className="text-sm text-yellow-700 dark:text-yellow-300 mt-1">
                      {v2Meta.missing_documents.join(', ')}
                    </p>
                  </div>
                </div>
              </div>
            )}

            {/* Opinion Content */}
            <div className="bg-white dark:bg-neutral-800 rounded-xl p-6 border border-neutral-200 dark:border-neutral-700">
              <div className="prose prose-sm max-w-none dark:prose-invert">
                <div className="text-sm leading-relaxed whitespace-pre-wrap text-neutral-700 dark:text-neutral-300">
                  {formatContent(opinion.content)}
                </div>
              </div>
            </div>

            {/* Stats */}
            <div className="flex items-center justify-center gap-6 py-4 text-sm text-neutral-500 dark:text-neutral-400">
              <div className="flex items-center gap-1">
                <span className="font-medium">{opinion.content.length.toLocaleString()}</span>
                <span>characters</span>
              </div>
              <span>•</span>
              <div className="flex items-center gap-1">
                <span className="font-medium">{Math.ceil(opinion.content.split(/\s+/).length).toLocaleString()}</span>
                <span>words</span>
              </div>
              <span>•</span>
              <div className="flex items-center gap-1">
                <span>Generated</span>
                <span className="font-medium">{new Date(opinion.created_at).toLocaleTimeString()}</span>
              </div>
            </div>
          </div>
        )}

        {/* Error */}
        {processingStatus === "failed" && (
          <div className="max-w-2xl mx-auto">
            <div className="bg-neutral-100 dark:bg-neutral-800 border border-neutral-300 dark:border-neutral-600 rounded-xl p-12 text-center">
              <AlertCircle className="w-12 h-12 mx-auto mb-4 text-neutral-500" />
              <h3 className="text-lg font-medium text-neutral-800 dark:text-neutral-300 mb-2">
                {statusMessage || "Something went wrong"}
              </h3>
              <Button onClick={handleStartNew} variant="outline" className="mt-4">
                Try Again
              </Button>
            </div>
          </div>
        )}
      </div>

      {/* Dialogs */}
      <Dialog open={showAddFilesDialog} onOpenChange={setShowAddFilesDialog}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Add Documents</DialogTitle>
            <DialogDescription>Upload additional documents</DialogDescription>
          </DialogHeader>
          <div
            onClick={() => addFilesInputRef.current?.click()}
            className="border-2 border-dashed border-neutral-300 dark:border-neutral-700 rounded-lg p-8 text-center hover:border-blue-400 cursor-pointer"
          >
            <Upload className="w-10 h-10 mx-auto mb-3 text-neutral-400" />
            <p className="text-sm text-neutral-600 dark:text-neutral-400">Click to upload</p>
          </div>
          <input ref={addFilesInputRef} type="file" accept=".pdf,.doc,.docx,.jpg,.jpeg,.png" onChange={handleAddFiles} multiple className="hidden" />
          <DialogFooter>
            <Button variant="outline" onClick={() => setShowAddFilesDialog(false)}>Cancel</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={showRegenerateDialog} onOpenChange={setShowRegenerateDialog}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Regenerate Opinion</DialogTitle>
            <DialogDescription>Regenerate using {opinion?.file_ids?.length || 0} document(s).</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setShowRegenerateDialog(false)}>Cancel</Button>
            <Button onClick={handleRegenerate}>
              <RefreshCw className="w-4 h-4 mr-2" /> Regenerate
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
