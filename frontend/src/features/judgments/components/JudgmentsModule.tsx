/**
 * JudgmentsModule - JIKR Integration with 4-Level Questionnaire
 * Strategic Retrieval Meta-Algorithm powered judgment search
 */

"use client";

import React from "react";
import {
  Search,
  Loader2,
  ChevronDown,
  ChevronUp,
  ChevronRight,
  Scale,
  Clock,
  Building2,
  CheckCircle2,
  AlertCircle,
  ArrowRight,
  RotateCcw,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { useJudgments } from "../hooks/useJudgments";
import type { Judgment } from "../types";

// =============================================================================
// SUB-COMPONENTS
// =============================================================================

function IdleView({
  query,
  setQuery,
  startSearch,
  loading,
  error,
}: {
  query: string;
  setQuery: (q: string) => void;
  startSearch: () => void;
  loading: boolean;
  error: string | null;
}) {
  return (
    <div className="h-full flex flex-col bg-neutral-50 dark:bg-neutral-950">
      <div className="flex-1 flex items-center justify-center p-6">
        <div className="max-w-xl w-full text-center">
          <Scale className="w-16 h-16 mx-auto text-neutral-300 dark:text-neutral-700 mb-6" />
          <h2 className="text-2xl font-semibold text-neutral-800 dark:text-neutral-200 mb-3">
            Strategic Judgment Search
          </h2>
          <p className="text-neutral-600 dark:text-neutral-400 mb-8">
            Find relevant judgments aligned to your strategic position using SRMA
            (Strategic Retrieval Meta-Algorithm)
          </p>

          <div className="relative mb-4">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && startSearch()}
              placeholder="Describe your legal issue..."
              className="w-full h-14 pl-12 pr-4 rounded-xl border-2 border-neutral-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 text-neutral-900 dark:text-white placeholder-neutral-400 focus:outline-none focus:border-neutral-400 dark:focus:border-neutral-500 text-lg"
            />
            <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-neutral-400" />
          </div>

          <Button
            onClick={startSearch}
            disabled={loading || !query.trim()}
            size="lg"
            className="w-full h-12 bg-neutral-900 dark:bg-white text-white dark:text-black hover:bg-neutral-800 dark:hover:bg-neutral-100"
          >
            {loading ? (
              <Loader2 className="w-5 h-5 animate-spin" />
            ) : (
              <>
                <Search className="w-5 h-5 mr-2" />
                Start Search
              </>
            )}
          </Button>

          {error && (
            <div className="mt-4 p-3 rounded-lg bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 flex items-center gap-2 text-sm text-red-700 dark:text-red-300">
              <AlertCircle className="w-4 h-4 flex-shrink-0" />
              {error}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function QuestionsView({
  query,
  questions,
  answers,
  currentQuestionIndex,
  currentQuestion,
  currentAnswer,
  allAnswered,
  loading,
  selectAnswer,
  goToPrevQuestion,
  goToNextQuestion,
  submitAnswers,
  resetSearch,
}: {
  query: string;
  questions: Array<{ signal_type: string; question: string; options: Array<{ id: string; label: string; description?: string }>; hint?: string }>;
  answers: Record<string, string>;
  currentQuestionIndex: number;
  currentQuestion: { signal_type: string; question: string; options: Array<{ id: string; label: string; description?: string }>; hint?: string } | undefined;
  currentAnswer: string | undefined;
  allAnswered: boolean;
  loading: boolean;
  selectAnswer: (signalType: string, answerId: string) => void;
  goToPrevQuestion: () => void;
  goToNextQuestion: () => void;
  submitAnswers: () => void;
  resetSearch: () => void;
}) {
  return (
    <div className="h-full flex flex-col bg-neutral-50 dark:bg-neutral-950">
      {/* Header */}
      <div className="p-4 border-b border-neutral-200 dark:border-neutral-800 bg-white dark:bg-black">
        <div className="max-w-2xl mx-auto">
          <div className="flex items-center justify-between mb-2">
            <span className="text-sm text-neutral-500">
              Question {currentQuestionIndex + 1} of {questions.length}
            </span>
            <button
              onClick={resetSearch}
              className="text-sm text-neutral-500 hover:text-neutral-700 dark:hover:text-neutral-300 flex items-center gap-1"
            >
              <RotateCcw className="w-3 h-3" />
              Start Over
            </button>
          </div>
          <div className="h-1.5 bg-neutral-200 dark:bg-neutral-700 rounded-full overflow-hidden">
            <div
              className="h-full bg-neutral-800 dark:bg-neutral-300 transition-all duration-300"
              style={{
                width: `${((currentQuestionIndex + 1) / questions.length) * 100}%`,
              }}
            />
          </div>
        </div>
      </div>

      {/* Question Content */}
      <div className="flex-1 overflow-y-auto p-6">
        <div className="max-w-2xl mx-auto">
          <div className="mb-8 p-4 rounded-lg bg-white dark:bg-neutral-900 border border-neutral-200 dark:border-neutral-800">
            <span className="text-xs text-neutral-500 uppercase tracking-wider">Your Query</span>
            <p className="mt-1 text-neutral-900 dark:text-white font-medium">{query}</p>
          </div>

          <div className="mb-6">
            <h3 className="text-xl font-semibold text-neutral-900 dark:text-white mb-2">
              {currentQuestion?.question}
            </h3>
            {currentQuestion?.hint && (
              <p className="text-sm text-neutral-500 dark:text-neutral-400">
                {currentQuestion.hint}
              </p>
            )}
          </div>

          <div className="space-y-3">
            {currentQuestion?.options.map((option) => (
              <button
                key={option.id}
                onClick={() => selectAnswer(currentQuestion.signal_type, option.id)}
                className={`w-full p-4 rounded-lg border-2 text-left transition-all ${
                  currentAnswer === option.id
                    ? "border-neutral-800 dark:border-neutral-300 bg-neutral-100 dark:bg-neutral-800"
                    : "border-neutral-200 dark:border-neutral-700 hover:border-neutral-400 dark:hover:border-neutral-500 bg-white dark:bg-neutral-900"
                }`}
              >
                <div className="flex items-start gap-3">
                  <div
                    className={`w-5 h-5 rounded-full border-2 flex items-center justify-center flex-shrink-0 mt-0.5 ${
                      currentAnswer === option.id
                        ? "border-neutral-800 dark:border-neutral-300 bg-neutral-800 dark:bg-neutral-300"
                        : "border-neutral-300 dark:border-neutral-600"
                    }`}
                  >
                    {currentAnswer === option.id && (
                      <CheckCircle2 className="w-3 h-3 text-white dark:text-black" />
                    )}
                  </div>
                  <div>
                    <div className="font-medium text-neutral-900 dark:text-white">
                      {option.label}
                    </div>
                    {option.description && (
                      <div className="text-sm text-neutral-500 dark:text-neutral-400 mt-0.5">
                        {option.description}
                      </div>
                    )}
                  </div>
                </div>
              </button>
            ))}
          </div>

          {Object.keys(answers).length > 0 && (
            <div className="mt-8 p-4 rounded-lg bg-neutral-100 dark:bg-neutral-800/50">
              <span className="text-xs text-neutral-500 uppercase tracking-wider">
                Your Selections
              </span>
              <div className="mt-2 flex flex-wrap gap-2">
                {Object.entries(answers).map(([signal, answerId]) => {
                  const q = questions.find((q) => q.signal_type === signal);
                  const opt = q?.options.find((o) => o.id === answerId);
                  return (
                    <span
                      key={signal}
                      className="px-2 py-1 text-sm rounded bg-white dark:bg-neutral-700 border border-neutral-200 dark:border-neutral-600"
                    >
                      {opt?.label || answerId}
                    </span>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Footer Navigation */}
      <div className="p-4 border-t border-neutral-200 dark:border-neutral-800 bg-white dark:bg-black">
        <div className="max-w-2xl mx-auto flex items-center justify-between">
          <Button
            variant="ghost"
            onClick={goToPrevQuestion}
            disabled={currentQuestionIndex === 0}
            className="text-neutral-600 dark:text-neutral-400"
          >
            Back
          </Button>

          <div className="flex items-center gap-2">
            {questions.map((_, idx) => (
              <div
                key={idx}
                className={`w-2 h-2 rounded-full ${
                  idx === currentQuestionIndex
                    ? "bg-neutral-800 dark:bg-neutral-300"
                    : answers[questions[idx]?.signal_type]
                    ? "bg-neutral-400"
                    : "bg-neutral-200 dark:bg-neutral-700"
                }`}
              />
            ))}
          </div>

          {currentQuestionIndex < questions.length - 1 ? (
            <Button
              onClick={goToNextQuestion}
              disabled={!currentAnswer}
              className="bg-neutral-900 dark:bg-white text-white dark:text-black"
            >
              Next
              <ChevronRight className="w-4 h-4 ml-1" />
            </Button>
          ) : (
            <Button
              onClick={submitAnswers}
              disabled={!allAnswered || loading}
              className="bg-neutral-900 dark:bg-white text-white dark:text-black"
            >
              {loading ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <>
                  Search Judgments
                  <ArrowRight className="w-4 h-4 ml-1" />
                </>
              )}
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}

function SearchingView() {
  return (
    <div className="h-full flex items-center justify-center bg-neutral-50 dark:bg-neutral-950">
      <div className="text-center">
        <Loader2 className="w-12 h-12 animate-spin text-neutral-400 mx-auto mb-4" />
        <p className="text-neutral-600 dark:text-neutral-400">
          Searching for relevant judgments...
        </p>
      </div>
    </div>
  );
}

// Strip HTML tags from text
function stripHtml(html: string): string {
  if (!html) return "";
  return html.replace(/<[^>]*>/g, "").replace(/&nbsp;/g, " ").trim();
}

function JudgmentCard({
  judgment,
  isExpanded,
  fullText,
  loadingDoc,
  onToggle,
}: {
  judgment: Judgment;
  isExpanded: boolean;
  fullText: string | undefined;
  loadingDoc: boolean;
  onToggle: () => void;
}) {
  const cleanSnippet = stripHtml(judgment.snippet || "");

  return (
    <div className="bg-white dark:bg-neutral-900 rounded-lg border border-neutral-200 dark:border-neutral-800 overflow-hidden">
      <div
        className="p-3 cursor-pointer hover:bg-neutral-50 dark:hover:bg-neutral-800/50 transition-colors"
        onClick={onToggle}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex-1 min-w-0">
            <h3 className="font-medium text-sm text-neutral-900 dark:text-white line-clamp-2">
              {judgment.title}
            </h3>
            <div className="flex flex-wrap items-center gap-2 mt-1.5 text-xs text-neutral-500 dark:text-neutral-400">
              {judgment.court && (
                <span className="flex items-center gap-1">
                  <Building2 className="w-3 h-3" />
                  {judgment.court}
                </span>
              )}
              {judgment.date && (
                <span className="flex items-center gap-1">
                  <Clock className="w-3 h-3" />
                  {judgment.date}
                </span>
              )}
              {judgment.outcome && (
                <span
                  className={`px-1.5 py-0.5 rounded text-xs font-medium ${
                    judgment.outcome === "allowed"
                      ? "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400"
                      : judgment.outcome === "dismissed"
                      ? "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400"
                      : "bg-neutral-100 text-neutral-700 dark:bg-neutral-800 dark:text-neutral-400"
                  }`}
                >
                  {judgment.outcome}
                </span>
              )}
            </div>
          </div>
          <div className="flex items-center gap-2 flex-shrink-0">
            <div className="text-right">
              <div className="text-lg font-semibold text-neutral-900 dark:text-white">
                {(judgment.final_rank * 100).toFixed(0)}%
              </div>
            </div>
            {isExpanded ? (
              <ChevronUp className="w-4 h-4 text-neutral-400" />
            ) : (
              <ChevronDown className="w-4 h-4 text-neutral-400" />
            )}
          </div>
        </div>

        {cleanSnippet && !isExpanded && (
          <p className="mt-2 text-xs text-neutral-600 dark:text-neutral-400 line-clamp-2">
            {cleanSnippet}
          </p>
        )}
      </div>

      {isExpanded && (
        <div className="border-t border-neutral-200 dark:border-neutral-800">
          {/* Snippet in expanded view - shown first */}
          {cleanSnippet && (
            <div className="px-3 py-2 bg-neutral-50 dark:bg-neutral-800/30">
              <p className="text-xs text-neutral-700 dark:text-neutral-300 leading-relaxed">
                {cleanSnippet}
              </p>
            </div>
          )}

          {/* Full text section */}
          <div className="p-3 border-t border-neutral-200 dark:border-neutral-700">
            {loadingDoc ? (
              <div className="flex items-center justify-center py-4">
                <Loader2 className="w-5 h-5 animate-spin text-neutral-400" />
              </div>
            ) : fullText ? (
              <div
                className="text-xs text-neutral-700 dark:text-neutral-300 whitespace-pre-wrap max-h-64 overflow-y-auto p-3 bg-neutral-50 dark:bg-neutral-800 rounded"
                dangerouslySetInnerHTML={{ __html: fullText }}
              />
            ) : (
              <p className="text-xs text-neutral-500 text-center py-2">
                Click to load full text
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function ResultsView({
  results,
  resultsMeta,
  answers,
  expandedId,
  fullText,
  loadingDoc,
  toggleExpanded,
  resetSearch,
}: {
  results: Judgment[];
  resultsMeta: { summary: string; confidence_level: string } | null;
  answers: Record<string, string>;
  expandedId: string | null;
  fullText: Record<string, string>;
  loadingDoc: string | null;
  toggleExpanded: (id: string) => void;
  resetSearch: () => void;
}) {
  return (
    <div className="h-full flex flex-col bg-neutral-50 dark:bg-neutral-950">
      {/* Compact Header */}
      <div className="p-3 border-b border-neutral-200 dark:border-neutral-800 bg-white dark:bg-black">
        <div className="max-w-3xl mx-auto">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <Scale className="w-5 h-5 text-neutral-400" />
              <div>
                <h2 className="text-sm font-semibold text-neutral-900 dark:text-white">
                  Top {results.length} Landmark Judgments
                </h2>
                <p className="text-xs text-neutral-500">
                  {resultsMeta?.confidence_level === "high" ? (
                    <span className="text-green-600 dark:text-green-400">Tier 1-2 Match</span>
                  ) : resultsMeta?.confidence_level === "broadened" ? (
                    <span className="text-amber-600 dark:text-amber-400">Broadened</span>
                  ) : (
                    <span className="text-neutral-500">Tier 3 Match</span>
                  )}
                </p>
              </div>
            </div>
            <Button variant="ghost" size="sm" onClick={resetSearch} className="gap-1 text-xs">
              <RotateCcw className="w-3 h-3" />
              New
            </Button>
          </div>
        </div>
      </div>

      {/* Results List */}
      <div className="flex-1 overflow-y-auto p-3">
        <div className="max-w-3xl mx-auto space-y-2">
          {results.map((judgment) => (
            <JudgmentCard
              key={judgment.doc_id}
              judgment={judgment}
              isExpanded={expandedId === judgment.doc_id}
              fullText={fullText[judgment.doc_id]}
              loadingDoc={loadingDoc === judgment.doc_id}
              onToggle={() => toggleExpanded(judgment.doc_id)}
            />
          ))}

          {results.length === 0 && (
            <div className="text-center py-8">
              <AlertCircle className="w-10 h-10 text-neutral-300 dark:text-neutral-700 mx-auto mb-2" />
              <p className="text-sm text-neutral-600 dark:text-neutral-400">
                No judgments found. Try broadening your search.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// =============================================================================
// MAIN COMPONENT
// =============================================================================

export default function JudgmentsModule() {
  const {
    query,
    setQuery,
    mode,
    loading,
    error,
    questions,
    answers,
    currentQuestionIndex,
    results,
    resultsMeta,
    expandedId,
    fullText,
    loadingDoc,
    currentQuestion,
    currentAnswer,
    allAnswered,
    startSearch,
    submitAnswers,
    selectAnswer,
    goToNextQuestion,
    goToPrevQuestion,
    toggleExpanded,
    resetSearch,
  } = useJudgments();

  if (mode === "idle") {
    return (
      <IdleView
        query={query}
        setQuery={setQuery}
        startSearch={startSearch}
        loading={loading}
        error={error}
      />
    );
  }

  if (mode === "questions") {
    return (
      <QuestionsView
        query={query}
        questions={questions}
        answers={answers}
        currentQuestionIndex={currentQuestionIndex}
        currentQuestion={currentQuestion}
        currentAnswer={currentAnswer}
        allAnswered={allAnswered}
        loading={loading}
        selectAnswer={selectAnswer}
        goToPrevQuestion={goToPrevQuestion}
        goToNextQuestion={goToNextQuestion}
        submitAnswers={submitAnswers}
        resetSearch={resetSearch}
      />
    );
  }

  if (mode === "searching") {
    return <SearchingView />;
  }

  return (
    <ResultsView
      results={results}
      resultsMeta={resultsMeta}
      answers={answers}
      expandedId={expandedId}
      fullText={fullText}
      loadingDoc={loadingDoc}
      toggleExpanded={toggleExpanded}
      resetSearch={resetSearch}
    />
  );
}
