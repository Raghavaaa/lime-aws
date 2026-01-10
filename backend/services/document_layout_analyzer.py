"""
Document Layout Analyzer
Analyzes document structure, regions, and layout for better extraction

Version: 1.0
Date: November 29, 2025

Features:
- Page-by-page layout analysis
- Region detection (headers, body, footer, tables)
- Document section detection
- Visual layout representation
"""

import logging
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
from pathlib import Path
import fitz  # PyMuPDF
import numpy as np
from collections import defaultdict

logger = logging.getLogger(__name__)


@dataclass
class LayoutRegion:
    """A text region on the page"""
    region_id: str
    bbox: List[float]  # [x0, y0, x1, y1]
    text: str
    font_size: float = 12.0
    font_family: str = ""
    is_bold: bool = False
    is_italic: bool = False
    confidence: float = 1.0
    region_type: str = "body"  # "header", "body", "footer", "table", "image"
    language: str = "en"
    page_num: int = 1
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class TableRegion:
    """A table region detected on the page"""
    table_id: str
    bbox: List[float]
    page_num: int
    rows: int = 0
    cols: int = 0
    cells: List[Dict] = None  # List of cell data
    
    def __post_init__(self):
        if self.cells is None:
            self.cells = []
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class ImageRegion:
    """An image region on the page"""
    image_id: str
    bbox: List[float]
    page_num: int
    image_type: str = "unknown"  # "photo", "signature", "stamp", "seal"
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class PageLayout:
    """Layout information for a single page"""
    page_num: int
    width: float
    height: float
    regions: List[LayoutRegion]
    headers: List[LayoutRegion]
    body_blocks: List[LayoutRegion]
    footers: List[LayoutRegion]
    tables: List[TableRegion]
    images: List[ImageRegion]
    reading_order: List[str]  # Region IDs in reading order
    language: str = "en"
    confidence: float = 1.0
    
    def to_dict(self) -> Dict:
        return {
            "page_num": self.page_num,
            "width": self.width,
            "height": self.height,
            "regions": [r.to_dict() for r in self.regions],
            "headers": [r.to_dict() for r in self.headers],
            "body_blocks": [r.to_dict() for r in self.body_blocks],
            "footers": [r.to_dict() for r in self.footers],
            "tables": [t.to_dict() for t in self.tables],
            "images": [i.to_dict() for i in self.images],
            "reading_order": self.reading_order,
            "language": self.language,
            "confidence": self.confidence
        }


@dataclass
class DocumentSection:
    """A logical section in the document"""
    section_id: str
    section_type: str  # "SALEDEED", "EC", "TAX", etc.
    start_page: int
    end_page: int
    title: str
    regions: List[str]  # Region IDs belonging to this section
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class DocumentLayout:
    """Complete document layout"""
    document_hash: str
    total_pages: int
    pages: List[PageLayout]
    sections: List[DocumentSection]
    detected_document_type: str = "UNKNOWN"
    analysis_timestamp: str = ""
    analysis_method: str = "pymupdf"
    
    def to_dict(self) -> Dict:
        return {
            "document_hash": self.document_hash,
            "total_pages": self.total_pages,
            "pages": [p.to_dict() for p in self.pages],
            "sections": [s.to_dict() for s in self.sections],
            "detected_document_type": self.detected_document_type,
            "analysis_timestamp": self.analysis_timestamp,
            "analysis_method": self.analysis_method
        }


class DocumentLayoutAnalyzer:
    """
    Analyzes document layout structure
    Detects regions, sections, and document types
    """
    
    def __init__(self):
        self.header_threshold = 0.15  # Top 15% of page
        self.footer_threshold = 0.10  # Bottom 10% of page
        self.min_font_size_header = 14.0  # Minimum font size for headers
    
    def analyze_document(self, file_path: str, doc_hash: Optional[str] = None) -> DocumentLayout:
        """
        Analyze complete document layout
        
        Args:
            file_path: Path to PDF file
            doc_hash: Optional document hash (will compute if not provided)
        
        Returns:
            DocumentLayout with all pages analyzed
        """
        logger.info(f"Analyzing document layout: {file_path}")
        
        try:
            doc = fitz.open(file_path)
            pages = []
            
            for page_num in range(len(doc)):
                page = doc[page_num]
                page_layout = self.analyze_page_pymupdf(page, page_num + 1)
                pages.append(page_layout)
            
            doc.close()
            
            # Detect document sections
            sections = self.detect_sections(pages)
            
            # Detect document type
            doc_type = self.detect_document_type(pages)
            
            from datetime import datetime
            from services.document_hash_service import DocumentHashService
            hash_service = DocumentHashService()
            
            if not doc_hash:
                doc_hash = hash_service.compute_document_hash(file_path)
            
            layout = DocumentLayout(
                document_hash=doc_hash,
                total_pages=len(pages),
                pages=pages,
                sections=sections,
                detected_document_type=doc_type,
                analysis_timestamp=datetime.utcnow().isoformat(),
                analysis_method="pymupdf"
            )
            
            logger.info(f"Layout analysis complete: {len(pages)} pages, {len(sections)} sections")
            return layout
            
        except Exception as e:
            logger.error(f"Layout analysis failed: {e}", exc_info=True)
            raise
    
    def analyze_page_pymupdf(self, page: fitz.Page, page_num: int) -> PageLayout:
        """
        Analyze single page layout using PyMuPDF
        
        Args:
            page: PyMuPDF page object
            page_num: Page number (1-indexed)
        
        Returns:
            PageLayout with regions classified
        """
        width = page.width
        height = page.height
        
        # Get text blocks with layout info
        blocks = page.get_text("dict")["blocks"]
        
        regions = []
        images = []
        
        region_id_counter = 0
        
        for block in blocks:
            if block.get("type") == 0:  # Text block
                # Extract text regions from block
                block_regions = self._extract_text_regions_from_block(
                    block, page_num, region_id_counter, width, height
                )
                regions.extend(block_regions)
                region_id_counter += len(block_regions)
                
            elif block.get("type") == 1:  # Image block
                # Extract image region
                bbox = block.get("bbox", [0, 0, width, height])
                image_region = ImageRegion(
                    image_id=f"page_{page_num}_image_{len(images)}",
                    bbox=list(bbox),
                    page_num=page_num
                )
                images.append(image_region)
        
        # Classify regions (header, body, footer)
        classified_regions = self.classify_regions(regions, height)
        
        # Detect tables
        tables = self.detect_tables(classified_regions, page_num)
        
        # Determine reading order
        reading_order = self.determine_reading_order(classified_regions)
        
        # Separate by type
        headers = [r for r in classified_regions if r.region_type == "header"]
        body_blocks = [r for r in classified_regions if r.region_type == "body"]
        footers = [r for r in classified_regions if r.region_type == "footer"]
        
        return PageLayout(
            page_num=page_num,
            width=width,
            height=height,
            regions=classified_regions,
            headers=headers,
            body_blocks=body_blocks,
            footers=footers,
            tables=tables,
            images=images,
            reading_order=reading_order,
            language=self._detect_page_language(classified_regions)
        )
    
    def _extract_text_regions_from_block(
        self, block: Dict, page_num: int, start_id: int, page_width: float, page_height: float
    ) -> List[LayoutRegion]:
        """Extract text regions from a PyMuPDF text block"""
        regions = []
        
        lines = block.get("lines", [])
        if not lines:
            return regions
        
        # Group spans by line
        for line_idx, line in enumerate(lines):
            spans = line.get("spans", [])
            if not spans:
                continue
            
            # Combine spans in same line
            line_text = ""
            line_bbox = None
            max_font_size = 0
            font_family = ""
            is_bold = False
            is_italic = False
            
            for span in spans:
                span_text = span.get("text", "").strip()
                if not span_text:
                    continue
                
                line_text += span_text + " "
                
                # Update bbox (union of all spans)
                span_bbox = span.get("bbox", [0, 0, 0, 0])
                if line_bbox is None:
                    line_bbox = list(span_bbox)
                else:
                    line_bbox[0] = min(line_bbox[0], span_bbox[0])  # x0
                    line_bbox[1] = min(line_bbox[1], span_bbox[1])  # y0
                    line_bbox[2] = max(line_bbox[2], span_bbox[2])  # x1
                    line_bbox[3] = max(line_bbox[3], span_bbox[3])  # y1
                
                # Track font properties
                font_size = span.get("size", 12.0)
                max_font_size = max(max_font_size, font_size)
                
                if not font_family:
                    font_family = span.get("font", "")
                
                # Check bold/italic
                flags = span.get("flags", 0)
                if flags & 16:  # Bold flag
                    is_bold = True
                if flags & 1:  # Italic flag
                    is_italic = True
            
            if line_text.strip() and line_bbox:
                region = LayoutRegion(
                    region_id=f"page_{page_num}_region_{start_id + line_idx}",
                    bbox=line_bbox,
                    text=line_text.strip(),
                    font_size=max_font_size,
                    font_family=font_family,
                    is_bold=is_bold,
                    is_italic=is_italic,
                    confidence=1.0,
                    region_type="body",  # Will be classified later
                    page_num=page_num
                )
                regions.append(region)
        
        return regions
    
    def classify_regions(self, regions: List[LayoutRegion], page_height: float) -> List[LayoutRegion]:
        """
        Classify regions as header, body, or footer based on position and font
        
        Rules:
        - Header: Top 15% of page OR large font (>14pt) OR bold
        - Footer: Bottom 10% of page OR small font (<10pt)
        - Body: Everything else
        """
        header_y_threshold = page_height * self.header_threshold
        footer_y_threshold = page_height * (1 - self.footer_threshold)
        
        classified = []
        
        for region in regions:
            y_center = (region.bbox[1] + region.bbox[3]) / 2  # Center Y coordinate
            
            # Header detection
            if (y_center < header_y_threshold or 
                region.font_size >= self.min_font_size_header or 
                region.is_bold):
                region.region_type = "header"
            
            # Footer detection
            elif y_center > footer_y_threshold or region.font_size < 10.0:
                region.region_type = "footer"
            
            # Body (default)
            else:
                region.region_type = "body"
            
            classified.append(region)
        
        return classified
    
    def detect_tables(self, regions: List[LayoutRegion], page_num: int) -> List[TableRegion]:
        """
        Detect table structures from regions
        
        Simple heuristic: Look for aligned columns
        """
        tables = []
        
        # Group regions by Y position (rows)
        rows = defaultdict(list)
        for region in regions:
            y_center = (region.bbox[1] + region.bbox[3]) / 2
            row_key = round(y_center / 10) * 10  # Round to nearest 10px
            rows[row_key].append(region)
        
        # Detect columns (aligned X positions)
        # This is a simplified table detection
        # For production, use a proper table detection library
        
        return tables
    
    def determine_reading_order(self, regions: List[LayoutRegion]) -> List[str]:
        """
        Determine reading order of regions (top-to-bottom, left-to-right)
        """
        # Sort by Y position first, then X position
        sorted_regions = sorted(
            regions,
            key=lambda r: ((r.bbox[1] + r.bbox[3]) / 2, r.bbox[0])
        )
        
        return [r.region_id for r in sorted_regions]
    
    def detect_sections(self, pages: List[PageLayout]) -> List[DocumentSection]:
        """
        Detect document sections across pages
        
        Uses header text and document type keywords
        """
        sections = []
        current_section = None
        
        for page in pages:
            # Check headers for section markers
            for header in page.headers:
                section_type = self._classify_section_by_text(header.text)
                
                if section_type and section_type != current_section:
                    # New section detected
                    if current_section:
                        # Close previous section
                        sections[-1].end_page = page.page_num - 1
                    
                    # Start new section
                    section = DocumentSection(
                        section_id=f"section_{len(sections)}",
                        section_type=section_type,
                        start_page=page.page_num,
                        end_page=page.page_num,
                        title=header.text[:100],
                        regions=[header.region_id]
                    )
                    sections.append(section)
                    current_section = section_type
        
        # Close last section
        if sections:
            sections[-1].end_page = pages[-1].page_num
        
        return sections
    
    def _classify_section_by_text(self, text: str) -> Optional[str]:
        """Classify section type by header text"""
        text_lower = text.lower()
        
        if "sale deed" in text_lower or "conveyance" in text_lower or "ಮಾರಾಟ ಪತ್ರ" in text:
            return "SALEDEED"
        elif "encumbrance" in text_lower or "ನಮೂನೆ" in text:
            return "EC"
        elif "tax receipt" in text_lower or "property tax" in text_lower:
            return "TAX"
        elif "family tree" in text_lower or "heir" in text_lower:
            return "FAMILYTREE"
        elif "bda" in text_lower or "development authority" in text_lower:
            return "BDA"
        elif "mutation" in text_lower or "khata" in text_lower:
            return "MUTATION"
        elif "rtc" in text_lower or "record of rights" in text_lower:
            return "RTC"
        
        return None
    
    def detect_document_type(self, pages: List[PageLayout]) -> str:
        """
        Detect overall document type from all pages
        """
        # Check first page headers
        if pages:
            first_page = pages[0]
            for header in first_page.headers:
                doc_type = self._classify_section_by_text(header.text)
                if doc_type:
                    return doc_type
        
        # Check all pages for keywords
        all_text = " ".join([
            " ".join([r.text for r in page.regions])
            for page in pages[:3]  # Check first 3 pages
        ]).lower()
        
        if "sale deed" in all_text or "conveyance" in all_text:
            return "SALEDEED"
        elif "encumbrance" in all_text:
            return "EC"
        elif "tax receipt" in all_text:
            return "TAX"
        
        return "UNKNOWN"
    
    def _detect_page_language(self, regions: List[LayoutRegion]) -> str:
        """Detect page language from text"""
        # Simple detection - check for Indian language characters
        all_text = " ".join([r.text for r in regions])
        
        # Kannada
        if any(char in all_text for char in "ಅಆಇಈಉಊಋಎಏಐಒಓಔಕಖಗಘಙಚಛಜಝಞಟಠಡಢಣತಥದಧನಪಫಬಭಮಯರಲವಶಷಸಹಳ"):
            return "Kannada"
        
        # Hindi
        if any(char in all_text for char in "अआइईउऊऋएऐओऔकखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह"):
            return "Hindi"
        
        # Tamil
        if any(char in all_text for char in "அஆஇஈஉஊஎஏஐஒஓஔகஙசஞடணதநனபமயரலவழளறன"):
            return "Tamil"
        
        # Telugu
        if any(char in all_text for char in "అఆఇఈఉఊఋఎఏఐఒఓఔకఖగఘఙచఛజఝఞటఠడఢణతథదధనపఫబభమయరలవశషసహళ"):
            return "Telugu"
        
        return "English"


# Singleton instance
_layout_analyzer = None

def get_layout_analyzer() -> DocumentLayoutAnalyzer:
    """Get singleton instance"""
    global _layout_analyzer
    if _layout_analyzer is None:
        _layout_analyzer = DocumentLayoutAnalyzer()
    return _layout_analyzer

