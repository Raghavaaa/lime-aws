/**
 * History Pane - Shows all history items
 * Clean design with name and time format
 */

"use client";

import { useState, useEffect } from "react";
import { useCRM } from "@/contexts/CRMContext";
import { Input } from "@/components/ui/input";
import { loadHistoryItems, mergeHistoryFromAPI } from "@/lib/historyStorage";
import { useApi } from "@/hooks/useApi";

interface HistoryItem {
  id: string;
  title: string;
  tool?: string;
  type?: string;
  mode?: string;
  timestamp: number;
  preview?: string;
  data?: any;
}

export default function HistoryPane() {
  const { loadHistoryItem, setActiveTool } = useCRM();
  const { get, isSignedIn } = useApi();
  const [items, setItems] = useState<HistoryItem[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedItemId, setSelectedItemId] = useState<string | null>(null);

  useEffect(() => {
    loadHistory();
  }, [isSignedIn]);

  useEffect(() => {
    const handleRefresh = () => loadHistory();
    if (typeof window !== "undefined") {
      window.addEventListener("researchHistoryRefresh", handleRefresh);
      window.addEventListener("historyRefresh", handleRefresh);
      return () => {
        window.removeEventListener("researchHistoryRefresh", handleRefresh);
        window.removeEventListener("historyRefresh", handleRefresh);
      };
    }
  }, []);

  async function loadHistory() {
    // First load from localStorage
    let localItems = loadHistoryItems();

    // Then fetch from backend API if signed in
    if (isSignedIn) {
      try {
        const response = await get("/api/v1/history?page_size=100");
        if (response.success && response.data?.items) {
          // Convert API items to local format and merge
          const apiItems = response.data.items.map((item: any) => ({
            id: item.id,
            title: item.title || item.data?.query?.substring(0, 60) || "Untitled",
            tool: item.type,
            type: item.type,
            scope: item.scope || "general",
            timestamp: new Date(item.timestamp).getTime(),
            preview: item.preview || item.data?.answer?.substring(0, 100),
            data: item.data || { query: item.title, answer: item.preview },
          }));
          // Merge with localStorage
          mergeHistoryFromAPI(apiItems);
          // Reload from localStorage after merge
          localItems = loadHistoryItems();
        }
      } catch (err) {
        console.error("Failed to load history from API:", err);
      }
    }

    // Process items to extract thread info
    const processed = localItems.map(item => {
      const tool = item.tool || item.type || "";
      const mode = item.data?.mode || "";

      // Get title from first message for research/case discussion
      let title = item.title;
      if ((tool === "research") && item.data?.messages) {
        const firstUserMessage = item.data.messages.find((msg: any) => msg.role === "user");
        if (firstUserMessage?.content) {
          title = firstUserMessage.content.substring(0, 60);
        }
      }

      return {
        id: item.data?.thread_id || item.id,
        title: title || "Untitled",
        tool: tool,
        mode: mode,
        timestamp: typeof item.timestamp === "string"
          ? new Date(item.timestamp).getTime()
          : item.timestamp || Date.now(),
        preview: item.preview || "",
        data: item.data,
      };
    });

    // Deduplicate by id, keep most recent
    const itemMap = new Map<string, HistoryItem>();
    processed.forEach(item => {
      const existing = itemMap.get(item.id);
      if (!existing || item.timestamp > existing.timestamp) {
        itemMap.set(item.id, item);
      }
    });

    // Sort by timestamp descending
    const sorted = Array.from(itemMap.values())
      .sort((a, b) => b.timestamp - a.timestamp);

    setItems(sorted);
  }

  function getItemCategory(item: HistoryItem): { label: string } {
    const tool = item.tool || item.type || "";

    if (tool === "property_opinion" || tool === "property_opinion_v2" || tool === "opinion" || tool === "opinion_v2") {
      return { label: "Opinion" };
    }

    if (tool === "factual_research" || tool === "research") {
      return { label: "Research" };
    }

    if (tool === "case_discussion") {
      return { label: "Case Discussion" };
    }

    return { label: "Research" };
  }

  function handleItemClick(item: HistoryItem) {
    setSelectedItemId(item.id);

    // Switch to appropriate tool
    const tool = item.tool || item.type || "";
    if (tool === "property_opinion" || tool === "property_opinion_v2" || tool === "opinion" || tool === "opinion_v2") {
      setActiveTool("property_opinion");
    } else if (tool === "case_discussion") {
      setActiveTool("case_discussion");
    } else {
      setActiveTool("factual_research");
    }

    // Load the item
    loadHistoryItem({
      id: item.id,
      title: item.title,
      tool: item.tool,
      type: item.tool,
      timestamp: item.timestamp,
      preview: item.preview,
      data: item.data,
    });
  }

  function formatTime(timestamp: number): string {
    const now = Date.now();
    const diff = now - timestamp;
    const minutes = Math.floor(diff / 60000);
    const hours = Math.floor(diff / 3600000);
    const days = Math.floor(diff / 86400000);

    if (minutes < 1) return "Just now";
    if (minutes < 60) return `${minutes}m ago`;
    if (hours < 24) return `${hours}h ago`;
    if (days < 7) return `${days}d ago`;
    return new Date(timestamp).toLocaleDateString();
  }

  const filteredItems = searchQuery
    ? items.filter(item =>
        item.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
        item.preview?.toLowerCase().includes(searchQuery.toLowerCase())
      )
    : items;

  return (
    <aside className="w-64 bg-white/50 dark:bg-black/50 backdrop-blur-sm flex flex-col border-l border-neutral-200/20 dark:border-neutral-800/20 transition-all duration-300">
      {/* Header */}
      <div className="px-3 py-2 border-b border-neutral-200/20 dark:border-neutral-800/20 transition-colors duration-300">
        <div className="flex items-center justify-between mb-2">
          <h2 className="text-sm font-semibold text-neutral-800 dark:text-neutral-100">
            History
          </h2>
          <span className="text-xs text-neutral-400 dark:text-neutral-500">{filteredItems.length}</span>
        </div>
        <Input
          placeholder="Search..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          className="h-7 text-sm bg-neutral-100/80 dark:bg-neutral-900/80 backdrop-blur-sm border-neutral-200/30 dark:border-neutral-700/30 text-neutral-800 dark:text-neutral-200 placeholder:text-neutral-400 dark:placeholder:text-neutral-500 transition-all duration-300"
        />
      </div>

      {/* Items List */}
      <div className="flex-1 overflow-y-auto">
        {filteredItems.length === 0 ? (
          <div className="flex items-center justify-center h-24 text-neutral-400 dark:text-neutral-500">
            <p className="text-xs">No history</p>
          </div>
        ) : (
          <div>
            {filteredItems.map((item) => {
              const isSelected = selectedItemId === item.id;
              const category = getItemCategory(item);

              return (
                <button
                  key={item.id}
                  onClick={() => handleItemClick(item)}
                  className={`w-full text-left px-3 py-2 transition-all duration-200 ${
                    isSelected
                      ? "bg-neutral-100/80 dark:bg-neutral-800/80 backdrop-blur-sm"
                      : "hover:bg-neutral-50/60 dark:hover:bg-neutral-900/40"
                  }`}
                >
                  {/* Title */}
                  <p className={`text-sm font-medium truncate ${
                    isSelected
                      ? "text-neutral-900 dark:text-white"
                      : "text-neutral-800 dark:text-neutral-200"
                  }`}>
                    {item.title}
                  </p>
                  {/* Category and time on same line */}
                  <div className="flex items-center justify-between mt-0.5">
                    <span className="text-xs text-neutral-500 dark:text-neutral-400">
                      {category.label}
                    </span>
                    <span className="text-xs text-neutral-400 dark:text-neutral-500">
                      {formatTime(item.timestamp)}
                    </span>
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </div>
    </aside>
  );
}
