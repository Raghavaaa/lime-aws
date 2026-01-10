"""
Table Extractor - Extract tables from property documents
Handles: schedules, property details, payment tables
"""

import logging
from typing import List, Dict, Any, Optional, Union
from pathlib import Path
from dataclasses import dataclass
import tempfile
import os

logger = logging.getLogger(__name__)


@dataclass
class ExtractedTable:
    """A table extracted from a document."""
    page: int
    table_index: int
    headers: List[str]
    rows: List[List[str]]
    bbox: Optional[tuple] = None
    confidence: float = 1.0
    table_type: str = "unknown"  # schedule, payment, boundary, etc.


class TableExtractor:
    """
    Extract tables from property documents.

    Uses multiple backends:
    1. Camelot (PDF tables)
    2. img2table (image tables)
    3. Custom extraction for property schedules
    """

    def __init__(self):
        self.camelot_available = self._check_camelot()
        self.img2table_available = self._check_img2table()

    def _check_camelot(self) -> bool:
        """Check if Camelot is available."""
        try:
            import camelot
            return True
        except ImportError:
            logger.warning("Camelot not installed. Install with: pip install camelot-py[cv]")
            return False

    def _check_img2table(self) -> bool:
        """Check if img2table is available."""
        try:
            from img2table.document import Image as Img2TableImage
            return True
        except ImportError:
            logger.warning("img2table not installed. Install with: pip install img2table")
            return False

    def extract_from_pdf(
        self,
        pdf_path: Union[str, Path],
        pages: str = "all"
    ) -> List[ExtractedTable]:
        """
        Extract tables from PDF using Camelot.

        Args:
            pdf_path: Path to PDF file
            pages: Pages to extract from (e.g., "1,2,3" or "all")

        Returns:
            List of ExtractedTable objects
        """
        if not self.camelot_available:
            logger.warning("Camelot not available, skipping PDF table extraction")
            return []

        import camelot

        tables = []

        try:
            # Try lattice method first (for bordered tables)
            camelot_tables = camelot.read_pdf(
                str(pdf_path),
                pages=pages,
                flavor="lattice"
            )

            for i, table in enumerate(camelot_tables):
                extracted = self._camelot_to_extracted(table, i)
                if extracted:
                    tables.append(extracted)

            # If no tables found, try stream method (borderless tables)
            if not tables:
                camelot_tables = camelot.read_pdf(
                    str(pdf_path),
                    pages=pages,
                    flavor="stream"
                )

                for i, table in enumerate(camelot_tables):
                    extracted = self._camelot_to_extracted(table, i)
                    if extracted:
                        tables.append(extracted)

        except Exception as e:
            logger.error(f"Camelot extraction failed: {e}")

        return tables

    def extract_from_image(
        self,
        image_path: Union[str, Path],
        page: int = 1
    ) -> List[ExtractedTable]:
        """
        Extract tables from image using img2table.

        Args:
            image_path: Path to image file
            page: Page number for reference

        Returns:
            List of ExtractedTable objects
        """
        if not self.img2table_available:
            logger.warning("img2table not available, skipping image table extraction")
            return []

        from img2table.document import Image as Img2TableImage
        from img2table.ocr import TesseractOCR

        tables = []

        try:
            # Initialize OCR
            ocr = TesseractOCR(lang="eng+hin")

            # Load image
            doc = Img2TableImage(str(image_path))

            # Extract tables
            extracted_tables = doc.extract_tables(ocr=ocr)

            for i, table in enumerate(extracted_tables):
                if table.df is not None and not table.df.empty:
                    df = table.df

                    # Convert to our format
                    headers = [str(col) for col in df.columns.tolist()]
                    rows = df.values.tolist()

                    extracted = ExtractedTable(
                        page=page,
                        table_index=i,
                        headers=headers,
                        rows=[[str(cell) for cell in row] for row in rows],
                        bbox=table.bbox if hasattr(table, 'bbox') else None,
                        confidence=0.9,
                        table_type=self._classify_table(headers, rows)
                    )
                    tables.append(extracted)

        except Exception as e:
            logger.error(f"img2table extraction failed: {e}")

        return tables

    def _camelot_to_extracted(self, camelot_table, index: int) -> Optional[ExtractedTable]:
        """Convert Camelot table to ExtractedTable."""
        try:
            df = camelot_table.df

            if df.empty:
                return None

            # First row as headers
            headers = [str(cell) for cell in df.iloc[0].tolist()]
            rows = [[str(cell) for cell in row] for row in df.iloc[1:].values.tolist()]

            # Skip if too few cells
            if len(headers) < 2 or len(rows) < 1:
                return None

            return ExtractedTable(
                page=camelot_table.page,
                table_index=index,
                headers=headers,
                rows=rows,
                confidence=camelot_table.accuracy / 100.0 if hasattr(camelot_table, 'accuracy') else 0.8,
                table_type=self._classify_table(headers, rows)
            )
        except Exception as e:
            logger.warning(f"Failed to convert Camelot table: {e}")
            return None

    def _classify_table(self, headers: List[str], rows: List[List[str]]) -> str:
        """Classify table type based on content."""
        header_text = " ".join(headers).lower()
        all_text = header_text + " " + " ".join(" ".join(row) for row in rows[:3]).lower()

        # Property schedule
        if any(word in all_text for word in ["schedule", "property", "survey", "plot", "khasra"]):
            return "property_schedule"

        # Boundary table
        if any(word in all_text for word in ["north", "south", "east", "west", "boundary"]):
            return "boundary"

        # Payment/consideration table
        if any(word in all_text for word in ["amount", "payment", "consideration", "stamp", "fee", "rupees", "rs"]):
            return "payment"

        # Party details
        if any(word in all_text for word in ["name", "father", "address", "age", "witness"]):
            return "party_details"

        return "unknown"

    def extract_property_schedule(self, text: str) -> Dict[str, Any]:
        """
        Extract property schedule information from text.

        Looks for common property document patterns.
        """
        import re

        schedule = {
            "survey_number": None,
            "plot_number": None,
            "khasra_number": None,
            "area": None,
            "boundaries": {
                "north": None,
                "south": None,
                "east": None,
                "west": None
            },
            "village": None,
            "taluka": None,
            "district": None
        }

        # Survey/Plot number patterns
        survey_patterns = [
            r"(?:survey|s\.?\s*no\.?|sr\.?\s*no\.?)\s*[:\-]?\s*(\d+[\/\-]?\d*)",
            r"(?:plot|p\.?\s*no\.?)\s*[:\-]?\s*(\d+[\/\-]?\d*)",
            r"(?:khasra|kh\.?\s*no\.?)\s*[:\-]?\s*(\d+[\/\-]?\d*)",
        ]

        for pattern in survey_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                if "survey" in pattern.lower():
                    schedule["survey_number"] = match.group(1)
                elif "plot" in pattern.lower():
                    schedule["plot_number"] = match.group(1)
                elif "khasra" in pattern.lower():
                    schedule["khasra_number"] = match.group(1)

        # Area patterns
        area_patterns = [
            r"(\d+(?:\.\d+)?)\s*(?:sq\.?\s*(?:ft|feet|meter|metre|yard)s?)",
            r"(\d+(?:\.\d+)?)\s*(?:acre|hectare|guntha|bigha)s?",
            r"area\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*\w+",
        ]

        for pattern in area_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                schedule["area"] = match.group(0)
                break

        # Boundary patterns
        boundary_patterns = {
            "north": r"(?:north|उत्तर)\s*[:\-]?\s*([^\n,;]+)",
            "south": r"(?:south|दक्षिण)\s*[:\-]?\s*([^\n,;]+)",
            "east": r"(?:east|पूर्व)\s*[:\-]?\s*([^\n,;]+)",
            "west": r"(?:west|पश्चिम)\s*[:\-]?\s*([^\n,;]+)",
        }

        for direction, pattern in boundary_patterns.items():
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                schedule["boundaries"][direction] = match.group(1).strip()[:100]

        # Location patterns
        location_patterns = {
            "village": r"(?:village|gram|गाँव|ग्राम)\s*[:\-]?\s*([A-Za-z\u0900-\u097F]+)",
            "taluka": r"(?:taluka|tahsil|तहसील|तालुका)\s*[:\-]?\s*([A-Za-z\u0900-\u097F]+)",
            "district": r"(?:district|jila|जिला)\s*[:\-]?\s*([A-Za-z\u0900-\u097F]+)",
        }

        for field, pattern in location_patterns.items():
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                schedule[field] = match.group(1).strip()

        return schedule

    def tables_to_markdown(self, tables: List[ExtractedTable]) -> str:
        """Convert extracted tables to Markdown format."""
        markdown_parts = []

        for table in tables:
            md = f"\n### Table (Page {table.page}, Type: {table.table_type})\n\n"

            # Headers
            md += "| " + " | ".join(table.headers) + " |\n"
            md += "| " + " | ".join(["---"] * len(table.headers)) + " |\n"

            # Rows
            for row in table.rows:
                # Ensure row has same number of cells as headers
                while len(row) < len(table.headers):
                    row.append("")
                md += "| " + " | ".join(row[:len(table.headers)]) + " |\n"

            markdown_parts.append(md)

        return "\n".join(markdown_parts)


# Convenience function
def extract_tables(
    file_path: Union[str, Path],
    file_type: str = "auto"
) -> List[ExtractedTable]:
    """Quick table extraction."""
    extractor = TableExtractor()
    path = Path(file_path)

    if file_type == "auto":
        file_type = path.suffix.lower()

    if file_type in [".pdf", "pdf"]:
        return extractor.extract_from_pdf(path)
    else:
        return extractor.extract_from_image(path)
