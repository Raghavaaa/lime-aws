/**
 * JIKR API Service
 * Handles all API calls for judgment search
 */

import { getAuthToken } from "@/lib/auth";
import type { InteractiveSearchRequest, InteractiveResponse } from "../types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:1001";

/**
 * Perform interactive search with questionnaire flow
 */
export async function interactiveSearch(
  request: InteractiveSearchRequest
): Promise<InteractiveResponse> {
  const token = getAuthToken();

  const response = await fetch(`${API_BASE}/api/jikr/interactive`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({
      query: request.query.trim(),
      answers: request.answers,
      max_results: request.max_results ?? 15,
      include_full_text: request.include_full_text ?? false,
    }),
  });

  if (!response.ok) {
    throw new Error(`Search failed: ${response.status}`);
  }

  return response.json();
}

/**
 * Fetch full document text
 */
export async function fetchDocument(docId: string): Promise<{ doc: string } | null> {
  const token = getAuthToken();

  const response = await fetch(
    `${API_BASE}/api/jikr/document/${docId}?include_full_text=true`,
    {
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    }
  );

  if (!response.ok) {
    return null;
  }

  const data = await response.json();
  return data.document || null;
}

/**
 * Fetch signal options for UI
 */
export async function fetchSignalOptions(): Promise<{
  positions: Array<{ id: string; label: string; description: string }>;
  stages: Array<{ id: string; label: string; description: string }>;
  concerns: Array<{ id: string; label: string; description: string }>;
  matter_types: Array<{ id: string; label: string }>;
}> {
  const response = await fetch(`${API_BASE}/api/jikr/signals`);

  if (!response.ok) {
    throw new Error(`Failed to fetch signals: ${response.status}`);
  }

  return response.json();
}
