/**
 * Drafts Module - Document generation with 4-gene architecture
 */

"use client";

import { useState, useEffect } from "react";
import { apiBase, getAuthHeadersAsync } from "@/lib/config";
import {
  FileText,
  Building2,
  Upload,
  Download,
  Eye,
  Loader2,
  ChevronDown,
  X,
  Plus,
  Trash2,
  Search,
} from "lucide-react";

interface DocumentType {
  type: string;
  label: string;
  category: string;
}

interface FormField {
  name: string;
  label: string;
  type: string;
  required: boolean;
  placeholder?: string;
  options?: string[];
}

interface Court {
  id: string;
  display_name: string;
  court_type: string;
  hierarchy: string[];
}

interface ContextSlot {
  slot: number;
  content: string | null;
  source_file: string | null;
  context_type: string | null;
}

export default function DraftsModule() {
  // State
  const [documentTypes, setDocumentTypes] = useState<DocumentType[]>([]);
  const [selectedDocType, setSelectedDocType] = useState<string>("");
  const [formFields, setFormFields] = useState<FormField[]>([]);
  const [formData, setFormData] = useState<Record<string, string>>({});
  const [courts, setCourts] = useState<Court[]>([]);
  const [selectedCourt, setSelectedCourt] = useState<string>("");
  const [contexts, setContexts] = useState<ContextSlot[]>([]);
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [preview, setPreview] = useState<string>("");
  const [error, setError] = useState<string>("");
  const [showCourtSearch, setShowCourtSearch] = useState(false);
  const [courtSearch, setCourtSearch] = useState("");
  const [courtResults, setCourtResults] = useState<any[]>([]);
  const [searchingCourts, setSearchingCourts] = useState(false);

  // Load document types on mount
  useEffect(() => {
    loadDocumentTypes();
    loadCourts();
    loadContexts();
  }, []);

  // Load form fields when document type changes
  useEffect(() => {
    if (selectedDocType) {
      loadFormFields(selectedDocType);
    }
  }, [selectedDocType]);

  async function loadDocumentTypes() {
    try {
      const res = await fetch(`${apiBase}/api/drafting/documents/types`, {
        headers: await getAuthHeadersAsync(),
      });
      if (res.ok) {
        const data = await res.json();
        setDocumentTypes(data.document_types || []);
      }
    } catch (err) {
      console.error("Failed to load document types:", err);
    }
  }

  async function loadFormFields(docType: string) {
    try {
      setLoading(true);
      const res = await fetch(`${apiBase}/api/drafting/documents/${docType}/fields`, {
        headers: await getAuthHeadersAsync(),
      });
      if (res.ok) {
        const data = await res.json();
        setFormFields(data.fields || []);
        // Reset form data
        const initialData: Record<string, string> = {};
        (data.fields || []).forEach((field: FormField) => {
          initialData[field.name] = "";
        });
        setFormData(initialData);
      }
    } catch (err) {
      console.error("Failed to load form fields:", err);
    } finally {
      setLoading(false);
    }
  }

  async function loadCourts() {
    try {
      const res = await fetch(`${apiBase}/api/drafting/courts`, {
        headers: await getAuthHeadersAsync(),
      });
      if (res.ok) {
        const data = await res.json();
        setCourts(data.courts || []);
      }
    } catch (err) {
      console.error("Failed to load courts:", err);
    }
  }

  async function loadContexts() {
    try {
      const res = await fetch(`${apiBase}/api/drafting/context`, {
        headers: await getAuthHeadersAsync(),
      });
      if (res.ok) {
        const data = await res.json();
        const slots: ContextSlot[] = [];
        (data.contexts || []).forEach((ctx: any, idx: number) => {
          slots.push({
            slot: idx + 1,
            content: ctx?.content || null,
            source_file: ctx?.source_file || null,
            context_type: ctx?.context_type || null,
          });
        });
        setContexts(slots);
      }
    } catch (err) {
      console.error("Failed to load contexts:", err);
    }
  }

  async function searchCourts(query: string) {
    if (!query.trim()) {
      setCourtResults([]);
      return;
    }
    try {
      setSearchingCourts(true);
      const res = await fetch(`${apiBase}/api/drafting/courts/db/search?query=${encodeURIComponent(query)}&limit=20`, {
        headers: await getAuthHeadersAsync(),
      });
      if (res.ok) {
        const data = await res.json();
        setCourtResults(data.results || []);
      }
    } catch (err) {
      console.error("Failed to search courts:", err);
    } finally {
      setSearchingCourts(false);
    }
  }

  async function handleFileUpload(slot: number, file: File) {
    const formDataUpload = new FormData();
    formDataUpload.append("slot", slot.toString());
    formDataUpload.append("file", file);

    try {
      const headers = await getAuthHeadersAsync();
      delete (headers as any)["Content-Type"]; // Let browser set multipart boundary

      const res = await fetch(`${apiBase}/api/drafting/context/upload`, {
        method: "POST",
        headers: { Authorization: headers.Authorization },
        body: formDataUpload,
      });

      if (res.ok) {
        loadContexts();
      } else {
        const err = await res.json();
        setError(err.detail || "Upload failed");
      }
    } catch (err) {
      setError("Upload failed");
    }
  }

  async function clearContext(slot: number) {
    try {
      await fetch(`${apiBase}/api/drafting/context/${slot}`, {
        method: "DELETE",
        headers: await getAuthHeadersAsync(),
      });
      loadContexts();
    } catch (err) {
      console.error("Failed to clear context:", err);
    }
  }

  async function generateDocument(previewOnly: boolean = false) {
    if (!selectedDocType) {
      setError("Please select a document type");
      return;
    }

    try {
      setGenerating(true);
      setError("");

      const endpoint = previewOnly ? "preview" : "generate";
      const res = await fetch(`${apiBase}/api/drafting/${endpoint}`, {
        method: "POST",
        headers: await getAuthHeadersAsync(),
        body: JSON.stringify({
          document_type: selectedDocType,
          form_data: formData,
          court_id: selectedCourt || null,
          output_format: "docx",
        }),
      });

      if (res.ok) {
        const data = await res.json();
        if (previewOnly) {
          setPreview(data.preview || data.content || "");
        } else {
          // Download the file
          const link = document.createElement("a");
          link.href = `data:application/vnd.openxmlformats-officedocument.wordprocessingml.document;base64,${data.content_base64}`;
          link.download = data.filename;
          link.click();
        }
      } else {
        const err = await res.json();
        setError(err.detail || "Generation failed");
      }
    } catch (err) {
      setError("Generation failed");
    } finally {
      setGenerating(false);
    }
  }

  return (
    <div className="flex flex-col h-full bg-neutral-50 dark:bg-neutral-900">
      {/* Header */}
      <div className="flex-shrink-0 px-6 py-4 border-b border-neutral-200 dark:border-neutral-700 bg-white dark:bg-neutral-800">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <FileText className="w-5 h-5 text-neutral-600 dark:text-neutral-400" />
            <h2 className="text-lg font-semibold text-neutral-800 dark:text-neutral-200">
              Document Drafting
            </h2>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => generateDocument(true)}
              disabled={generating || !selectedDocType}
              className="flex items-center gap-2 px-3 py-1.5 text-sm font-medium text-neutral-600 dark:text-neutral-300 bg-neutral-100 dark:bg-neutral-700 rounded-lg hover:bg-neutral-200 dark:hover:bg-neutral-600 disabled:opacity-50 transition-colors"
            >
              <Eye className="w-4 h-4" />
              Preview
            </button>
            <button
              onClick={() => generateDocument(false)}
              disabled={generating || !selectedDocType}
              className="flex items-center gap-2 px-4 py-1.5 text-sm font-medium text-white bg-neutral-800 dark:bg-neutral-200 dark:text-neutral-800 rounded-lg hover:bg-neutral-700 dark:hover:bg-neutral-300 disabled:opacity-50 transition-colors"
            >
              {generating ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Download className="w-4 h-4" />
              )}
              Generate
            </button>
          </div>
        </div>
      </div>

      {/* Main Content */}
      <div className="flex-1 overflow-y-auto p-6">
        <div className="max-w-4xl mx-auto space-y-6">
          {/* Error */}
          {error && (
            <div className="p-3 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg text-red-700 dark:text-red-300 text-sm">
              {error}
            </div>
          )}

          {/* Document Type Selection */}
          <div className="bg-white dark:bg-neutral-800 rounded-xl border border-neutral-200 dark:border-neutral-700 p-5">
            <h3 className="text-sm font-semibold text-neutral-700 dark:text-neutral-300 mb-3">
              Document Type
            </h3>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              {documentTypes.map((dt) => (
                <button
                  key={dt.type}
                  onClick={() => setSelectedDocType(dt.type)}
                  className={`p-3 text-left rounded-lg border transition-all ${
                    selectedDocType === dt.type
                      ? "border-neutral-800 dark:border-neutral-200 bg-neutral-100 dark:bg-neutral-700"
                      : "border-neutral-200 dark:border-neutral-600 hover:border-neutral-300 dark:hover:border-neutral-500"
                  }`}
                >
                  <div className="text-sm font-medium text-neutral-800 dark:text-neutral-200">
                    {dt.label}
                  </div>
                  <div className="text-xs text-neutral-500 dark:text-neutral-400 mt-0.5">
                    {dt.category}
                  </div>
                </button>
              ))}
              {documentTypes.length === 0 && (
                <div className="col-span-3 text-center py-8 text-neutral-500">
                  Loading document types...
                </div>
              )}
            </div>
          </div>

          {/* Court Selection */}
          <div className="bg-white dark:bg-neutral-800 rounded-xl border border-neutral-200 dark:border-neutral-700 p-5">
            <h3 className="text-sm font-semibold text-neutral-700 dark:text-neutral-300 mb-3 flex items-center gap-2">
              <Building2 className="w-4 h-4" />
              Court Selection
            </h3>

            {/* Search Courts */}
            <div className="relative mb-3">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-neutral-400" />
              <input
                type="text"
                placeholder="Search courts..."
                value={courtSearch}
                onChange={(e) => {
                  setCourtSearch(e.target.value);
                  searchCourts(e.target.value);
                }}
                onFocus={() => setShowCourtSearch(true)}
                className="w-full pl-10 pr-4 py-2 border border-neutral-200 dark:border-neutral-600 rounded-lg bg-white dark:bg-neutral-700 text-neutral-800 dark:text-neutral-200 text-sm focus:outline-none focus:ring-2 focus:ring-neutral-400"
              />
              {showCourtSearch && courtResults.length > 0 && (
                <div className="absolute z-10 w-full mt-1 bg-white dark:bg-neutral-700 border border-neutral-200 dark:border-neutral-600 rounded-lg shadow-lg max-h-60 overflow-y-auto">
                  {courtResults.map((court: any) => (
                    <button
                      key={court.id}
                      onClick={() => {
                        setSelectedCourt(court.id);
                        setCourtSearch(court.display_name || court.name);
                        setShowCourtSearch(false);
                      }}
                      className="w-full px-4 py-2 text-left hover:bg-neutral-100 dark:hover:bg-neutral-600 text-sm text-neutral-700 dark:text-neutral-200"
                    >
                      <div className="font-medium">{court.display_name || court.name}</div>
                      <div className="text-xs text-neutral-500">{court.category} - {court.state}</div>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Saved Courts */}
            {courts.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {courts.map((court) => (
                  <button
                    key={court.id}
                    onClick={() => setSelectedCourt(court.id)}
                    className={`px-3 py-1.5 text-xs font-medium rounded-full transition-colors ${
                      selectedCourt === court.id
                        ? "bg-neutral-800 dark:bg-neutral-200 text-white dark:text-neutral-800"
                        : "bg-neutral-100 dark:bg-neutral-700 text-neutral-600 dark:text-neutral-300 hover:bg-neutral-200 dark:hover:bg-neutral-600"
                    }`}
                  >
                    {court.display_name}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Form Fields */}
          {selectedDocType && formFields.length > 0 && (
            <div className="bg-white dark:bg-neutral-800 rounded-xl border border-neutral-200 dark:border-neutral-700 p-5">
              <h3 className="text-sm font-semibold text-neutral-700 dark:text-neutral-300 mb-4">
                Document Details
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {formFields.map((field) => (
                  <div key={field.name} className={field.type === "textarea" ? "sm:col-span-2" : ""}>
                    <label className="block text-xs font-medium text-neutral-600 dark:text-neutral-400 mb-1.5">
                      {field.label}
                      {field.required && <span className="text-red-500 ml-1">*</span>}
                    </label>
                    {field.type === "textarea" ? (
                      <textarea
                        value={formData[field.name] || ""}
                        onChange={(e) => setFormData({ ...formData, [field.name]: e.target.value })}
                        placeholder={field.placeholder}
                        rows={4}
                        className="w-full px-3 py-2 border border-neutral-200 dark:border-neutral-600 rounded-lg bg-white dark:bg-neutral-700 text-neutral-800 dark:text-neutral-200 text-sm focus:outline-none focus:ring-2 focus:ring-neutral-400 resize-none"
                      />
                    ) : field.type === "select" && field.options ? (
                      <select
                        value={formData[field.name] || ""}
                        onChange={(e) => setFormData({ ...formData, [field.name]: e.target.value })}
                        className="w-full px-3 py-2 border border-neutral-200 dark:border-neutral-600 rounded-lg bg-white dark:bg-neutral-700 text-neutral-800 dark:text-neutral-200 text-sm focus:outline-none focus:ring-2 focus:ring-neutral-400"
                      >
                        <option value="">Select...</option>
                        {field.options.map((opt) => (
                          <option key={opt} value={opt}>{opt}</option>
                        ))}
                      </select>
                    ) : (
                      <input
                        type={field.type === "date" ? "date" : "text"}
                        value={formData[field.name] || ""}
                        onChange={(e) => setFormData({ ...formData, [field.name]: e.target.value })}
                        placeholder={field.placeholder}
                        className="w-full px-3 py-2 border border-neutral-200 dark:border-neutral-600 rounded-lg bg-white dark:bg-neutral-700 text-neutral-800 dark:text-neutral-200 text-sm focus:outline-none focus:ring-2 focus:ring-neutral-400"
                      />
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Context Slots */}
          <div className="bg-white dark:bg-neutral-800 rounded-xl border border-neutral-200 dark:border-neutral-700 p-5">
            <h3 className="text-sm font-semibold text-neutral-700 dark:text-neutral-300 mb-3 flex items-center gap-2">
              <Upload className="w-4 h-4" />
              Context Documents (Optional)
            </h3>
            <p className="text-xs text-neutral-500 dark:text-neutral-400 mb-4">
              Upload reference documents to extract relevant information automatically.
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {[1, 2, 3, 4, 5].map((slot) => {
                const ctx = contexts.find((c) => c.slot === slot);
                const hasContent = ctx && ctx.content;

                return (
                  <div
                    key={slot}
                    className={`relative p-4 border-2 border-dashed rounded-lg transition-colors ${
                      hasContent
                        ? "border-green-300 dark:border-green-700 bg-green-50 dark:bg-green-900/20"
                        : "border-neutral-200 dark:border-neutral-600 hover:border-neutral-300 dark:hover:border-neutral-500"
                    }`}
                  >
                    {hasContent ? (
                      <div className="flex items-start justify-between">
                        <div className="flex-1 min-w-0">
                          <div className="text-xs font-medium text-green-700 dark:text-green-300 truncate">
                            {ctx.source_file || `Slot ${slot}`}
                          </div>
                          <div className="text-xs text-neutral-500 mt-1 line-clamp-2">
                            {ctx.content?.substring(0, 100)}...
                          </div>
                        </div>
                        <button
                          onClick={() => clearContext(slot)}
                          className="ml-2 p-1 text-neutral-400 hover:text-red-500 transition-colors"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    ) : (
                      <label className="flex flex-col items-center cursor-pointer">
                        <Plus className="w-6 h-6 text-neutral-400 mb-1" />
                        <span className="text-xs text-neutral-500">Slot {slot}</span>
                        <input
                          type="file"
                          className="hidden"
                          onChange={(e) => {
                            const file = e.target.files?.[0];
                            if (file) handleFileUpload(slot, file);
                          }}
                          accept=".pdf,.doc,.docx,.txt,.png,.jpg,.jpeg"
                        />
                      </label>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {/* Preview */}
          {preview && (
            <div className="bg-white dark:bg-neutral-800 rounded-xl border border-neutral-200 dark:border-neutral-700 p-5">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-sm font-semibold text-neutral-700 dark:text-neutral-300">
                  Preview
                </h3>
                <button
                  onClick={() => setPreview("")}
                  className="p-1 text-neutral-400 hover:text-neutral-600 transition-colors"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
              <div className="prose prose-sm dark:prose-invert max-w-none">
                <pre className="whitespace-pre-wrap text-xs bg-neutral-50 dark:bg-neutral-900 p-4 rounded-lg overflow-auto max-h-96">
                  {preview}
                </pre>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
