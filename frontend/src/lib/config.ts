/**
 * Frontend Configuration
 * API base URL and authentication helpers
 */

export const apiBase = process.env.NEXT_PUBLIC_API_URL || "http://localhost:1001";

export interface AuthHeaders {
  Authorization: string;
  "Content-Type": string;
  [key: string]: string;
}

/**
 * Get Clerk token from the global Clerk instance
 * This accesses Clerk's session token directly without needing React hooks
 */
async function getClerkTokenDirect(): Promise<string | null> {
  if (typeof window === "undefined") return null;

  // @ts-ignore - accessing Clerk's client-side instance
  const clerk = window.Clerk;
  if (clerk?.session) {
    try {
      return await clerk.session.getToken();
    } catch (e) {
      console.error("Failed to get Clerk token:", e);
      return null;
    }
  }
  return null;
}

/**
 * Get authentication headers for API calls (async version)
 * Uses Clerk's session token directly
 */
export async function getAuthHeadersAsync(): Promise<AuthHeaders> {
  const token = await getClerkTokenDirect();

  return {
    Authorization: token ? `Bearer ${token}` : "",
    "Content-Type": "application/json",
  };
}

/**
 * @deprecated Use getAuthHeadersAsync() or useApi hook instead
 * Synchronous version - attempts to get cached token, may not work
 */
export function getAuthHeaders(): AuthHeaders {
  if (typeof window === "undefined") {
    return {
      Authorization: "",
      "Content-Type": "application/json",
    };
  }

  // Try to get token from Clerk's cached session (synchronous access)
  // @ts-ignore
  const clerk = window.Clerk;
  let token: string | null = null;

  if (clerk?.session?.lastToken) {
    token = clerk.session.lastToken;
  }

  return {
    Authorization: token ? `Bearer ${token}` : "",
    "Content-Type": "application/json",
  };
}
