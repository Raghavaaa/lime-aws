"""
Page Stitcher Service for Property Opinion V2
----------------------------------------------
Handles multi-page document stitching with sliding window overlap.
Prevents semantic flow breakage across page boundaries.

Features:
- 200-word sliding window overlap between pages
- Legal clause continuity preservation
- Page boundary markers for reference
- Smart paragraph detection
- Sentence-aware splitting

Author: LegalIndia.ai
Version: 1.0.0
"""

import re
import logging
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class StitchedPage:
    """Represents a single page with overlap context"""
    page_number: int
    original_text: str
    overlap_before: str  # Text from previous page
    overlap_after: str   # Text that will be in next page
    stitched_text: str   # Final text with context
    word_count: int
    has_continuation: bool  # True if text continues from previous page

    def to_dict(self) -> Dict[str, Any]:
        return {
            "page_number": self.page_number,
            "word_count": self.word_count,
            "has_continuation": self.has_continuation,
            "overlap_before_words": len(self.overlap_before.split()) if self.overlap_before else 0,
            "overlap_after_words": len(self.overlap_after.split()) if self.overlap_after else 0
        }


@dataclass
class StitchingResult:
    """Result from page stitching operation"""
    stitched_text: str
    pages: List[StitchedPage]
    total_pages: int
    total_words: int
    overlap_strategy: str
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_pages": self.total_pages,
            "total_words": self.total_words,
            "overlap_strategy": self.overlap_strategy,
            "pages": [p.to_dict() for p in self.pages],
            "metadata": self.metadata
        }


class PageStitcher:
    """
    Stitches multi-page documents with overlapping context.

    Strategy:
    - Add 200 words overlap from previous page to each subsequent page
    - This ensures LLM sees continuous context across page boundaries
    - Legal clauses that span pages remain semantically intact
    """

    def __init__(self, overlap_words: int = 200, min_page_words: int = 50):
        """
        Args:
            overlap_words: Number of words to overlap between pages
            min_page_words: Minimum words to consider a page valid
        """
        self.overlap_words = overlap_words
        self.min_page_words = min_page_words

    def stitch_pages(self, pages_text: List[str]) -> StitchingResult:
        """
        Stitch multiple pages with overlapping context.

        Args:
            pages_text: List of OCR text from each page

        Returns:
            StitchingResult with stitched text and metadata
        """
        if not pages_text:
            return StitchingResult(
                stitched_text="",
                pages=[],
                total_pages=0,
                total_words=0,
                overlap_strategy="none"
            )

        # Filter empty/minimal pages
        valid_pages = [
            (i + 1, text) for i, text in enumerate(pages_text)
            if text and len(text.split()) >= self.min_page_words
        ]

        if not valid_pages:
            # Return whatever we have
            return StitchingResult(
                stitched_text="\n\n".join(pages_text),
                pages=[],
                total_pages=len(pages_text),
                total_words=sum(len(p.split()) for p in pages_text),
                overlap_strategy="fallback"
            )

        stitched_pages = []
        stitched_sections = []

        for idx, (page_num, page_text) in enumerate(valid_pages):
            # Get overlap from previous page
            if idx > 0:
                prev_text = valid_pages[idx - 1][1]
                overlap_before = self._get_trailing_words(prev_text, self.overlap_words)
                has_continuation = self._detect_continuation(prev_text, page_text)
            else:
                overlap_before = ""
                has_continuation = False

            # Get overlap for next page (what this page contributes)
            overlap_after = self._get_trailing_words(page_text, self.overlap_words)

            # Build stitched text for this page
            if idx == 0:
                stitched_text = page_text
            else:
                # Add continuation marker with overlap
                stitched_text = self._create_continuation_text(
                    overlap_before, page_text, page_num, has_continuation
                )

            stitched_pages.append(StitchedPage(
                page_number=page_num,
                original_text=page_text,
                overlap_before=overlap_before,
                overlap_after=overlap_after,
                stitched_text=stitched_text,
                word_count=len(page_text.split()),
                has_continuation=has_continuation
            ))

            stitched_sections.append(stitched_text)

        # Combine all stitched sections
        final_text = "\n\n".join(stitched_sections)
        total_words = sum(p.word_count for p in stitched_pages)

        return StitchingResult(
            stitched_text=final_text,
            pages=stitched_pages,
            total_pages=len(valid_pages),
            total_words=total_words,
            overlap_strategy=f"sliding_window_{self.overlap_words}",
            metadata={
                "original_pages": len(pages_text),
                "valid_pages": len(valid_pages),
                "overlap_words": self.overlap_words
            }
        )

    def _get_trailing_words(self, text: str, num_words: int) -> str:
        """Get last N words from text"""
        words = text.split()
        if len(words) <= num_words:
            return text
        return " ".join(words[-num_words:])

    def _get_leading_words(self, text: str, num_words: int) -> str:
        """Get first N words from text"""
        words = text.split()
        if len(words) <= num_words:
            return text
        return " ".join(words[:num_words])

    def _detect_continuation(self, prev_text: str, curr_text: str) -> bool:
        """
        Detect if current page is a continuation of previous page.

        Checks for:
        - Previous page ending mid-sentence
        - Current page starting with lowercase
        - Legal clause continuations
        """
        if not prev_text or not curr_text:
            return False

        prev_stripped = prev_text.strip()
        curr_stripped = curr_text.strip()

        # Check if previous page ends mid-sentence
        if prev_stripped and prev_stripped[-1] not in '.!?:;':
            return True

        # Check if current page starts with lowercase
        if curr_stripped and curr_stripped[0].islower():
            return True

        # Check for legal continuation patterns
        continuation_patterns = [
            r'^and\s+', r'^or\s+', r'^the\s+said\s+',
            r'^hereinafter\s+', r'^thereof\s+', r'^therein\s+',
            r'^which\s+', r'^that\s+', r'^being\s+',
            r'^situated\s+', r'^bounded\s+'
        ]

        for pattern in continuation_patterns:
            if re.match(pattern, curr_stripped, re.IGNORECASE):
                return True

        return False

    def _create_continuation_text(
        self,
        overlap: str,
        page_text: str,
        page_num: int,
        has_continuation: bool
    ) -> str:
        """Create page text with continuation context"""
        if has_continuation:
            marker = f"[...continuation from page {page_num - 1}...]"
        else:
            marker = f"[Page {page_num}]"

        if overlap:
            return f"{marker}\n{overlap}\n\n{page_text}"
        else:
            return f"{marker}\n{page_text}"

    def stitch_with_boundaries(
        self,
        pages_text: List[str],
        add_page_markers: bool = True
    ) -> str:
        """
        Simple stitching with page boundary markers.
        Alternative to overlap strategy for simpler documents.

        Args:
            pages_text: List of page texts
            add_page_markers: Whether to add [Page N] markers

        Returns:
            Combined text string
        """
        if not pages_text:
            return ""

        sections = []
        for i, text in enumerate(pages_text, 1):
            if not text or not text.strip():
                continue

            if add_page_markers:
                sections.append(f"[Page {i}]\n{text.strip()}")
            else:
                sections.append(text.strip())

        return "\n\n".join(sections)


class SmartParagraphDetector:
    """
    Detects paragraph boundaries for better text segmentation.
    Useful for identifying logical document sections.
    """

    # Legal document section headers
    SECTION_PATTERNS = [
        r"^schedule\s*$", r"^property\s+schedule\s*$",
        r"^boundaries?\s*$", r"^description\s*$",
        r"^recitals?\s*$", r"^whereas\s*$",
        r"^now\s+this\s+deed\s*", r"^in\s+witness\s+whereof",
        r"^consideration\s*$", r"^title\s*$",
        r"^encumbrance\s*$", r"^attestation\s*$"
    ]

    def detect_paragraphs(self, text: str) -> List[Dict[str, Any]]:
        """
        Detect logical paragraphs in document.

        Returns:
            List of paragraph dicts with text and type
        """
        # Split by double newlines first
        raw_paragraphs = re.split(r'\n\s*\n', text)

        paragraphs = []
        for para in raw_paragraphs:
            para = para.strip()
            if not para:
                continue

            para_type = self._classify_paragraph(para)
            paragraphs.append({
                "text": para,
                "type": para_type,
                "word_count": len(para.split()),
                "is_header": para_type in ["section_header", "clause_header"]
            })

        return paragraphs

    def _classify_paragraph(self, para: str) -> str:
        """Classify paragraph type"""
        para_lower = para.lower().strip()

        # Check for section headers
        for pattern in self.SECTION_PATTERNS:
            if re.match(pattern, para_lower, re.IGNORECASE):
                return "section_header"

        # Short text is likely a header
        if len(para.split()) < 5 and para.isupper():
            return "section_header"

        # Numbered clauses
        if re.match(r'^\d+[\.\)]\s+', para):
            return "numbered_clause"

        # Standard paragraph
        return "paragraph"


class DocumentAssembler:
    """
    Assembles complete document from multiple sources for LLM processing.
    Combines OCR text, tables, and anchors into structured prompt.
    """

    def __init__(self):
        self.stitcher = PageStitcher(overlap_words=200)
        self.paragraph_detector = SmartParagraphDetector()

    def assemble_for_llm(
        self,
        pages_text: List[str],
        tables_markdown: str = "",
        anchors_guidance: str = "",
        doc_classification: str = "",
        completeness_info: str = ""
    ) -> Dict[str, Any]:
        """
        Assemble complete document context for LLM.

        Args:
            pages_text: OCR text from each page
            tables_markdown: Extracted tables in markdown format
            anchors_guidance: Entity anchor guidance string
            doc_classification: Document type classification info
            completeness_info: Completeness scoring info

        Returns:
            Dict with assembled prompt sections
        """
        # Stitch pages
        stitching_result = self.stitcher.stitch_pages(pages_text)

        # Build sections
        sections = []

        # 1. Document Classification (if available)
        if doc_classification:
            sections.append(f"DOCUMENT ANALYSIS:\n{doc_classification}")

        # 2. Completeness Information (if available)
        if completeness_info:
            sections.append(f"DOCUMENT COMPLETENESS:\n{completeness_info}")

        # 3. Entity Anchors (Attention Guidance)
        if anchors_guidance:
            sections.append(f"ATTENTION GUIDANCE (Pay special attention to these values):\n{anchors_guidance}")

        # 4. Extracted Tables
        if tables_markdown:
            sections.append(f"EXTRACTED TABLES:\n{tables_markdown}")

        # 5. Full Document Text (CRITICAL - IQ Approach)
        sections.append(f"FULL DOCUMENT TEXT:\n{stitching_result.stitched_text}")

        # Combine sections
        assembled_text = "\n\n---\n\n".join(sections)

        return {
            "assembled_text": assembled_text,
            "sections": {
                "classification": bool(doc_classification),
                "completeness": bool(completeness_info),
                "anchors": bool(anchors_guidance),
                "tables": bool(tables_markdown),
                "full_text": True
            },
            "stitching": stitching_result.to_dict(),
            "total_chars": len(assembled_text),
            "total_words": len(assembled_text.split())
        }

    def truncate_if_needed(
        self,
        assembled: Dict[str, Any],
        max_chars: int = 55000
    ) -> Dict[str, Any]:
        """
        Truncate assembled text if it exceeds limit.
        Preserves structure while reducing size.

        Args:
            assembled: Result from assemble_for_llm
            max_chars: Maximum character limit

        Returns:
            Potentially truncated assembled dict
        """
        text = assembled["assembled_text"]

        if len(text) <= max_chars:
            return assembled

        # Need to truncate - preserve structure
        # Priority: anchors > tables > full_text (truncate)

        # Split by sections
        sections = text.split("\n\n---\n\n")

        # Calculate how much to keep from full text
        non_text_length = sum(
            len(s) for s in sections[:-1]
        ) + (len(sections) - 1) * len("\n\n---\n\n")

        remaining_chars = max_chars - non_text_length - 200  # Buffer

        if remaining_chars < 1000:
            # Not enough room, truncate more aggressively
            remaining_chars = max_chars // 2

        # Truncate full text section (last section)
        full_text_section = sections[-1]
        if len(full_text_section) > remaining_chars:
            # Keep beginning and end
            keep_start = remaining_chars * 2 // 3
            keep_end = remaining_chars // 3

            truncated_text = (
                full_text_section[:keep_start] +
                "\n\n[... content truncated for length ...]\n\n" +
                full_text_section[-keep_end:]
            )
            sections[-1] = truncated_text

        new_text = "\n\n---\n\n".join(sections)

        return {
            **assembled,
            "assembled_text": new_text,
            "total_chars": len(new_text),
            "total_words": len(new_text.split()),
            "truncated": True,
            "original_chars": assembled["total_chars"]
        }


# Singleton instances
_stitcher = None
_assembler = None


def get_page_stitcher() -> PageStitcher:
    """Get or create singleton stitcher"""
    global _stitcher
    if _stitcher is None:
        _stitcher = PageStitcher()
    return _stitcher


def get_document_assembler() -> DocumentAssembler:
    """Get or create singleton assembler"""
    global _assembler
    if _assembler is None:
        _assembler = DocumentAssembler()
    return _assembler


# Convenience functions
def stitch_pages(pages: List[str], overlap_words: int = 200) -> str:
    """Quick page stitching"""
    stitcher = PageStitcher(overlap_words=overlap_words)
    result = stitcher.stitch_pages(pages)
    return result.stitched_text


def assemble_document_for_llm(
    pages_text: List[str],
    tables_markdown: str = "",
    anchors_guidance: str = "",
    doc_classification: str = "",
    completeness_info: str = "",
    max_chars: int = 55000
) -> str:
    """
    Convenience function to assemble and optionally truncate document for LLM.

    Args:
        pages_text: List of page texts
        tables_markdown: Extracted tables
        anchors_guidance: Entity anchor guidance
        doc_classification: Document classification info
        completeness_info: Completeness scoring
        max_chars: Maximum characters for output

    Returns:
        Assembled text ready for LLM prompt
    """
    assembler = get_document_assembler()

    assembled = assembler.assemble_for_llm(
        pages_text=pages_text,
        tables_markdown=tables_markdown,
        anchors_guidance=anchors_guidance,
        doc_classification=doc_classification,
        completeness_info=completeness_info
    )

    if max_chars > 0:
        assembled = assembler.truncate_if_needed(assembled, max_chars)

    return assembled["assembled_text"]
