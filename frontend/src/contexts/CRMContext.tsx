/**
 * CRM Context - State management
 */

"use client";

import React, { createContext, useContext, useState, useEffect, ReactNode } from "react";
import { getCurrentUser } from "@/lib/auth";

export type ActiveTool = "none" | "property_opinion" | "property_opinion_v2" | "research" | "drafts" | "judgments" | "raja" | "judgment_discussion" | "case_discussion" | "factual_research";

export interface CRMState {
  activeTool: ActiveTool;
  selectedClientId: string | null;
  user: ReturnType<typeof getCurrentUser>;
  loadedHistoryItem: any | null;
}

interface CRMContextType extends CRMState {
  setActiveTool: (tool: ActiveTool) => void;
  setSelectedClientId: (clientId: string | null) => void;
  loadHistoryItem: (item: any) => void;
}

const CRMContext = createContext<CRMContextType | undefined>(undefined);

export function CRMProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<CRMState>({
    activeTool: "factual_research", // Default to Research
    selectedClientId: null,
    user: getCurrentUser(),
    loadedHistoryItem: null,
  });

  useEffect(() => {
    const user = getCurrentUser();
    setState((prev) => ({ ...prev, user }));
  }, []);

  const setActiveTool = (tool: ActiveTool) => {
    setState((prev) => ({ ...prev, activeTool: tool }));
  };

  const setSelectedClientId = (clientId: string | null) => {
    setState((prev) => ({
      ...prev,
      selectedClientId: clientId,
    }));
  };

  const loadHistoryItem = (item: any) => {
    setState((prev) => ({ ...prev, loadedHistoryItem: item }));
  };

  const value: CRMContextType = {
    ...state,
    setActiveTool,
    setSelectedClientId,
    loadHistoryItem,
  };

  return <CRMContext.Provider value={value}>{children}</CRMContext.Provider>;
}

export function useCRM() {
  const context = useContext(CRMContext);
  if (context === undefined) {
    throw new Error("useCRM must be used within a CRMProvider");
  }
  return context;
}
