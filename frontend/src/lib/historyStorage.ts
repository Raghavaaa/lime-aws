/**
 * History Storage - IndexedDB/localStorage persistence
 * Saves history items to local storage for persistence between sessions
 */

interface HistoryItem {
  id: string;
  title: string;
  tool?: string;
  type?: string;
  scope: string;
  timestamp: number;
  preview?: string;
  data?: any;
}

const HISTORY_STORAGE_PREFIX = "history_";

/**
 * Get user ID from localStorage
 */
function getUserId(): string | null {
  if (typeof window === "undefined") return null;
  const userStr = localStorage.getItem("legalindia_user");
  if (!userStr) return null;
  try {
    const user = JSON.parse(userStr);
    return user.id || user.lawyer_id || null;
  } catch {
    return null;
  }
}

/**
 * Save history item to localStorage
 * For threads (items with thread_id in data), update existing item instead of adding new one
 */
export function saveHistoryItem(item: HistoryItem): void {
  if (typeof window === "undefined") return;
  
  const userId = getUserId();
  if (!userId) return;
  
  const key = `${HISTORY_STORAGE_PREFIX}${userId}`;
  const existing = localStorage.getItem(key);
  let history: HistoryItem[] = existing ? JSON.parse(existing) : [];
  
  // Check if this is a thread update (has thread_id in data)
  const threadId = item.data?.thread_id;
  if (threadId) {
    // Find existing item with same thread_id and update it
    const existingIndex = history.findIndex(h => h.data?.thread_id === threadId || h.id === item.id);
    if (existingIndex !== -1) {
      // Update existing thread
      history[existingIndex] = {
        ...item,
        timestamp: item.timestamp || history[existingIndex].timestamp || Date.now(),
      };
    } else {
      // New thread - add at beginning
      history.unshift({
        ...item,
        timestamp: item.timestamp || Date.now(),
      });
    }
  } else {
    // Non-thread item - check if ID exists
    const existingIndex = history.findIndex(h => h.id === item.id);
    if (existingIndex !== -1) {
      // Update existing item
      history[existingIndex] = {
        ...item,
        timestamp: item.timestamp || history[existingIndex].timestamp || Date.now(),
      };
    } else {
      // New item - add at beginning
      history.unshift({
        ...item,
        timestamp: item.timestamp || Date.now(),
      });
    }
  }
  
  // Keep only last 100 items
  if (history.length > 100) {
    history = history.slice(0, 100);
  }
  
  localStorage.setItem(key, JSON.stringify(history));
}

/**
 * Load history items from localStorage
 */
export function loadHistoryItems(scope?: string): HistoryItem[] {
  if (typeof window === "undefined") return [];
  
  const userId = getUserId();
  if (!userId) return [];
  
  const key = `${HISTORY_STORAGE_PREFIX}${userId}`;
  const existing = localStorage.getItem(key);
  if (!existing) return [];
  
  try {
    let history: HistoryItem[] = JSON.parse(existing);
    
    // Filter by scope if provided
    if (scope && scope !== "all") {
      history = history.filter(item => item.scope === scope);
    }
    
    // Return in reverse chronological order (newest first)
    return history.sort((a, b) => (b.timestamp || 0) - (a.timestamp || 0));
  } catch {
    return [];
  }
}

/**
 * Clear history for current user
 */
export function clearHistory(): void {
  if (typeof window === "undefined") return;
  
  const userId = getUserId();
  if (!userId) return;
  
  const key = `${HISTORY_STORAGE_PREFIX}${userId}`;
  localStorage.removeItem(key);
}

/**
 * Merge API history with local storage
 * Called after API fetch to ensure local persistence
 */
export function mergeHistoryFromAPI(apiItems: HistoryItem[]): void {
  if (typeof window === "undefined") return;
  
  const userId = getUserId();
  if (!userId) return;
  
  // Save each item to local storage
  apiItems.forEach(item => {
    saveHistoryItem(item);
  });
}


