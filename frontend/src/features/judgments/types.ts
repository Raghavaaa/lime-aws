/**
 * Judgments Feature Types
 * JIKR - Judgment Intelligence Knowledge Retrieval
 */

// Signal enums
export type Position = "plaintiff" | "defendant" | "appellant" | "respondent" | "petitioner" | "neutral";
export type Stage = "pre_filing" | "filing" | "interim" | "trial" | "appeal" | "review" | "execution";
export type Concern = "legal_basis" | "evidence" | "procedure" | "remedies";
export type MatterType = "civil" | "criminal" | "constitutional" | "property" | "family" | "labour" | "commercial" | "taxation" | "arbitration" | "consumer";

// Data types
export interface Judgment {
  doc_id: string;
  title: string;
  court: string | null;
  date: string | null;
  citation: string | null;
  snippet: string | null;
  url: string | null;
  strategic_score: number;
  stage_score: number;
  concern_score: number;
  authority_score: number;
  final_rank: number;
  outcome: string | null;
  provisions_cited: string[];
}

export interface QuestionOption {
  id: string;
  label: string;
  description?: string;
}

export interface ClarificationQuestion {
  signal_type: string;
  question: string;
  options: QuestionOption[];
  hint?: string;
  required: boolean;
}

export interface InteractiveSearchRequest {
  query: string;
  answers?: Record<string, string>;
  max_results?: number;
  include_full_text?: boolean;
}

export interface InteractiveResponse {
  status: "needs_clarification" | "success";
  questions?: ClarificationQuestion[];
  extracted_signals?: Record<string, string | null>;
  inferred_context?: Record<string, unknown>;
  query_used?: string;
  judgments?: Judgment[];
  total_count?: number;
  confidence_level?: string;
  summary?: string;
}

export interface SearchResultsMeta {
  query_used: string;
  total_count: number;
  confidence_level: string;
  summary: string;
}

export type SearchMode = "idle" | "questions" | "searching" | "results";
