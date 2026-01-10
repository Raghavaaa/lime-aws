"use client";

import React, { useEffect, useState } from "react";
import { Highlighter } from "lucide-react";
import { useMarker } from "@/hooks/useMarker";

interface MarkerTextProps {
  text: string;
  documentId: string;
  documentType: "judgment" | "research" | "document" | "consultation" | "property";
  className?: string;
  showHint?: boolean;
  onMarkerChange?: (count: number) => void;
}

/**
 * Universal MarkerText component for highlighting text.
 *
 * Features:
 * - Select text and press 'M' to mark/unmark
 * - Yellow highlight by default
 * - Persists to database forever
 * - Works across all modules
 *
 * Usage:
 * ```tsx
 * <MarkerText
 *   text={fullJudgmentText}
 *   documentId="doc123"
 *   documentType="judgment"
 * />
 * ```
 */
export function MarkerText({
  text,
  documentId,
  documentType,
  className = "",
  showHint = true,
  onMarkerChange,
}: MarkerTextProps) {
  const [showToast, setShowToast] = useState<string | null>(null);

  const {
    containerRef,
    toggleMarkerFromSelection,
    renderHighlightedText,
    markerCount,
  } = useMarker({
    documentId,
    documentType,
    onMarkerToggle: (action) => {
      setShowToast(action === "added" ? "Marked!" : "Unmarked!");
      setTimeout(() => setShowToast(null), 1500);
    },
  });

  // Notify parent of marker count changes
  useEffect(() => {
    onMarkerChange?.(markerCount);
  }, [markerCount, onMarkerChange]);

  // Keyboard listener for 'm' key
  useEffect(() => {
    const handleKeyDown = async (e: KeyboardEvent) => {
      if ((e.key === "m" || e.key === "M") && !e.ctrlKey && !e.metaKey) {
        const selection = window.getSelection();
        if (selection && selection.toString().trim()) {
          e.preventDefault();
          await toggleMarkerFromSelection();
        }
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [toggleMarkerFromSelection]);

  return (
    <div className="relative">
      {/* Hint bar */}
      {showHint && (
        <div className="flex items-center justify-between mb-2">
          <div className="flex items-center gap-2 px-2 py-1 bg-yellow-100 dark:bg-yellow-900/30 rounded text-xs">
            <Highlighter className="w-3 h-3 text-yellow-600 dark:text-yellow-400" />
            <span className="text-yellow-700 dark:text-yellow-400">
              Select + press{" "}
              <kbd className="px-1 py-0.5 bg-yellow-200 dark:bg-yellow-800 rounded font-mono">
                M
              </kbd>{" "}
              to mark
            </span>
          </div>
          {markerCount > 0 && (
            <div className="flex items-center gap-1 px-2 py-1 bg-yellow-100 dark:bg-yellow-900/30 rounded text-xs">
              <span className="text-yellow-700 dark:text-yellow-400">
                {markerCount} mark{markerCount !== 1 ? "s" : ""}
              </span>
            </div>
          )}
        </div>
      )}

      {/* Toast notification */}
      {showToast && (
        <div className="absolute top-0 left-1/2 -translate-x-1/2 -translate-y-full px-3 py-1.5 bg-yellow-400 text-yellow-900 text-sm font-medium rounded-lg shadow-lg animate-pulse z-50">
          {showToast}
        </div>
      )}

      {/* Text content with markers */}
      <div
        ref={containerRef}
        className={`whitespace-pre-wrap selection:bg-yellow-200 dark:selection:bg-yellow-500/50 ${className}`}
      >
        {renderHighlightedText(text)}
      </div>
    </div>
  );
}

export default MarkerText;
