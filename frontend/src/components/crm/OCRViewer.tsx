"use client";

import { useState } from "react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { FileText, Copy, CheckCircle } from "lucide-react";
import { apiBase, getAuthHeadersAsync } from "@/lib/config";

interface OCRViewerProps {
  fileId?: string;
  draftId?: string;
}

export default function OCRViewer({ fileId, draftId }: OCRViewerProps) {
  const [ocrData, setOcrData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);

  async function loadOCR() {
    setLoading(true);
    try {
      const url = fileId 
        ? `${apiBase}/api/ocr/text/${fileId}`
        : `${apiBase}/api/ocr/text/opinion/${draftId}`;
      
      const response = await fetch(url, {
        headers: await getAuthHeadersAsync()
      });

      if (response.ok) {
        const data = await response.json();
        setOcrData(data);
      } else {
        console.error("Failed to load OCR text");
      }
    } catch (error) {
      console.error("Error loading OCR:", error);
    } finally {
      setLoading(false);
    }
  }

  function copyToClipboard() {
    const text = ocrData?.ocr_text || ocrData?.combined_text || "";
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  if (!ocrData && !loading) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <FileText className="w-5 h-5" />
            OCR Text
          </CardTitle>
          <CardDescription>View extracted text from documents</CardDescription>
        </CardHeader>
        <CardContent>
          <Button onClick={loadOCR} disabled={loading}>
            Load OCR Text
          </Button>
        </CardContent>
      </Card>
    );
  }

  if (loading) {
    return (
      <Card>
        <CardContent className="py-12 text-center">
          <div className="inline-block animate-spin rounded-full h-8 w-8 border-b-2 border-neutral-800 dark:border-neutral-200"></div>
          <p className="mt-4 text-muted-foreground">Loading OCR text...</p>
        </CardContent>
      </Card>
    );
  }

  const text = ocrData?.ocr_text || ocrData?.combined_text || "";
  const charCount = ocrData?.char_count || ocrData?.total_chars || 0;
  const wordCount = ocrData?.word_count || ocrData?.total_words || 0;

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between">
          <div>
            <CardTitle className="flex items-center gap-2">
              <FileText className="w-5 h-5" />
              OCR Extracted Text
            </CardTitle>
            <CardDescription>
              {charCount.toLocaleString()} characters, {wordCount.toLocaleString()} words
              {ocrData?.file_count && ` from ${ocrData.file_count} file(s)`}
            </CardDescription>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={copyToClipboard}
            className="gap-2"
          >
            {copied ? (
              <>
                <CheckCircle className="w-4 h-4" />
                Copied!
              </>
            ) : (
              <>
                <Copy className="w-4 h-4" />
                Copy Text
              </>
            )}
          </Button>
        </div>
      </CardHeader>
      <CardContent>
        <div className="space-y-4">
          {ocrData?.files && (
            <div className="flex flex-wrap gap-2">
              {ocrData.files.map((file: any, idx: number) => (
                <div
                  key={idx}
                  className="px-3 py-1 bg-neutral-100 dark:bg-neutral-800 rounded-full text-xs"
                >
                  {file.filename} ({file.char_count.toLocaleString()} chars)
                </div>
              ))}
            </div>
          )}
          
          <div className="p-4 bg-muted rounded-lg max-h-[500px] overflow-y-auto">
            <pre className="whitespace-pre-wrap text-sm font-mono">
              {text}
            </pre>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}


