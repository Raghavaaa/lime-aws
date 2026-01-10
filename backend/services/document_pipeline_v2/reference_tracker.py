"""
Reference Tracker - Track source references for lawyer verification
Provides citations, page references, and confidence scores for all extracted data
"""

import logging
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime
import json

logger = logging.getLogger(__name__)


@dataclass
class SourceReference:
    """A reference to a source location in a document."""
    document_id: str
    page: int
    bbox: Optional[Tuple[float, float, float, float]] = None  # x1, y1, x2, y2
    text_snippet: str = ""
    confidence: float = 1.0
    ocr_provider: str = ""


@dataclass
class ExtractedField:
    """An extracted field with its source references."""
    field_name: str
    value: Any
    references: List[SourceReference] = field(default_factory=list)
    confidence: float = 1.0
    needs_review: bool = False
    review_reason: str = ""


class ReferenceTracker:
    """
    Track source references for all extracted information.

    Provides:
    - Page-level citations
    - Bounding box references for UI highlighting
    - Confidence scores
    - Review flags for low-confidence extractions
    """

    def __init__(self, document_id: str):
        self.document_id = document_id
        self.fields: Dict[str, ExtractedField] = {}
        self.created_at = datetime.utcnow()
        self.page_count = 0

    def add_field(
        self,
        field_name: str,
        value: Any,
        page: int,
        bbox: Optional[Tuple[float, float, float, float]] = None,
        text_snippet: str = "",
        confidence: float = 1.0,
        ocr_provider: str = ""
    ):
        """
        Add an extracted field with its source reference.

        Args:
            field_name: Name of the field (e.g., "seller_name", "sale_amount")
            value: Extracted value
            page: Page number where found
            bbox: Bounding box coordinates [x1, y1, x2, y2]
            text_snippet: Original text snippet from document
            confidence: OCR/extraction confidence (0-1)
            ocr_provider: Which OCR was used
        """
        reference = SourceReference(
            document_id=self.document_id,
            page=page,
            bbox=bbox,
            text_snippet=text_snippet[:200] if text_snippet else "",
            confidence=confidence,
            ocr_provider=ocr_provider
        )

        if field_name in self.fields:
            # Add additional reference to existing field
            self.fields[field_name].references.append(reference)
            # Update confidence (average)
            refs = self.fields[field_name].references
            self.fields[field_name].confidence = sum(r.confidence for r in refs) / len(refs)
        else:
            # Create new field
            needs_review = confidence < 0.8
            review_reason = "Low OCR confidence" if needs_review else ""

            self.fields[field_name] = ExtractedField(
                field_name=field_name,
                value=value,
                references=[reference],
                confidence=confidence,
                needs_review=needs_review,
                review_reason=review_reason
            )

        self.page_count = max(self.page_count, page)

    def add_fields_batch(self, extractions: List[Dict]):
        """
        Add multiple fields at once.

        Args:
            extractions: List of dicts with keys:
                - field_name, value, page, bbox, text_snippet, confidence
        """
        for extraction in extractions:
            self.add_field(
                field_name=extraction.get("field_name", "unknown"),
                value=extraction.get("value"),
                page=extraction.get("page", 1),
                bbox=extraction.get("bbox"),
                text_snippet=extraction.get("text_snippet", ""),
                confidence=extraction.get("confidence", 1.0),
                ocr_provider=extraction.get("ocr_provider", "")
            )

    def get_citation(self, field_name: str) -> str:
        """
        Get citation string for a field.

        Returns:
            Citation like "[Page 2, Document: DOC123]"
        """
        if field_name not in self.fields:
            return "[Source not found]"

        field = self.fields[field_name]
        if not field.references:
            return "[No reference]"

        # Use first reference for primary citation
        ref = field.references[0]
        pages = sorted(set(r.page for r in field.references))

        if len(pages) == 1:
            return f"[Page {pages[0]}]"
        else:
            return f"[Pages {', '.join(map(str, pages))}]"

    def get_detailed_citation(self, field_name: str) -> Dict:
        """Get detailed citation with all references."""
        if field_name not in self.fields:
            return {"error": "Field not found"}

        field = self.fields[field_name]
        return {
            "field": field_name,
            "value": field.value,
            "confidence": field.confidence,
            "needs_review": field.needs_review,
            "review_reason": field.review_reason,
            "references": [
                {
                    "document_id": ref.document_id,
                    "page": ref.page,
                    "bbox": ref.bbox,
                    "text_snippet": ref.text_snippet,
                    "confidence": ref.confidence,
                    "ocr_provider": ref.ocr_provider
                }
                for ref in field.references
            ]
        }

    def flag_for_review(self, field_name: str, reason: str):
        """Flag a field for lawyer review."""
        if field_name in self.fields:
            self.fields[field_name].needs_review = True
            self.fields[field_name].review_reason = reason

    def get_fields_by_page(self, page: int) -> List[Dict]:
        """Get all fields extracted from a specific page."""
        result = []
        for field_name, field in self.fields.items():
            for ref in field.references:
                if ref.page == page:
                    result.append({
                        "field": field_name,
                        "value": field.value,
                        "bbox": ref.bbox,
                        "confidence": ref.confidence
                    })
        return result

    def get_review_items(self) -> List[Dict]:
        """Get all fields that need review."""
        return [
            {
                "field": name,
                "value": field.value,
                "confidence": field.confidence,
                "reason": field.review_reason,
                "pages": [r.page for r in field.references]
            }
            for name, field in self.fields.items()
            if field.needs_review
        ]

    def get_summary(self) -> Dict:
        """Get summary of all tracked references."""
        total_fields = len(self.fields)
        review_needed = sum(1 for f in self.fields.values() if f.needs_review)
        avg_confidence = sum(f.confidence for f in self.fields.values()) / max(total_fields, 1)

        return {
            "document_id": self.document_id,
            "page_count": self.page_count,
            "total_fields_extracted": total_fields,
            "fields_needing_review": review_needed,
            "average_confidence": round(avg_confidence, 2),
            "extraction_timestamp": self.created_at.isoformat(),
            "fields_by_confidence": {
                "high": sum(1 for f in self.fields.values() if f.confidence >= 0.9),
                "medium": sum(1 for f in self.fields.values() if 0.7 <= f.confidence < 0.9),
                "low": sum(1 for f in self.fields.values() if f.confidence < 0.7)
            }
        }

    def generate_report(self) -> Dict:
        """
        Generate full reference report for lawyer.

        Includes:
        - Summary statistics
        - All fields with citations
        - Review items
        - Page-by-page breakdown
        """
        report = {
            "summary": self.get_summary(),
            "review_required": self.get_review_items(),
            "all_extractions": {},
            "by_page": {}
        }

        # All extractions with citations
        for field_name, field in self.fields.items():
            report["all_extractions"][field_name] = {
                "value": field.value,
                "citation": self.get_citation(field_name),
                "confidence": field.confidence,
                "needs_review": field.needs_review
            }

        # Page-by-page breakdown
        for page in range(1, self.page_count + 1):
            report["by_page"][page] = self.get_fields_by_page(page)

        return report

    def to_json(self) -> str:
        """Serialize tracker to JSON."""
        data = {
            "document_id": self.document_id,
            "created_at": self.created_at.isoformat(),
            "page_count": self.page_count,
            "fields": {}
        }

        for name, field in self.fields.items():
            data["fields"][name] = {
                "value": field.value,
                "confidence": field.confidence,
                "needs_review": field.needs_review,
                "review_reason": field.review_reason,
                "references": [
                    {
                        "page": ref.page,
                        "bbox": ref.bbox,
                        "text_snippet": ref.text_snippet,
                        "confidence": ref.confidence
                    }
                    for ref in field.references
                ]
            }

        return json.dumps(data, indent=2, default=str)

    @classmethod
    def from_json(cls, json_str: str) -> "ReferenceTracker":
        """Deserialize tracker from JSON."""
        data = json.loads(json_str)
        tracker = cls(data["document_id"])
        tracker.page_count = data.get("page_count", 0)

        for field_name, field_data in data.get("fields", {}).items():
            for ref_data in field_data.get("references", []):
                tracker.add_field(
                    field_name=field_name,
                    value=field_data["value"],
                    page=ref_data["page"],
                    bbox=tuple(ref_data["bbox"]) if ref_data.get("bbox") else None,
                    text_snippet=ref_data.get("text_snippet", ""),
                    confidence=ref_data.get("confidence", 1.0)
                )

            if field_data.get("needs_review"):
                tracker.flag_for_review(field_name, field_data.get("review_reason", ""))

        return tracker


def format_opinion_with_references(
    opinion_text: str,
    tracker: ReferenceTracker
) -> str:
    """
    Format an opinion with inline references.

    Adds citation markers like [Page 2] after key statements.
    """
    # This is a simple implementation
    # A more sophisticated version would use NLP to identify claims

    lines = opinion_text.split("\n")
    formatted_lines = []

    for line in lines:
        # Check if line mentions any tracked field
        for field_name, field in tracker.fields.items():
            if str(field.value) in line:
                citation = tracker.get_citation(field_name)
                if citation not in line:
                    line = f"{line} {citation}"
                break

        formatted_lines.append(line)

    return "\n".join(formatted_lines)
