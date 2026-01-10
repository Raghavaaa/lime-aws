"""
Table Extraction Service for Property Opinion V2
------------------------------------------------
Specialized table extraction for Indian legal documents.

Table Types Detected:
- EC Tables: Date, Doc No, Party, Nature, Consideration, Status
- Schedule Tables: Survey No, Extent, Boundaries
- Payment Tables: Receipt, Date, Amount, Year
- Boundary Tables: North/South/East/West measurements

Uses Camelot for PDFs and fallback strategies for images.

Author: LegalIndia.ai
Version: 1.0.0
"""

import re
import logging
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
from io import BytesIO
import tempfile
import os

logger = logging.getLogger(__name__)


class TableType(Enum):
    """Types of tables found in Indian property documents"""
    EC_TABLE = "encumbrance_certificate"
    SCHEDULE_TABLE = "property_schedule"
    PAYMENT_TABLE = "payment_schedule"
    BOUNDARY_TABLE = "boundary_description"
    PARTY_TABLE = "party_details"
    UNKNOWN = "unknown"


@dataclass
class ExtractedTable:
    """Represents an extracted table with metadata"""
    table_type: TableType
    headers: List[str]
    rows: List[List[str]]
    confidence: float
    page_number: int = 1
    markdown: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not self.markdown:
            self.markdown = self._to_markdown()

    def _to_markdown(self) -> str:
        """Convert table to markdown format for LLM consumption"""
        if not self.headers and not self.rows:
            return ""

        lines = []

        # Headers
        if self.headers:
            lines.append("| " + " | ".join(self.headers) + " |")
            lines.append("|" + "|".join(["---"] * len(self.headers)) + "|")
        elif self.rows:
            # No headers, use first row
            num_cols = len(self.rows[0]) if self.rows else 0
            lines.append("|" + "|".join(["---"] * num_cols) + "|")

        # Data rows
        for row in self.rows:
            # Clean cell contents
            cleaned = [str(cell).replace("|", "\\|").replace("\n", " ").strip() for cell in row]
            lines.append("| " + " | ".join(cleaned) + " |")

        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "table_type": self.table_type.value,
            "headers": self.headers,
            "rows": self.rows,
            "confidence": round(self.confidence, 3),
            "page_number": self.page_number,
            "markdown": self.markdown,
            "metadata": self.metadata
        }


@dataclass
class TableExtractionResult:
    """Result from table extraction process"""
    tables: List[ExtractedTable]
    ec_tables: List[ExtractedTable]
    schedule_tables: List[ExtractedTable]
    payment_tables: List[ExtractedTable]
    boundary_tables: List[ExtractedTable]
    extraction_method: str
    total_tables: int
    extraction_success: bool
    error_message: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_tables": self.total_tables,
            "extraction_method": self.extraction_method,
            "extraction_success": self.extraction_success,
            "error_message": self.error_message,
            "ec_tables_count": len(self.ec_tables),
            "schedule_tables_count": len(self.schedule_tables),
            "payment_tables_count": len(self.payment_tables),
            "boundary_tables_count": len(self.boundary_tables),
            "tables": [t.to_dict() for t in self.tables]
        }

    def get_all_markdown(self) -> str:
        """Get all tables as formatted markdown for LLM"""
        sections = []

        if self.ec_tables:
            sections.append("### ENCUMBRANCE CERTIFICATE TABLES")
            for i, table in enumerate(self.ec_tables, 1):
                sections.append(f"\n**EC Table {i}:**\n{table.markdown}")

        if self.schedule_tables:
            sections.append("\n### PROPERTY SCHEDULE TABLES")
            for i, table in enumerate(self.schedule_tables, 1):
                sections.append(f"\n**Schedule Table {i}:**\n{table.markdown}")

        if self.payment_tables:
            sections.append("\n### PAYMENT TABLES")
            for i, table in enumerate(self.payment_tables, 1):
                sections.append(f"\n**Payment Table {i}:**\n{table.markdown}")

        if self.boundary_tables:
            sections.append("\n### BOUNDARY TABLES")
            for i, table in enumerate(self.boundary_tables, 1):
                sections.append(f"\n**Boundary Table {i}:**\n{table.markdown}")

        return "\n".join(sections) if sections else ""


class TableTypeClassifier:
    """Classify tables based on headers and content"""

    # Header patterns for each table type
    EC_HEADERS = [
        r"doc.*no|document.*num|sr.*no|serial",
        r"date|తేదీ|दिनांक|ದಿನಾಂಕ",
        r"nature|type|deed.*type|kind",
        r"party|parties|executant|claimant",
        r"consideration|amount|value|ಮೊತ್ತ",
        r"status|remark|encumbrance"
    ]

    SCHEDULE_HEADERS = [
        r"survey|sy.*no|स.*नं|ಸ.*ನಂ",
        r"extent|area|ಕ್ಷೇತ್ರಫಲ|क्षेत्रफल",
        r"village|गाँव|ಗ್ರಾಮ",
        r"taluk|tehsil|तहसील|ತಾಲ್ಲೂಕು",
        r"district|जिला|ಜಿಲ್ಲೆ"
    ]

    PAYMENT_HEADERS = [
        r"receipt|रसीद|ರಶೀದಿ",
        r"date|तारीख|ದಿನಾಂಕ",
        r"amount|राशि|ಮೊತ್ತ",
        r"year|वर्ष|ವರ್ಷ",
        r"tax|कर|ತೆರಿಗೆ"
    ]

    BOUNDARY_HEADERS = [
        r"north|उत्तर|ಉತ್ತರ",
        r"south|दक्षिण|ದಕ್ಷಿಣ",
        r"east|पूर्व|ಪೂರ್ವ",
        r"west|पश्चिम|ಪಶ್ಚಿಮ",
        r"boundary|सीमा|ಗಡಿ"
    ]

    def classify(self, headers: List[str], rows: List[List[str]]) -> Tuple[TableType, float]:
        """
        Classify table type based on headers and content.

        Returns:
            Tuple of (TableType, confidence score)
        """
        if not headers and not rows:
            return TableType.UNKNOWN, 0.0

        # Combine headers and first row for analysis
        analysis_text = " ".join(headers).lower()
        if rows:
            analysis_text += " " + " ".join(str(cell) for cell in rows[0]).lower()

        scores = {
            TableType.EC_TABLE: self._match_patterns(analysis_text, self.EC_HEADERS),
            TableType.SCHEDULE_TABLE: self._match_patterns(analysis_text, self.SCHEDULE_HEADERS),
            TableType.PAYMENT_TABLE: self._match_patterns(analysis_text, self.PAYMENT_HEADERS),
            TableType.BOUNDARY_TABLE: self._match_patterns(analysis_text, self.BOUNDARY_HEADERS)
        }

        # Find best match
        best_type = max(scores, key=scores.get)
        best_score = scores[best_type]

        if best_score < 0.3:
            return TableType.UNKNOWN, best_score

        return best_type, best_score

    def _match_patterns(self, text: str, patterns: List[str]) -> float:
        """Calculate match score for pattern list"""
        matches = 0
        for pattern in patterns:
            if re.search(pattern, text, re.IGNORECASE):
                matches += 1
        return matches / len(patterns) if patterns else 0


class TableExtractor:
    """
    Extract tables from Indian legal documents.

    Supports:
    - PDF documents (via Camelot or pdfplumber)
    - Image-based extraction (via OCR + heuristics)
    - Text-based extraction (regex patterns)
    """

    def __init__(self):
        self.classifier = TableTypeClassifier()
        self._camelot_available = self._check_camelot()
        self._pdfplumber_available = self._check_pdfplumber()

    def _check_camelot(self) -> bool:
        """Check if Camelot is available"""
        try:
            import camelot
            return True
        except ImportError:
            logger.warning("Camelot not available, using fallback methods")
            return False

    def _check_pdfplumber(self) -> bool:
        """Check if pdfplumber is available"""
        try:
            import pdfplumber
            return True
        except ImportError:
            logger.warning("pdfplumber not available")
            return False

    def extract_from_pdf(self, pdf_path: str) -> TableExtractionResult:
        """
        Extract tables from PDF document.

        Args:
            pdf_path: Path to PDF file

        Returns:
            TableExtractionResult with all extracted tables
        """
        tables = []
        method = "none"
        error = None

        # Try Camelot first (best for structured tables)
        if self._camelot_available:
            try:
                tables, method = self._extract_with_camelot(pdf_path)
            except Exception as e:
                logger.warning(f"Camelot extraction failed: {e}")

        # Fallback to pdfplumber
        if not tables and self._pdfplumber_available:
            try:
                tables, method = self._extract_with_pdfplumber(pdf_path)
            except Exception as e:
                logger.warning(f"pdfplumber extraction failed: {e}")
                error = str(e)

        return self._categorize_tables(tables, method, error)

    def extract_from_bytes(self, pdf_bytes: bytes) -> TableExtractionResult:
        """Extract tables from PDF bytes"""
        # Write to temporary file
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
            f.write(pdf_bytes)
            temp_path = f.name

        try:
            return self.extract_from_pdf(temp_path)
        finally:
            os.unlink(temp_path)

    def extract_from_text(self, text: str) -> TableExtractionResult:
        """
        Extract tables from OCR text using pattern matching.
        Useful when PDF extraction fails.
        """
        tables = []

        # Try to find EC-style tables
        ec_tables = self._extract_ec_from_text(text)
        tables.extend(ec_tables)

        # Try to find schedule tables
        schedule_tables = self._extract_schedule_from_text(text)
        tables.extend(schedule_tables)

        return self._categorize_tables(tables, "text_pattern", None)

    def _extract_with_camelot(self, pdf_path: str) -> Tuple[List[ExtractedTable], str]:
        """Extract tables using Camelot"""
        import camelot

        tables = []

        # Try lattice method first (for bordered tables)
        try:
            lattice_tables = camelot.read_pdf(pdf_path, pages='all', flavor='lattice')
            for i, table in enumerate(lattice_tables):
                if table.df.empty:
                    continue

                df = table.df
                headers = [str(h) for h in df.iloc[0].tolist()] if len(df) > 0 else []
                rows = [row.tolist() for _, row in df.iloc[1:].iterrows()] if len(df) > 1 else []

                table_type, confidence = self.classifier.classify(headers, rows)

                tables.append(ExtractedTable(
                    table_type=table_type,
                    headers=headers,
                    rows=rows,
                    confidence=confidence * table.accuracy / 100,
                    page_number=table.page,
                    metadata={"accuracy": table.accuracy}
                ))
        except Exception as e:
            logger.debug(f"Lattice method failed: {e}")

        # Try stream method (for tables without borders)
        if not tables:
            try:
                stream_tables = camelot.read_pdf(pdf_path, pages='all', flavor='stream')
                for i, table in enumerate(stream_tables):
                    if table.df.empty:
                        continue

                    df = table.df
                    headers = [str(h) for h in df.iloc[0].tolist()] if len(df) > 0 else []
                    rows = [row.tolist() for _, row in df.iloc[1:].iterrows()] if len(df) > 1 else []

                    table_type, confidence = self.classifier.classify(headers, rows)

                    tables.append(ExtractedTable(
                        table_type=table_type,
                        headers=headers,
                        rows=rows,
                        confidence=confidence * table.accuracy / 100,
                        page_number=table.page,
                        metadata={"accuracy": table.accuracy}
                    ))
            except Exception as e:
                logger.debug(f"Stream method failed: {e}")

        return tables, "camelot"

    def _extract_with_pdfplumber(self, pdf_path: str) -> Tuple[List[ExtractedTable], str]:
        """Extract tables using pdfplumber"""
        import pdfplumber

        tables = []

        with pdfplumber.open(pdf_path) as pdf:
            for page_num, page in enumerate(pdf.pages, 1):
                page_tables = page.extract_tables()

                for table_data in page_tables:
                    if not table_data or len(table_data) < 2:
                        continue

                    # First row as headers
                    headers = [str(h) if h else "" for h in table_data[0]]
                    rows = [[str(c) if c else "" for c in row] for row in table_data[1:]]

                    table_type, confidence = self.classifier.classify(headers, rows)

                    tables.append(ExtractedTable(
                        table_type=table_type,
                        headers=headers,
                        rows=rows,
                        confidence=confidence,
                        page_number=page_num
                    ))

        return tables, "pdfplumber"

    def _extract_ec_from_text(self, text: str) -> List[ExtractedTable]:
        """Extract EC tables from OCR text using patterns"""
        tables = []

        # Pattern for EC entries
        # Format: Date | Doc No | Nature | Parties | Amount | Status
        ec_pattern = r"""
            (\d{1,2}[-/]\d{1,2}[-/]\d{2,4})  # Date
            \s*[|\t,]+\s*
            (\d+[-/]?\d*[-/]?\d*)             # Doc number
            \s*[|\t,]+\s*
            (Sale|Mortgage|Lease|Gift|Release|Agreement|Partition|Settlement|मॉर्टगेज|बिक्री|ಮಾರಾಟ|ಅಡಮಾನ)  # Nature
            \s*[|\t,]+\s*
            ([A-Za-z\s,\.]+|\w+\s+\w+)        # Parties
            \s*[|\t,]+\s*
            (Rs\.?\s*[\d,]+|₹\s*[\d,]+|[\d,]+)  # Amount
        """

        matches = re.findall(ec_pattern, text, re.VERBOSE | re.IGNORECASE)

        if matches:
            headers = ["Date", "Document No", "Nature", "Parties", "Consideration"]
            rows = [[m[0], m[1], m[2], m[3], m[4]] for m in matches]

            tables.append(ExtractedTable(
                table_type=TableType.EC_TABLE,
                headers=headers,
                rows=rows,
                confidence=0.7,
                metadata={"extraction_method": "regex"}
            ))

        return tables

    def _extract_schedule_from_text(self, text: str) -> List[ExtractedTable]:
        """Extract property schedule tables from OCR text"""
        tables = []

        # Pattern for schedule entries
        # Survey No, Extent, Village/Location
        schedule_pattern = r"""
            (?:Sy\.?|Survey)\s*(?:No\.?)?\s*[:=]?\s*
            (\d+[A-Za-z]?(?:/\d+)?(?:\s*,\s*\d+[A-Za-z]?(?:/\d+)?)*)  # Survey numbers
            \s*[,|\t]+\s*
            (?:(?:measuring|area|extent)\s*)?
            ([\d.]+)\s*(acres?|guntas?|sq\.?\s*ft\.?|hectares?|ha\.?|ಎಕರೆ|ಗುಂಟೆ)  # Extent
        """

        matches = re.findall(schedule_pattern, text, re.VERBOSE | re.IGNORECASE)

        if matches:
            headers = ["Survey No", "Extent", "Unit"]
            rows = [[m[0], m[1], m[2]] for m in matches]

            tables.append(ExtractedTable(
                table_type=TableType.SCHEDULE_TABLE,
                headers=headers,
                rows=rows,
                confidence=0.7,
                metadata={"extraction_method": "regex"}
            ))

        return tables

    def _categorize_tables(
        self,
        tables: List[ExtractedTable],
        method: str,
        error: Optional[str]
    ) -> TableExtractionResult:
        """Categorize extracted tables by type"""

        ec_tables = [t for t in tables if t.table_type == TableType.EC_TABLE]
        schedule_tables = [t for t in tables if t.table_type == TableType.SCHEDULE_TABLE]
        payment_tables = [t for t in tables if t.table_type == TableType.PAYMENT_TABLE]
        boundary_tables = [t for t in tables if t.table_type == TableType.BOUNDARY_TABLE]

        return TableExtractionResult(
            tables=tables,
            ec_tables=ec_tables,
            schedule_tables=schedule_tables,
            payment_tables=payment_tables,
            boundary_tables=boundary_tables,
            extraction_method=method,
            total_tables=len(tables),
            extraction_success=len(tables) > 0,
            error_message=error
        )


class ECTableAnalyzer:
    """
    Specialized analyzer for Encumbrance Certificate tables.
    Extracts title chain information.
    """

    def analyze_ec(self, ec_tables: List[ExtractedTable]) -> Dict[str, Any]:
        """
        Analyze EC tables to extract title chain information.

        Returns:
            Dict with:
            - total_entries: Number of EC entries
            - encumbrances: List of encumbrances found
            - clear_period: Period with no encumbrances
            - title_chain: Chronological ownership transfers
            - alerts: Any concerns or red flags
        """
        if not ec_tables:
            return {
                "total_entries": 0,
                "encumbrances": [],
                "clear_period": None,
                "title_chain": [],
                "alerts": ["No EC tables found"]
            }

        all_entries = []
        for table in ec_tables:
            for row in table.rows:
                entry = self._parse_ec_row(table.headers, row)
                if entry:
                    all_entries.append(entry)

        # Sort by date
        all_entries.sort(key=lambda x: x.get("date_parsed", ""))

        # Categorize entries
        encumbrances = []
        title_chain = []
        alerts = []

        for entry in all_entries:
            nature = entry.get("nature", "").lower()

            # Check for encumbrances
            if any(enc in nature for enc in ["mortgage", "loan", "charge", "lien", "attachment", "अडमान", "ಅಡಮಾನ"]):
                encumbrances.append(entry)

                # Check if released
                if not entry.get("released", False):
                    alerts.append(f"Unreleased encumbrance: {entry.get('doc_no')} dated {entry.get('date')}")

            # Check for title transfers
            if any(transfer in nature for enc in ["sale", "gift", "partition", "settlement", "release", "बिक्री", "ಮಾರಾಟ"]):
                title_chain.append(entry)

        # Determine clear period
        clear_period = self._calculate_clear_period(all_entries, encumbrances)

        return {
            "total_entries": len(all_entries),
            "encumbrances": encumbrances,
            "clear_period": clear_period,
            "title_chain": title_chain,
            "alerts": alerts
        }

    def _parse_ec_row(self, headers: List[str], row: List[str]) -> Optional[Dict[str, Any]]:
        """Parse a single EC row into structured data"""
        if len(row) < 3:
            return None

        entry = {}

        # Map headers to values
        for i, header in enumerate(headers):
            if i < len(row):
                header_lower = header.lower()
                value = row[i]

                if "date" in header_lower or "तारीख" in header_lower or "ದಿನಾಂಕ" in header_lower:
                    entry["date"] = value
                    entry["date_parsed"] = self._parse_date(value)
                elif "doc" in header_lower or "no" in header_lower:
                    entry["doc_no"] = value
                elif "nature" in header_lower or "type" in header_lower:
                    entry["nature"] = value
                elif "party" in header_lower or "parties" in header_lower:
                    entry["parties"] = value
                elif "consideration" in header_lower or "amount" in header_lower:
                    entry["amount"] = self._parse_amount(value)
                elif "status" in header_lower or "remark" in header_lower:
                    entry["status"] = value
                    entry["released"] = "release" in value.lower() or "cancelled" in value.lower()

        return entry if entry else None

    def _parse_date(self, date_str: str) -> str:
        """Parse date string to sortable format"""
        import re

        # Try common formats
        patterns = [
            r"(\d{2})[-/](\d{2})[-/](\d{4})",  # DD-MM-YYYY
            r"(\d{2})[-/](\d{2})[-/](\d{2})",  # DD-MM-YY
            r"(\d{4})[-/](\d{2})[-/](\d{2})",  # YYYY-MM-DD
        ]

        for pattern in patterns:
            match = re.search(pattern, date_str)
            if match:
                groups = match.groups()
                if len(groups[2]) == 4:  # Full year
                    if len(groups[0]) == 2:  # DD-MM-YYYY
                        return f"{groups[2]}-{groups[1]}-{groups[0]}"
                    else:  # YYYY-MM-DD
                        return f"{groups[0]}-{groups[1]}-{groups[2]}"
                else:  # 2-digit year
                    year = f"20{groups[2]}" if int(groups[2]) < 50 else f"19{groups[2]}"
                    return f"{year}-{groups[1]}-{groups[0]}"

        return date_str

    def _parse_amount(self, amount_str: str) -> Optional[float]:
        """Parse amount string to float"""
        import re

        # Remove currency symbols and commas
        cleaned = re.sub(r"[Rs\.₹,\s]", "", amount_str)

        try:
            return float(cleaned)
        except ValueError:
            return None

    def _calculate_clear_period(
        self,
        all_entries: List[Dict],
        encumbrances: List[Dict]
    ) -> Optional[Dict[str, str]]:
        """Calculate the period with no active encumbrances"""
        if not all_entries:
            return None

        # If no encumbrances, entire period is clear
        if not encumbrances:
            dates = [e.get("date_parsed", "") for e in all_entries if e.get("date_parsed")]
            if dates:
                return {
                    "from": min(dates),
                    "to": max(dates),
                    "status": "clear"
                }
            return None

        # Find periods between released encumbrances
        # This is simplified - real implementation would need more complex logic
        unreleased = [e for e in encumbrances if not e.get("released", False)]

        if unreleased:
            return {
                "status": "encumbered",
                "active_encumbrances": len(unreleased)
            }

        return {
            "from": encumbrances[-1].get("date_parsed", ""),
            "to": "present",
            "status": "clear_after_releases"
        }


# Singleton instances
_table_extractor = None
_ec_analyzer = None


def get_table_extractor() -> TableExtractor:
    """Get or create singleton table extractor"""
    global _table_extractor
    if _table_extractor is None:
        _table_extractor = TableExtractor()
    return _table_extractor


def get_ec_analyzer() -> ECTableAnalyzer:
    """Get or create singleton EC analyzer"""
    global _ec_analyzer
    if _ec_analyzer is None:
        _ec_analyzer = ECTableAnalyzer()
    return _ec_analyzer


# Convenience functions
def extract_tables_from_pdf(pdf_path: str) -> TableExtractionResult:
    """Quick table extraction from PDF"""
    return get_table_extractor().extract_from_pdf(pdf_path)


def extract_tables_from_text(text: str) -> TableExtractionResult:
    """Quick table extraction from OCR text"""
    return get_table_extractor().extract_from_text(text)


def analyze_ec_tables(ec_tables: List[ExtractedTable]) -> Dict[str, Any]:
    """Analyze EC tables for title chain"""
    return get_ec_analyzer().analyze_ec(ec_tables)
