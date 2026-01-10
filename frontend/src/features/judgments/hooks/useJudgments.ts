/**
 * useJudgments Hook
 * State management and API logic for judgment search
 */

"use client";

import { useState, useCallback } from "react";
import type {
  Judgment,
  ClarificationQuestion,
  SearchResultsMeta,
  SearchMode,
} from "../types";
import { interactiveSearch, fetchDocument } from "../services/jikrApi";

export function useJudgments() {
  // Search state
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<SearchMode>("idle");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Questions state
  const [questions, setQuestions] = useState<ClarificationQuestion[]>([]);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [currentQuestionIndex, setCurrentQuestionIndex] = useState(0);
  const [extractedSignals, setExtractedSignals] = useState<
    Record<string, string | null>
  >({});

  // Results state
  const [results, setResults] = useState<Judgment[]>([]);
  const [resultsMeta, setResultsMeta] = useState<SearchResultsMeta | null>(null);

  // Expanded judgment
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [fullText, setFullText] = useState<Record<string, string>>({});
  const [loadingDoc, setLoadingDoc] = useState<string | null>(null);

  // Start search
  const startSearch = useCallback(async () => {
    if (!query.trim()) return;

    setLoading(true);
    setError(null);
    setQuestions([]);
    setAnswers({});
    setCurrentQuestionIndex(0);
    setResults([]);
    setResultsMeta(null);

    try {
      const data = await interactiveSearch({ query: query.trim() });

      if (data.status === "needs_clarification" && data.questions) {
        setQuestions(data.questions);
        setExtractedSignals(data.extracted_signals || {});
        setMode("questions");
      } else if (data.status === "success" && data.judgments) {
        setResults(data.judgments);
        setResultsMeta({
          query_used: data.query_used || "",
          total_count: data.total_count || 0,
          confidence_level: data.confidence_level || "high",
          summary: data.summary || "",
        });
        setMode("results");
      }
    } catch (err) {
      console.error("Search error:", err);
      setError(err instanceof Error ? err.message : "Search failed");
      setMode("idle");
    } finally {
      setLoading(false);
    }
  }, [query]);

  // Submit answers
  const submitAnswers = useCallback(async () => {
    setLoading(true);
    setError(null);
    setMode("searching");

    try {
      const data = await interactiveSearch({
        query: query.trim(),
        answers,
      });

      if (data.status === "success" && data.judgments) {
        setResults(data.judgments);
        setResultsMeta({
          query_used: data.query_used || "",
          total_count: data.total_count || 0,
          confidence_level: data.confidence_level || "high",
          summary: data.summary || "",
        });
        setMode("results");
      } else if (data.status === "needs_clarification" && data.questions) {
        setQuestions(data.questions);
        setCurrentQuestionIndex(0);
        setMode("questions");
      }
    } catch (err) {
      console.error("Submit error:", err);
      setError(err instanceof Error ? err.message : "Search failed");
      setMode("idle");
    } finally {
      setLoading(false);
    }
  }, [query, answers]);

  // Answer selection
  const selectAnswer = useCallback((signalType: string, answerId: string) => {
    setAnswers((prev) => ({
      ...prev,
      [signalType]: answerId,
    }));
  }, []);

  // Navigation
  const goToNextQuestion = useCallback(() => {
    if (currentQuestionIndex < questions.length - 1) {
      setCurrentQuestionIndex((prev) => prev + 1);
    }
  }, [currentQuestionIndex, questions.length]);

  const goToPrevQuestion = useCallback(() => {
    if (currentQuestionIndex > 0) {
      setCurrentQuestionIndex((prev) => prev - 1);
    }
  }, [currentQuestionIndex]);

  // Fetch full text
  const fetchFullText = useCallback(
    async (docId: string) => {
      if (fullText[docId]) return;

      setLoadingDoc(docId);
      try {
        const doc = await fetchDocument(docId);
        if (doc?.doc) {
          setFullText((prev) => ({
            ...prev,
            [docId]: doc.doc,
          }));
        }
      } catch (err) {
        console.error("Failed to fetch document:", err);
      } finally {
        setLoadingDoc(null);
      }
    },
    [fullText]
  );

  // Toggle expanded
  const toggleExpanded = useCallback(
    (docId: string) => {
      if (expandedId === docId) {
        setExpandedId(null);
      } else {
        setExpandedId(docId);
        fetchFullText(docId);
      }
    },
    [expandedId, fetchFullText]
  );

  // Reset
  const resetSearch = useCallback(() => {
    setQuery("");
    setMode("idle");
    setQuestions([]);
    setAnswers({});
    setCurrentQuestionIndex(0);
    setResults([]);
    setResultsMeta(null);
    setError(null);
    setExpandedId(null);
  }, []);

  // Computed values
  const currentQuestion = questions[currentQuestionIndex];
  const currentAnswer = currentQuestion ? answers[currentQuestion.signal_type] : undefined;
  const allAnswered = questions.every((q) => answers[q.signal_type]);

  return {
    // State
    query,
    setQuery,
    mode,
    loading,
    error,
    questions,
    answers,
    currentQuestionIndex,
    extractedSignals,
    results,
    resultsMeta,
    expandedId,
    fullText,
    loadingDoc,

    // Computed
    currentQuestion,
    currentAnswer,
    allAnswered,

    // Actions
    startSearch,
    submitAnswers,
    selectAnswer,
    goToNextQuestion,
    goToPrevQuestion,
    toggleExpanded,
    resetSearch,
  };
}
