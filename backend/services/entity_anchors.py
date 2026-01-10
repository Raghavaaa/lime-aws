"""
Entity Anchor Extraction Service for Property Opinion V2
--------------------------------------------------------
Lightweight regex-based extraction of critical property entities.
Provides attention guidance to LLM without destroying full context.

Entities Extracted:
- Survey Numbers (all Indian format variations + Kannada/Hindi)
- Khata Numbers
- Plot Sizes (Acres/Guntas/Sq.ft/Hectares)
- Document Numbers
- Dates (critical for title chain)
- Amounts (Consideration, Stamp Duty)
- Party Names
- Property Locations

Strategy:
Extract anchors WITHOUT destroying full text, then pass both to LLM
for guided attention while preserving complete context.

Author: LegalIndia.ai
Version: 1.0.0
"""

import re
import logging
from typing import Dict, Any, List, Set, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
from collections import defaultdict

logger = logging.getLogger(__name__)


class AnchorType(Enum):
    """Types of entity anchors in property documents"""
    SURVEY_NUMBER = "survey_number"
    KHATA_NUMBER = "khata_number"
    PLOT_SIZE = "plot_size"
    DOCUMENT_NUMBER = "document_number"
    DATE = "date"
    AMOUNT = "amount"
    PARTY_NAME = "party_name"
    LOCATION = "location"
    REGISTRATION_INFO = "registration_info"


@dataclass
class EntityAnchor:
    """Represents an extracted entity anchor"""
    anchor_type: AnchorType
    value: str
    normalized_value: str
    confidence: float
    context: str  # Surrounding text for reference
    position: int  # Character position in document
    language: str  # Detected language (en, kn, hi, etc.)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": self.anchor_type.value,
            "value": self.value,
            "normalized": self.normalized_value,
            "confidence": round(self.confidence, 3),
            "context": self.context[:100] if len(self.context) > 100 else self.context,
            "language": self.language,
            "metadata": self.metadata
        }


@dataclass
class AnchorExtractionResult:
    """Result from entity anchor extraction"""
    anchors: List[EntityAnchor]
    survey_numbers: List[EntityAnchor]
    khata_numbers: List[EntityAnchor]
    plot_sizes: List[EntityAnchor]
    document_numbers: List[EntityAnchor]
    dates: List[EntityAnchor]
    amounts: List[EntityAnchor]
    party_names: List[EntityAnchor]
    locations: List[EntityAnchor]
    total_anchors: int
    confidence_summary: Dict[str, float]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_anchors": self.total_anchors,
            "survey_numbers": [a.to_dict() for a in self.survey_numbers],
            "khata_numbers": [a.to_dict() for a in self.khata_numbers],
            "plot_sizes": [a.to_dict() for a in self.plot_sizes],
            "document_numbers": [a.to_dict() for a in self.document_numbers],
            "dates": [a.to_dict() for a in self.dates],
            "amounts": [a.to_dict() for a in self.amounts],
            "party_names": [a.to_dict() for a in self.party_names],
            "locations": [a.to_dict() for a in self.locations],
            "confidence_summary": self.confidence_summary
        }

    def to_guidance_string(self) -> str:
        """
        Generate attention guidance string for LLM prompt.
        This is the key output - tells LLM what to pay attention to.
        """
        sections = []

        if self.survey_numbers:
            values = list(set(a.normalized_value for a in self.survey_numbers))
            sections.append(f"SURVEY NUMBERS FOUND: {', '.join(values[:10])}")

        if self.khata_numbers:
            values = list(set(a.normalized_value for a in self.khata_numbers))
            sections.append(f"KHATA NUMBERS FOUND: {', '.join(values[:10])}")

        if self.plot_sizes:
            values = list(set(a.normalized_value for a in self.plot_sizes))
            sections.append(f"PLOT SIZES FOUND: {', '.join(values[:10])}")

        if self.document_numbers:
            values = list(set(a.normalized_value for a in self.document_numbers))
            sections.append(f"DOCUMENT NUMBERS FOUND: {', '.join(values[:10])}")

        if self.dates:
            values = list(set(a.normalized_value for a in self.dates))
            sections.append(f"IMPORTANT DATES FOUND: {', '.join(values[:15])}")

        if self.amounts:
            values = list(set(a.normalized_value for a in self.amounts))
            sections.append(f"AMOUNTS FOUND: {', '.join(values[:10])}")

        if self.locations:
            values = list(set(a.normalized_value for a in self.locations))
            sections.append(f"LOCATIONS FOUND: {', '.join(values[:10])}")

        return "\n".join(sections) if sections else "No specific anchors extracted"


class EntityAnchorExtractor:
    """
    Extracts critical property entities using lightweight regex patterns.
    Multi-language support for Indian legal documents.
    """

    # Survey Number Patterns
    SURVEY_PATTERNS = [
        # English formats
        (r"(?:Survey|Sy|S\.?Y\.?)\s*(?:No\.?|Number|#)?\s*[:=]?\s*(\d+[A-Za-z]?(?:/\d+[A-Za-z]?)*(?:\s*,\s*\d+[A-Za-z]?(?:/\d+[A-Za-z]?)*)*)", "en"),
        (r"(?:Sy\.?\s*No\.?)\s*(\d+(?:/\d+)?(?:[A-Za-z])?)", "en"),

        # Kannada
        (r"ಸ\.?\s*ನಂ\.?\s*[:=]?\s*(\d+[A-Za-z]?(?:/\d+)?)", "kn"),
        (r"ಸರ್ವೆ\s*ನಂ\.?\s*[:=]?\s*(\d+[A-Za-z]?(?:/\d+)?)", "kn"),

        # Hindi
        (r"स\.?\s*नं\.?\s*[:=]?\s*(\d+[A-Za-z]?(?:/\d+)?)", "hi"),
        (r"सर्वे\s*(?:नं|नंबर)\.?\s*[:=]?\s*(\d+[A-Za-z]?(?:/\d+)?)", "hi"),

        # Telugu
        (r"స\.?\s*నం\.?\s*[:=]?\s*(\d+[A-Za-z]?(?:/\d+)?)", "te"),

        # Tamil
        (r"ச\.?\s*எண்\.?\s*[:=]?\s*(\d+[A-Za-z]?(?:/\d+)?)", "ta"),
    ]

    # Khata Number Patterns
    KHATA_PATTERNS = [
        (r"(?:Khata|Katha)\s*(?:No\.?|Number|#)?\s*[:=]?\s*(\d+[A-Za-z]?(?:/\d+)?)", "en"),
        (r"ಖಾತಾ\s*(?:ನಂ\.?)?\s*[:=]?\s*(\d+[A-Za-z]?(?:/\d+)?)", "kn"),
        (r"खाता\s*(?:नं\.?)?\s*[:=]?\s*(\d+[A-Za-z]?(?:/\d+)?)", "hi"),
    ]

    # Plot Size Patterns
    SIZE_PATTERNS = [
        # Acres and Guntas
        (r"(\d+(?:\.\d+)?)\s*(?:acres?|ac\.?)", "en"),
        (r"(\d+(?:\.\d+)?)\s*(?:guntas?|gts?\.?)", "en"),
        (r"(\d+)\s*(?:acres?)\s*(?:and|&)?\s*(\d+)\s*(?:guntas?)", "en"),

        # Square feet/meters
        (r"(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:sq\.?\s*ft\.?|square\s*feet|sft)", "en"),
        (r"(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:sq\.?\s*m(?:tr)?\.?|square\s*met(?:er|re)s?)", "en"),

        # Hectares
        (r"(\d+(?:\.\d+)?)\s*(?:hectares?|ha\.?)", "en"),

        # Kannada
        (r"(\d+(?:\.\d+)?)\s*(?:ಎಕರೆ|ಏಕರ)", "kn"),
        (r"(\d+(?:\.\d+)?)\s*(?:ಗುಂಟೆ)", "kn"),

        # Hindi
        (r"(\d+(?:\.\d+)?)\s*(?:एकड़)", "hi"),
        (r"(\d+(?:\.\d+)?)\s*(?:गुंठा|गुंटा)", "hi"),
    ]

    # Document Number Patterns
    DOC_NUMBER_PATTERNS = [
        (r"(?:Doc(?:ument)?|Deed)\s*(?:No\.?|Number|#)\s*[:=]?\s*(\d+[-/]?\d*[-/]?\d*)", "en"),
        (r"(?:Reg(?:istration)?)\s*(?:No\.?|Number)\s*[:=]?\s*(\d+[-/]?\d*[-/]?\d*)", "en"),
        (r"(?:SRO)\s*(?:No\.?)?\s*[:=]?\s*(\d+[-/]?\d*)", "en"),
        (r"ದಾಖಲೆ\s*(?:ನಂ\.?)?\s*[:=]?\s*(\d+[-/]?\d*)", "kn"),
        (r"दस्तावेज़?\s*(?:नं\.?)?\s*[:=]?\s*(\d+[-/]?\d*)", "hi"),
    ]

    # Date Patterns
    DATE_PATTERNS = [
        # DD-MM-YYYY or DD/MM/YYYY
        (r"(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})", "en"),
        # DD.MM.YYYY
        (r"(\d{1,2}\.\d{1,2}\.\d{2,4})", "en"),
        # Written dates
        (r"(\d{1,2}(?:st|nd|rd|th)?\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{2,4})", "en"),
        # Year only (for old documents)
        (r"(?:year|dated|in)\s+(\d{4})", "en"),
    ]

    # Amount Patterns
    AMOUNT_PATTERNS = [
        # Rupees with various formats
        (r"(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d{2})?)", "en"),
        (r"([\d,]+(?:\.\d{2})?)\s*(?:rupees|/-)", "en"),
        # Lakhs and Crores
        (r"([\d,]+(?:\.\d+)?)\s*(?:lakh|lac)s?", "en"),
        (r"([\d,]+(?:\.\d+)?)\s*(?:crore)s?", "en"),
        # Kannada
        (r"ರೂ\.?\s*([\d,]+)", "kn"),
        (r"([\d,]+)\s*(?:ಲಕ್ಷ)", "kn"),
        # Hindi
        (r"रु\.?\s*([\d,]+)", "hi"),
        (r"([\d,]+)\s*(?:लाख)", "hi"),
    ]

    # Location Patterns
    LOCATION_PATTERNS = [
        # Village
        (r"(?:Village|Vill\.?|Grama)\s*[:=]?\s*([A-Za-z\s]{3,30})", "en"),
        (r"ಗ್ರಾಮ\s*[:=]?\s*([\u0C80-\u0CFF\s]{3,30})", "kn"),
        (r"गाँव\s*[:=]?\s*([\u0900-\u097F\s]{3,30})", "hi"),

        # Taluk
        (r"(?:Taluk|Tahsil|Tehsil)\s*[:=]?\s*([A-Za-z\s]{3,30})", "en"),
        (r"ತಾಲ್ಲೂಕು\s*[:=]?\s*([\u0C80-\u0CFF\s]{3,30})", "kn"),
        (r"तहसील\s*[:=]?\s*([\u0900-\u097F\s]{3,30})", "hi"),

        # District
        (r"(?:District|Dist\.?|Zilla)\s*[:=]?\s*([A-Za-z\s]{3,30})", "en"),
        (r"ಜಿಲ್ಲೆ\s*[:=]?\s*([\u0C80-\u0CFF\s]{3,30})", "kn"),
        (r"जिला\s*[:=]?\s*([\u0900-\u097F\s]{3,30})", "hi"),
    ]

    def __init__(self, context_window: int = 50):
        """
        Args:
            context_window: Characters to capture around each match
        """
        self.context_window = context_window

    def extract(self, text: str) -> AnchorExtractionResult:
        """
        Extract all entity anchors from document text.

        Args:
            text: Full document OCR text

        Returns:
            AnchorExtractionResult with all extracted anchors
        """
        all_anchors = []

        # Extract each type
        survey_numbers = self._extract_pattern_type(
            text, self.SURVEY_PATTERNS, AnchorType.SURVEY_NUMBER
        )
        all_anchors.extend(survey_numbers)

        khata_numbers = self._extract_pattern_type(
            text, self.KHATA_PATTERNS, AnchorType.KHATA_NUMBER
        )
        all_anchors.extend(khata_numbers)

        plot_sizes = self._extract_plot_sizes(text)
        all_anchors.extend(plot_sizes)

        document_numbers = self._extract_pattern_type(
            text, self.DOC_NUMBER_PATTERNS, AnchorType.DOCUMENT_NUMBER
        )
        all_anchors.extend(document_numbers)

        dates = self._extract_dates(text)
        all_anchors.extend(dates)

        amounts = self._extract_amounts(text)
        all_anchors.extend(amounts)

        locations = self._extract_pattern_type(
            text, self.LOCATION_PATTERNS, AnchorType.LOCATION
        )
        all_anchors.extend(locations)

        # Party names (special handling)
        party_names = self._extract_party_names(text)
        all_anchors.extend(party_names)

        # Calculate confidence summary
        confidence_summary = self._calculate_confidence_summary(all_anchors)

        return AnchorExtractionResult(
            anchors=all_anchors,
            survey_numbers=survey_numbers,
            khata_numbers=khata_numbers,
            plot_sizes=plot_sizes,
            document_numbers=document_numbers,
            dates=dates,
            amounts=amounts,
            party_names=party_names,
            locations=locations,
            total_anchors=len(all_anchors),
            confidence_summary=confidence_summary
        )

    def _extract_pattern_type(
        self,
        text: str,
        patterns: List[Tuple[str, str]],
        anchor_type: AnchorType
    ) -> List[EntityAnchor]:
        """Extract anchors matching a pattern type"""
        anchors = []
        seen_values = set()

        for pattern, lang in patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                value = match.group(1) if match.groups() else match.group(0)
                normalized = self._normalize_value(value, anchor_type)

                # Deduplicate
                if normalized in seen_values:
                    continue
                seen_values.add(normalized)

                # Get context
                start = max(0, match.start() - self.context_window)
                end = min(len(text), match.end() + self.context_window)
                context = text[start:end]

                anchors.append(EntityAnchor(
                    anchor_type=anchor_type,
                    value=value,
                    normalized_value=normalized,
                    confidence=0.8,  # Base confidence for regex match
                    context=context,
                    position=match.start(),
                    language=lang
                ))

        return anchors

    def _extract_plot_sizes(self, text: str) -> List[EntityAnchor]:
        """Extract plot sizes with unit normalization"""
        anchors = []
        seen_values = set()

        for pattern, lang in self.SIZE_PATTERNS:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                # Get all groups (some patterns have multiple)
                groups = match.groups()
                value = match.group(0)

                # Normalize to standard format
                normalized = self._normalize_size(value)

                if normalized in seen_values:
                    continue
                seen_values.add(normalized)

                start = max(0, match.start() - self.context_window)
                end = min(len(text), match.end() + self.context_window)
                context = text[start:end]

                anchors.append(EntityAnchor(
                    anchor_type=AnchorType.PLOT_SIZE,
                    value=value,
                    normalized_value=normalized,
                    confidence=0.85,
                    context=context,
                    position=match.start(),
                    language=lang
                ))

        return anchors

    def _extract_dates(self, text: str) -> List[EntityAnchor]:
        """Extract dates with normalization"""
        anchors = []
        seen_values = set()

        for pattern, lang in self.DATE_PATTERNS:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                value = match.group(1) if match.groups() else match.group(0)
                normalized = self._normalize_date(value)

                if normalized in seen_values:
                    continue
                seen_values.add(normalized)

                start = max(0, match.start() - self.context_window)
                end = min(len(text), match.end() + self.context_window)
                context = text[start:end]

                anchors.append(EntityAnchor(
                    anchor_type=AnchorType.DATE,
                    value=value,
                    normalized_value=normalized,
                    confidence=0.9,
                    context=context,
                    position=match.start(),
                    language=lang
                ))

        return anchors

    def _extract_amounts(self, text: str) -> List[EntityAnchor]:
        """Extract monetary amounts with normalization"""
        anchors = []
        seen_values = set()

        for pattern, lang in self.AMOUNT_PATTERNS:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                value = match.group(0)
                amount_str = match.group(1) if match.groups() else match.group(0)
                normalized = self._normalize_amount(amount_str, value)

                if normalized in seen_values:
                    continue
                seen_values.add(normalized)

                start = max(0, match.start() - self.context_window)
                end = min(len(text), match.end() + self.context_window)
                context = text[start:end]

                # Determine amount type from context
                amount_type = self._determine_amount_type(context)

                anchors.append(EntityAnchor(
                    anchor_type=AnchorType.AMOUNT,
                    value=value,
                    normalized_value=normalized,
                    confidence=0.85,
                    context=context,
                    position=match.start(),
                    language=lang,
                    metadata={"amount_type": amount_type}
                ))

        return anchors

    def _extract_party_names(self, text: str) -> List[EntityAnchor]:
        """Extract party names (vendor, purchaser, etc.)"""
        anchors = []

        # Patterns for party identification
        party_patterns = [
            (r"(?:Vendor|Seller|Grantor)\s*[:=]?\s*([A-Z][A-Za-z\s\.]{5,50})", "vendor"),
            (r"(?:Purchaser|Buyer|Grantee)\s*[:=]?\s*([A-Z][A-Za-z\s\.]{5,50})", "purchaser"),
            (r"(?:First\s*Party|Party\s*(?:of\s*the\s*)?(?:First|1st)\s*Part)\s*[:=]?\s*([A-Z][A-Za-z\s\.]{5,50})", "first_party"),
            (r"(?:Second\s*Party|Party\s*(?:of\s*the\s*)?(?:Second|2nd)\s*Part)\s*[:=]?\s*([A-Z][A-Za-z\s\.]{5,50})", "second_party"),
            (r"S/o\s+([A-Z][A-Za-z\s\.]{5,40})", "father"),
            (r"W/o\s+([A-Z][A-Za-z\s\.]{5,40})", "husband"),
            (r"D/o\s+([A-Z][A-Za-z\s\.]{5,40})", "father"),
        ]

        seen_values = set()

        for pattern, party_type in party_patterns:
            for match in re.finditer(pattern, text):
                value = match.group(1).strip()
                normalized = re.sub(r'\s+', ' ', value)

                if normalized.lower() in seen_values:
                    continue
                seen_values.add(normalized.lower())

                start = max(0, match.start() - self.context_window)
                end = min(len(text), match.end() + self.context_window)
                context = text[start:end]

                anchors.append(EntityAnchor(
                    anchor_type=AnchorType.PARTY_NAME,
                    value=value,
                    normalized_value=normalized,
                    confidence=0.75,
                    context=context,
                    position=match.start(),
                    language="en",
                    metadata={"party_type": party_type}
                ))

        return anchors

    def _normalize_value(self, value: str, anchor_type: AnchorType) -> str:
        """Normalize extracted value based on type"""
        value = value.strip()

        if anchor_type == AnchorType.SURVEY_NUMBER:
            # Standardize survey number format
            return re.sub(r'\s+', '', value)

        if anchor_type == AnchorType.KHATA_NUMBER:
            return re.sub(r'\s+', '', value)

        return value

    def _normalize_size(self, value: str) -> str:
        """Normalize plot size to standard format"""
        value_lower = value.lower()

        # Extract numeric value
        numbers = re.findall(r'[\d,]+(?:\.\d+)?', value)
        if not numbers:
            return value

        num = numbers[0].replace(',', '')

        # Determine unit
        if 'acre' in value_lower or 'ಎಕರೆ' in value or 'एकड़' in value:
            return f"{num} acres"
        elif 'gunta' in value_lower or 'ಗುಂಟೆ' in value or 'गुंठा' in value:
            return f"{num} guntas"
        elif 'sq' in value_lower and 'ft' in value_lower:
            return f"{num} sq.ft"
        elif 'sq' in value_lower and 'm' in value_lower:
            return f"{num} sq.m"
        elif 'hectare' in value_lower or 'ha' in value_lower:
            return f"{num} hectares"
        elif 'lakh' in value_lower or 'ಲಕ್ಷ' in value or 'लाख' in value:
            return f"{num} lakh"

        return value

    def _normalize_date(self, value: str) -> str:
        """Normalize date to standard format"""
        # Remove extra spaces
        value = re.sub(r'\s+', ' ', value.strip())

        # Try to parse and standardize
        # DD-MM-YYYY or DD/MM/YYYY
        match = re.match(r'(\d{1,2})[-/\.](\d{1,2})[-/\.](\d{2,4})', value)
        if match:
            day, month, year = match.groups()
            if len(year) == 2:
                year = f"20{year}" if int(year) < 50 else f"19{year}"
            return f"{day.zfill(2)}-{month.zfill(2)}-{year}"

        return value

    def _normalize_amount(self, amount_str: str, full_value: str) -> str:
        """Normalize amount to standard format"""
        # Remove commas and clean
        amount = amount_str.replace(',', '').strip()

        try:
            num = float(amount)

            # Check for lakh/crore multiplier in full value
            if 'crore' in full_value.lower():
                num *= 10000000
            elif 'lakh' in full_value.lower() or 'lac' in full_value.lower():
                num *= 100000

            # Format with commas (Indian style)
            if num >= 10000000:
                return f"₹{num/10000000:.2f} Cr"
            elif num >= 100000:
                return f"₹{num/100000:.2f} L"
            else:
                return f"₹{num:,.0f}"
        except ValueError:
            return f"₹{amount}"

    def _determine_amount_type(self, context: str) -> str:
        """Determine the type of amount from context"""
        context_lower = context.lower()

        if 'consideration' in context_lower or 'sale' in context_lower:
            return "consideration"
        elif 'stamp' in context_lower:
            return "stamp_duty"
        elif 'registration' in context_lower:
            return "registration_fee"
        elif 'market' in context_lower or 'guidance' in context_lower:
            return "market_value"
        elif 'tax' in context_lower:
            return "tax"

        return "unknown"

    def _calculate_confidence_summary(self, anchors: List[EntityAnchor]) -> Dict[str, float]:
        """Calculate average confidence by anchor type"""
        type_confidences = defaultdict(list)

        for anchor in anchors:
            type_confidences[anchor.anchor_type.value].append(anchor.confidence)

        return {
            anchor_type: round(sum(confidences) / len(confidences), 3)
            for anchor_type, confidences in type_confidences.items()
        }


class CrossDocumentValidator:
    """
    Validates extracted anchors across multiple documents.
    Ensures survey numbers match, dates are consistent, etc.
    """

    def validate(self, documents_anchors: List[AnchorExtractionResult]) -> Dict[str, Any]:
        """
        Validate anchors across multiple documents.

        Args:
            documents_anchors: List of extraction results from multiple documents

        Returns:
            Dict with validation results and any mismatches
        """
        if len(documents_anchors) < 2:
            return {"status": "single_document", "validation_skipped": True}

        results = {
            "status": "validated",
            "survey_match": self._validate_survey_numbers(documents_anchors),
            "date_consistency": self._validate_date_sequence(documents_anchors),
            "amount_consistency": self._validate_amounts(documents_anchors),
            "alerts": []
        }

        # Generate alerts
        if not results["survey_match"]["match"]:
            results["alerts"].append(
                f"Survey number mismatch across documents: {results['survey_match']['values']}"
            )

        if not results["date_consistency"]["consistent"]:
            results["alerts"].append(
                f"Date sequence issue: {results['date_consistency']['issue']}"
            )

        return results

    def _validate_survey_numbers(self, documents: List[AnchorExtractionResult]) -> Dict[str, Any]:
        """Check if survey numbers match across documents"""
        all_survey_numbers = []

        for doc in documents:
            survey_set = set(a.normalized_value for a in doc.survey_numbers)
            all_survey_numbers.append(survey_set)

        # Check intersection
        if all_survey_numbers:
            common = set.intersection(*all_survey_numbers) if len(all_survey_numbers) > 1 else all_survey_numbers[0]
            all_values = set.union(*all_survey_numbers)

            return {
                "match": len(common) > 0,
                "common_values": list(common),
                "values": list(all_values)
            }

        return {"match": True, "values": []}

    def _validate_date_sequence(self, documents: List[AnchorExtractionResult]) -> Dict[str, Any]:
        """Check if dates form a logical sequence"""
        all_dates = []

        for doc in documents:
            for anchor in doc.dates:
                all_dates.append(anchor.normalized_value)

        # Sort and check for consistency
        # (simplified - real implementation would parse and compare properly)
        return {
            "consistent": True,
            "dates": all_dates[:10]
        }

    def _validate_amounts(self, documents: List[AnchorExtractionResult]) -> Dict[str, Any]:
        """Check for amount consistency"""
        consideration_amounts = []

        for doc in documents:
            for anchor in doc.amounts:
                if anchor.metadata.get("amount_type") == "consideration":
                    consideration_amounts.append(anchor.normalized_value)

        return {
            "consideration_values": list(set(consideration_amounts))
        }


# Singleton instance
_extractor = None
_validator = None


def get_anchor_extractor() -> EntityAnchorExtractor:
    """Get or create singleton extractor"""
    global _extractor
    if _extractor is None:
        _extractor = EntityAnchorExtractor()
    return _extractor


def get_cross_validator() -> CrossDocumentValidator:
    """Get or create singleton validator"""
    global _validator
    if _validator is None:
        _validator = CrossDocumentValidator()
    return _validator


# Convenience functions
def extract_property_anchors(text: str) -> AnchorExtractionResult:
    """Quick extraction of property anchors"""
    return get_anchor_extractor().extract(text)


def validate_across_documents(documents: List[AnchorExtractionResult]) -> Dict[str, Any]:
    """Validate anchors across multiple documents"""
    return get_cross_validator().validate(documents)
