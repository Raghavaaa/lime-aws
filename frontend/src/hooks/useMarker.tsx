"use client";

import React, { useState, useCallback, useRef, useEffect } from "react";

interface MarkerRange {
  start: number;
  end: number;
  id: string;
}

interface UseMarkerOptions {
  documentId: string;
  documentType: "judgment" | "research" | "document" | "consultation" | "property";
  onMarkerToggle?: (action: "added" | "removed") => void;
}

export function useMarker({ documentId, documentType, onMarkerToggle }: UseMarkerOptions) {
  const [markers, setMarkers] = useState<MarkerRange[]>([]);
  const containerRef = useRef<HTMLDivElement>(null);

  // Load markers from localStorage on mount
  useEffect(() => {
    const storageKey = `markers_${documentType}_${documentId}`;
    const saved = localStorage.getItem(storageKey);
    if (saved) {
      try {
        setMarkers(JSON.parse(saved));
      } catch (e) {
        console.error("Failed to parse markers:", e);
      }
    }
  }, [documentId, documentType]);

  // Save markers to localStorage
  const saveMarkers = useCallback((newMarkers: MarkerRange[]) => {
    const storageKey = `markers_${documentType}_${documentId}`;
    localStorage.setItem(storageKey, JSON.stringify(newMarkers));
    setMarkers(newMarkers);
  }, [documentId, documentType]);

  const toggleMarkerFromSelection = useCallback(async () => {
    const selection = window.getSelection();
    if (!selection || !selection.toString().trim() || !containerRef.current) return;

    const range = selection.getRangeAt(0);
    const container = containerRef.current;

    // Get text content and find selection position
    const textContent = container.textContent || "";
    const selectedText = selection.toString();

    // Find the position of selected text
    const preSelectionRange = document.createRange();
    preSelectionRange.selectNodeContents(container);
    preSelectionRange.setEnd(range.startContainer, range.startOffset);
    const start = preSelectionRange.toString().length;
    const end = start + selectedText.length;

    // Check if this range overlaps with existing marker
    const existingIndex = markers.findIndex(
      (m) => !(end <= m.start || start >= m.end)
    );

    if (existingIndex >= 0) {
      // Remove existing marker
      const newMarkers = markers.filter((_, i) => i !== existingIndex);
      saveMarkers(newMarkers);
      onMarkerToggle?.("removed");
    } else {
      // Add new marker
      const newMarker: MarkerRange = {
        start,
        end,
        id: `marker_${Date.now()}`,
      };
      saveMarkers([...markers, newMarker]);
      onMarkerToggle?.("added");
    }

    selection.removeAllRanges();
  }, [markers, saveMarkers, onMarkerToggle]);

  const renderHighlightedText = useCallback((text: string): React.ReactNode => {
    if (markers.length === 0) {
      return text;
    }

    // Sort markers by start position
    const sortedMarkers = [...markers].sort((a, b) => a.start - b.start);
    const result: React.ReactNode[] = [];
    let lastEnd = 0;

    sortedMarkers.forEach((marker, idx) => {
      // Add text before marker
      if (marker.start > lastEnd) {
        result.push(
          <span key={`text-${idx}`}>{text.slice(lastEnd, marker.start)}</span>
        );
      }
      // Add marked text
      result.push(
        <mark
          key={marker.id}
          className="bg-yellow-300 dark:bg-yellow-500/60 px-0.5 rounded"
        >
          {text.slice(marker.start, marker.end)}
        </mark>
      );
      lastEnd = marker.end;
    });

    // Add remaining text
    if (lastEnd < text.length) {
      result.push(<span key="text-end">{text.slice(lastEnd)}</span>);
    }

    return result;
  }, [markers]);

  return {
    containerRef,
    toggleMarkerFromSelection,
    renderHighlightedText,
    markerCount: markers.length,
    markers,
  };
}

export default useMarker;
