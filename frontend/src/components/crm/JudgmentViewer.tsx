"use client";

import React, { useState } from "react";
import { X, ExternalLink, FileText, Scale, Calendar, BookOpen, Highlighter } from "lucide-react";
import { Button } from "@/components/ui/button";
import { MarkerText } from "@/components/ui/MarkerText";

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
  type?: string;
  principle?: string;
}

interface JudgmentViewerProps {
  judgments: Judgment[];
  isOpen: boolean;
  onClose: () => void;
  stage: number;
}

export default function JudgmentViewer({ judgments, isOpen, onClose, stage }: JudgmentViewerProps) {
  const [selectedJudgment, setSelectedJudgment] = useState<Judgment | null>(null);
  const [markerCount, setMarkerCount] = useState(0);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
      <div className="bg-white dark:bg-neutral-900 rounded-xl shadow-2xl w-[90vw] max-w-5xl h-[85vh] flex flex-col overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-neutral-200 dark:border-neutral-800">
          <div className="flex items-center gap-3">
            <Scale className="w-5 h-5 text-neutral-600 dark:text-neutral-400" />
            <div>
              <h2 className="text-lg font-semibold text-neutral-800 dark:text-neutral-100">
                Relevant Judgments
              </h2>
              <p className="text-xs text-neutral-500 dark:text-neutral-400">
                Retrieved after Stage {stage} • {judgments.length} judgment{judgments.length !== 1 ? "s" : ""} found
              </p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            {/* Marker hint */}
            <div className="flex items-center gap-2 px-3 py-1.5 bg-yellow-100 dark:bg-yellow-900/30 rounded-full">
              <Highlighter className="w-3.5 h-3.5 text-yellow-600 dark:text-yellow-400" />
              <span className="text-xs text-yellow-700 dark:text-yellow-400">
                Select text + press <kbd className="px-1.5 py-0.5 bg-yellow-200 dark:bg-yellow-800 rounded font-mono text-xs">M</kbd> to mark
              </span>
            </div>
            <Button
              variant="ghost"
              size="sm"
              onClick={onClose}
              className="h-8 w-8 p-0 rounded-full hover:bg-neutral-100 dark:hover:bg-neutral-800"
            >
              <X className="w-4 h-4" />
            </Button>
          </div>
        </div>


        {/* Content */}
        <div className="flex flex-1 overflow-hidden">
          {/* Judgment List */}
          <div className="w-80 border-r border-neutral-200 dark:border-neutral-800 overflow-y-auto">
            {judgments.map((judgment, idx) => (
              <button
                key={judgment.doc_id || idx}
                onClick={() => setSelectedJudgment(judgment)}
                className={`w-full text-left p-4 border-b border-neutral-100 dark:border-neutral-800 transition-colors ${
                  selectedJudgment?.doc_id === judgment.doc_id
                    ? "bg-neutral-100 dark:bg-neutral-800"
                    : "hover:bg-neutral-50 dark:hover:bg-neutral-800/50"
                }`}
              >
                <div className="flex items-start gap-2">
                  <div className={`w-6 h-6 rounded flex items-center justify-center flex-shrink-0 mt-0.5 ${
                    judgment.type === "landmark"
                      ? "bg-yellow-200 dark:bg-yellow-700"
                      : "bg-neutral-200 dark:bg-neutral-700"
                  }`}>
                    <span className={`text-xs font-medium ${
                      judgment.type === "landmark"
                        ? "text-yellow-700 dark:text-yellow-200"
                        : "text-neutral-600 dark:text-neutral-300"
                    }`}>
                      {judgment.type === "landmark" ? "★" : idx + 1}
                    </span>
                  </div>
                  <div className="flex-1 min-w-0">
                    <h3 className="text-sm font-medium text-neutral-800 dark:text-neutral-200 line-clamp-2">
                      {judgment.title || "Untitled Judgment"}
                    </h3>
                    {judgment.type === "landmark" && (
                      <span className="inline-block mt-1 px-1.5 py-0.5 text-xs bg-yellow-100 dark:bg-yellow-900/50 text-yellow-700 dark:text-yellow-300 rounded">
                        Landmark
                      </span>
                    )}
                    <div className="flex items-center gap-2 mt-1.5">
                      <span className="text-xs text-neutral-500 dark:text-neutral-400 truncate">
                        {judgment.court || "Unknown Court"}
                      </span>
                      {judgment.date && (
                        <>
                          <span className="text-neutral-300 dark:text-neutral-600">•</span>
                          <span className="text-xs text-neutral-500 dark:text-neutral-400">
                            {judgment.date}
                          </span>
                        </>
                      )}
                    </div>
                    {judgment.citation && (
                      <p className="text-xs text-neutral-400 dark:text-neutral-500 mt-1 truncate">
                        {judgment.citation}
                      </p>
                    )}
                  </div>
                </div>
              </button>
            ))}
          </div>

          {/* Judgment Detail */}
          <div className="flex-1 overflow-y-auto">
            {selectedJudgment ? (
              <div className="p-6">
                {/* Judgment Header */}
                <div className="mb-6">
                  <div className="flex items-start gap-2">
                    {selectedJudgment.type === "landmark" && (
                      <span className="px-2 py-1 text-xs bg-yellow-100 dark:bg-yellow-900/50 text-yellow-700 dark:text-yellow-300 rounded font-medium">
                        Landmark Judgment
                      </span>
                    )}
                  </div>
                  <h2 className="text-xl font-semibold text-neutral-800 dark:text-neutral-100 mb-3 mt-2">
                    {selectedJudgment.title}
                  </h2>
                  <div className="flex flex-wrap items-center gap-3 text-sm">
                    <div className="flex items-center gap-1.5 px-2.5 py-1 bg-neutral-100 dark:bg-neutral-800 rounded-full">
                      <Scale className="w-3.5 h-3.5 text-neutral-500" />
                      <span className="text-neutral-600 dark:text-neutral-400">
                        {selectedJudgment.court}
                      </span>
                    </div>
                    {selectedJudgment.date && (
                      <div className="flex items-center gap-1.5 px-2.5 py-1 bg-neutral-100 dark:bg-neutral-800 rounded-full">
                        <Calendar className="w-3.5 h-3.5 text-neutral-500" />
                        <span className="text-neutral-600 dark:text-neutral-400">
                          {selectedJudgment.date}
                        </span>
                      </div>
                    )}
                    {selectedJudgment.word_count && (
                      <div className="flex items-center gap-1.5 px-2.5 py-1 bg-neutral-100 dark:bg-neutral-800 rounded-full">
                        <FileText className="w-3.5 h-3.5 text-neutral-500" />
                        <span className="text-neutral-600 dark:text-neutral-400">
                          {selectedJudgment.word_count.toLocaleString()} words
                        </span>
                      </div>
                    )}
                    {markerCount > 0 && (
                      <div className="flex items-center gap-1.5 px-2.5 py-1 bg-yellow-100 dark:bg-yellow-900/30 rounded-full">
                        <Highlighter className="w-3.5 h-3.5 text-yellow-600" />
                        <span className="text-yellow-700 dark:text-yellow-400">
                          {markerCount} mark{markerCount !== 1 ? "s" : ""}
                        </span>
                      </div>
                    )}
                  </div>
                  {selectedJudgment.citation && (
                    <p className="text-sm text-neutral-500 dark:text-neutral-400 mt-3">
                      <span className="font-medium">Citation:</span> {selectedJudgment.citation}
                    </p>
                  )}
                </div>

                {/* Key Principle (for landmark judgments) */}
                {selectedJudgment.principle && (
                  <div className="mb-6 p-4 bg-yellow-50 dark:bg-yellow-900/20 rounded-lg border border-yellow-200 dark:border-yellow-800">
                    <h4 className="text-xs font-medium text-yellow-700 dark:text-yellow-400 uppercase tracking-wider mb-2">
                      Key Principle
                    </h4>
                    <p className="text-sm text-yellow-900 dark:text-yellow-100 font-medium">
                      {selectedJudgment.principle}
                    </p>
                  </div>
                )}

                {/* Headline/Summary */}
                {selectedJudgment.headline && (
                  <div className="mb-6 p-4 bg-neutral-50 dark:bg-neutral-800/50 rounded-lg border border-neutral-200 dark:border-neutral-700">
                    <h4 className="text-xs font-medium text-neutral-500 dark:text-neutral-400 uppercase tracking-wider mb-2">
                      Headline
                    </h4>
                    <p className="text-sm text-neutral-700 dark:text-neutral-300">
                      {selectedJudgment.headline}
                    </p>
                  </div>
                )}

                {/* Snippet */}
                {selectedJudgment.snippet && !selectedJudgment.full_text && (
                  <div className="mb-6">
                    <h4 className="text-xs font-medium text-neutral-500 dark:text-neutral-400 uppercase tracking-wider mb-2">
                      Relevant Excerpt
                    </h4>
                    <p className="text-sm text-neutral-700 dark:text-neutral-300 leading-relaxed">
                      {selectedJudgment.snippet}
                    </p>
                  </div>
                )}

                {/* Full Text with Markers */}
                {selectedJudgment.full_text && (
                  <div className="mb-6">
                    <h4 className="text-xs font-medium text-neutral-500 dark:text-neutral-400 uppercase tracking-wider mb-2">
                      Full Judgment
                    </h4>
                    <div className="max-h-[40vh] overflow-y-auto p-4 bg-neutral-50 dark:bg-neutral-800/30 rounded-lg border border-neutral-200 dark:border-neutral-700">
                      <MarkerText
                        text={selectedJudgment.full_text}
                        documentId={selectedJudgment.doc_id}
                        documentType="judgment"
                        className="text-sm text-neutral-700 dark:text-neutral-300 leading-relaxed"
                        showHint={false}
                        onMarkerChange={setMarkerCount}
                      />
                    </div>
                  </div>
                )}

                {/* External Link */}
                {selectedJudgment.indiakanoon_url && (
                  <a
                    href={selectedJudgment.indiakanoon_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-2 px-4 py-2 bg-neutral-800 dark:bg-neutral-700 text-white text-sm font-medium rounded-lg hover:bg-neutral-700 dark:hover:bg-neutral-600 transition-colors"
                  >
                    <BookOpen className="w-4 h-4" />
                    View on IndiaKanoon
                    <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                )}
              </div>
            ) : (
              <div className="flex items-center justify-center h-full text-neutral-500 dark:text-neutral-400">
                <div className="text-center">
                  <Scale className="w-12 h-12 mx-auto mb-3 opacity-20" />
                  <p className="text-sm">Select a judgment to view details</p>
                  <p className="text-xs mt-2 text-neutral-400">
                    Select text and press <kbd className="px-1.5 py-0.5 bg-neutral-200 dark:bg-neutral-700 rounded">M</kbd> to highlight
                  </p>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
