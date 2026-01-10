"use client";

import { useAuth } from "@clerk/nextjs";
import { useCallback } from "react";

const apiBase = process.env.NEXT_PUBLIC_API_URL || "http://localhost:1001";

export interface ApiResponse<T = any> {
  success: boolean;
  data?: T;
  error?: string;
  status?: number;
}

/**
 * Custom hook for making authenticated API calls with Clerk token
 */
export function useApi() {
  const { getToken, isSignedIn } = useAuth();

  const apiRequest = useCallback(
    async <T = any>(
      endpoint: string,
      options: RequestInit = {}
    ): Promise<ApiResponse<T>> => {
      try {
        const url = endpoint.startsWith("http") ? endpoint : `${apiBase}${endpoint}`;

        // Get Clerk token
        let token: string | null = null;
        if (isSignedIn) {
          token = await getToken();
        }

        const response = await fetch(url, {
          ...options,
          headers: {
            "Content-Type": "application/json",
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
            ...options.headers,
          },
        });

        // Handle 401 Unauthorized
        if (response.status === 401) {
          return {
            success: false,
            error: "Session expired. Please login again.",
            status: 401,
          };
        }

        // Parse response
        const contentType = response.headers.get("content-type");
        let data: any;

        if (contentType?.includes("application/json")) {
          data = await response.json();
        } else {
          data = await response.text();
        }

        if (!response.ok) {
          return {
            success: false,
            error: data?.detail || data?.message || `HTTP ${response.status}`,
            status: response.status,
            data,
          };
        }

        return {
          success: true,
          data,
          status: response.status,
        };
      } catch (error) {
        if (error instanceof Error) {
          return {
            success: false,
            error: error.message,
          };
        }
        return {
          success: false,
          error: "Unknown error occurred",
        };
      }
    },
    [getToken, isSignedIn]
  );

  const get = useCallback(
    <T = any>(endpoint: string, options?: RequestInit) =>
      apiRequest<T>(endpoint, { ...options, method: "GET" }),
    [apiRequest]
  );

  const post = useCallback(
    <T = any>(endpoint: string, body?: any, options?: RequestInit) =>
      apiRequest<T>(endpoint, {
        ...options,
        method: "POST",
        body: body ? JSON.stringify(body) : undefined,
      }),
    [apiRequest]
  );

  const put = useCallback(
    <T = any>(endpoint: string, body?: any, options?: RequestInit) =>
      apiRequest<T>(endpoint, {
        ...options,
        method: "PUT",
        body: body ? JSON.stringify(body) : undefined,
      }),
    [apiRequest]
  );

  const del = useCallback(
    <T = any>(endpoint: string, options?: RequestInit) =>
      apiRequest<T>(endpoint, { ...options, method: "DELETE" }),
    [apiRequest]
  );

  return {
    get,
    post,
    put,
    delete: del,
    apiRequest,
    isSignedIn,
  };
}

/**
 * Get token for server-side or non-hook contexts
 * Use this sparingly - prefer useApi hook in components
 */
export async function getClerkToken(): Promise<string | null> {
  // This only works on the client side
  if (typeof window === "undefined") return null;

  // Access Clerk's client-side token
  // @ts-ignore - accessing Clerk's internal client
  const clerk = window.Clerk;
  if (clerk?.session) {
    return clerk.session.getToken();
  }
  return null;
}
