"""
Document Classification Service for Property Opinion V2
-------------------------------------------------------
Classifies Indian legal property documents and performs legal validity checks.

Document Types Detected:
1. Sale Deed
2. Encumbrance Certificate (EC)
3. Khata Certificate/Extract
4. Tax Receipt
5. RTC (Record of Rights, Tenancy & Crops)
6. Betterment Charges Receipt
7. DC Conversion Order
8. Legal Heirship Certificate
9. CTS Extract (Mumbai/Maharashtra)
10. Mutation Order

Legal Validity Checks:
- Stamp Duty verification
- Seal Detection (Sub-Registrar)
- Signature verification
- Witness verification
- Document Number presence
- Registration Date presence

Completeness Scoring:
- Sale Deed = 50%
- EC = +25%
- Khata = +10%
- Tax Receipts = +5%
- Other docs = +2% each

Author: LegalIndia.ai
Version: 1.0.0
"""

import re
import logging
from typing import Dict, Any, List, Optional, Tuple, Set
from dataclasses import dataclass, field
from enum import Enum
from collections import defaultdict

logger = logging.getLogger(__name__)


class DocumentType(Enum):
    """Types of Indian property documents"""
    SALE_DEED = "sale_deed"
    EC = "encumbrance_certificate"
    KHATA = "khata_certificate"
    TAX_RECEIPT = "tax_receipt"
    RTC = "rtc"  # Record of Rights, Tenancy & Crops
    BETTERMENT_CHARGES = "betterment_charges"
    DC_CONVERSION = "dc_conversion"
    LEGAL_HEIRSHIP = "legal_heirship"
    CTS_EXTRACT = "cts_extract"  # Mumbai/Maharashtra
    MUTATION_ORDER = "mutation_order"
    GIFT_DEED = "gift_deed"
    PARTITION_DEED = "partition_deed"
    RELEASE_DEED = "release_deed"
    MORTGAGE_DEED = "mortgage_deed"
    LEASE_DEED = "lease_deed"
    AGREEMENT_TO_SELL = "agreement_to_sell"
    POWER_OF_ATTORNEY = "power_of_attorney"
    UNKNOWN = "unknown"


class DocumentCategory(Enum):
    """Categories for completeness scoring"""
    CRITICAL = "critical"       # Must have (Sale Deed)
    IMPORTANT = "important"     # Should have (EC, Khata)
    SUPPORTING = "supporting"   # Nice to have (Tax, RTC, etc.)


class Language(Enum):
    """Supported Indian languages"""
    ENGLISH = "en"
    KANNADA = "kn"
    HINDI = "hi"
    TELUGU = "te"
    TAMIL = "ta"
    MARATHI = "mr"
    MALAYALAM = "ml"
    BENGALI = "bn"
    GUJARATI = "gu"
    UNKNOWN = "unknown"


@dataclass
class LegalValidityCheck:
    """Result of a single legal validity check"""
    check_name: str
    passed: bool
    confidence: float
    details: str
    weight: float  # Contribution to overall validity score

    def to_dict(self) -> Dict[str, Any]:
        return {
            "check": self.check_name,
            "passed": self.passed,
            "confidence": round(self.confidence, 3),
            "details": self.details,
            "weight": self.weight
        }


@dataclass
class DocumentClassification:
    """Result of document classification"""
    document_type: DocumentType
    confidence: float
    category: DocumentCategory
    detected_language: Language
    language_confidence: float
    keywords_found: List[str]
    validity_checks: List[LegalValidityCheck]
    validity_score: float  # 0-100
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "document_type": self.document_type.value,
            "confidence": round(self.confidence, 3),
            "category": self.category.value,
            "detected_language": self.detected_language.value,
            "language_confidence": round(self.language_confidence, 3),
            "keywords_found": self.keywords_found,
            "validity_checks": [c.to_dict() for c in self.validity_checks],
            "validity_score": round(self.validity_score, 2),
            "metadata": self.metadata
        }


@dataclass
class CompletenessScore:
    """Document completeness assessment"""
    total_score: float  # 0-100
    confidence_level: str  # "high", "medium", "low"
    critical_present: List[DocumentType]
    critical_missing: List[DocumentType]
    important_present: List[DocumentType]
    important_missing: List[DocumentType]
    supporting_present: List[DocumentType]
    supporting_missing: List[DocumentType]
    can_generate_opinion: bool
    recommendation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_score": round(self.total_score, 2),
            "confidence_level": self.confidence_level,
            "critical_documents": {
                "present": [d.value for d in self.critical_present],
                "missing": [d.value for d in self.critical_missing]
            },
            "important_documents": {
                "present": [d.value for d in self.important_present],
                "missing": [d.value for d in self.important_missing]
            },
            "supporting_documents": {
                "present": [d.value for d in self.supporting_present],
                "missing": [d.value for d in self.supporting_missing]
            },
            "can_generate_opinion": self.can_generate_opinion,
            "recommendation": self.recommendation
        }


class DocumentTypeClassifier:
    """Classifies documents based on content patterns"""

    # Document type patterns
    DOCUMENT_PATTERNS = {
        DocumentType.SALE_DEED: {
            "keywords": [
                r"sale\s*deed", r"deed\s*of\s*sale", r"absolute\s*sale",
                r"vendor", r"purchaser", r"consideration",
                r"conveyance", r"transfer\s*of\s*property",
                r"విక్రయ పత్రం", r"ಮಾರಾಟ ಪತ್ರ", r"विक्रय पत्र",
                r"बिक्री विलेख"
            ],
            "weight": 1.0
        },
        DocumentType.EC: {
            "keywords": [
                r"encumbrance\s*certificate", r"ec", r"non.?encumbrance",
                r"nil\s*encumbrance", r"certificate\s*of\s*encumbrance",
                r"ಋಣಭಾರ\s*ಪ್ರಮಾಣ\s*ಪತ್ರ", r"भारग्रस्तता प्रमाणपत्र",
                r"no\s*mortgage", r"clear\s*title"
            ],
            "weight": 1.0
        },
        DocumentType.KHATA: {
            "keywords": [
                r"khata", r"katha", r"khatha", r"property\s*tax",
                r"house\s*tax", r"extract\s*of\s*khata",
                r"ಖಾತಾ", r"खाता", r"assessment\s*register"
            ],
            "weight": 0.9
        },
        DocumentType.TAX_RECEIPT: {
            "keywords": [
                r"tax\s*receipt", r"property\s*tax\s*paid",
                r"house\s*tax\s*receipt", r"payment\s*receipt",
                r"ತೆರಿಗೆ\s*ರಶೀದಿ", r"कर\s*रसीद"
            ],
            "weight": 0.8
        },
        DocumentType.RTC: {
            "keywords": [
                r"rtc", r"record\s*of\s*rights", r"pahani",
                r"7/12\s*extract", r"land\s*record",
                r"tenant", r"crops", r"cultivation",
                r"ಪಹಣಿ", r"पहानी", r"भूमि अभिलेख"
            ],
            "weight": 0.9
        },
        DocumentType.BETTERMENT_CHARGES: {
            "keywords": [
                r"betterment\s*charge", r"development\s*charge",
                r"improvement\s*charge", r"layout\s*charge"
            ],
            "weight": 0.7
        },
        DocumentType.DC_CONVERSION: {
            "keywords": [
                r"dc\s*conversion", r"land\s*use\s*change",
                r"conversion\s*order", r"agricultural\s*to\s*non",
                r"land\s*conversion", r"change\s*of\s*land\s*use"
            ],
            "weight": 0.8
        },
        DocumentType.LEGAL_HEIRSHIP: {
            "keywords": [
                r"legal\s*heir", r"heirship", r"succession",
                r"death\s*certificate", r"legal\s*representative",
                r"वारिस", r"उत्तराधिकारी", r"ಕಾನೂನು\s*ವಾರಸುದಾರ"
            ],
            "weight": 0.9
        },
        DocumentType.CTS_EXTRACT: {
            "keywords": [
                r"cts", r"city\s*survey", r"property\s*card",
                r"7/12\s*mumbai", r"maharashtra\s*land"
            ],
            "weight": 0.8
        },
        DocumentType.MUTATION_ORDER: {
            "keywords": [
                r"mutation", r"name\s*transfer", r"ownership\s*change",
                r"ಹಕ್ಕು\s*ಬದಲಾವಣೆ", r"नाम\s*परिवर्तन"
            ],
            "weight": 0.8
        },
        DocumentType.GIFT_DEED: {
            "keywords": [
                r"gift\s*deed", r"deed\s*of\s*gift", r"donee", r"donor",
                r"ದಾನ\s*ಪತ್ರ", r"दान\s*पत्र"
            ],
            "weight": 1.0
        },
        DocumentType.PARTITION_DEED: {
            "keywords": [
                r"partition\s*deed", r"family\s*settlement",
                r"division\s*deed", r"ಭಾಗ\s*ಪತ್ರ", r"बंटवारा"
            ],
            "weight": 1.0
        },
        DocumentType.RELEASE_DEED: {
            "keywords": [
                r"release\s*deed", r"relinquishment",
                r"ಬಿಡುಗಡೆ\s*ಪತ್ರ", r"त्याग\s*पत्र"
            ],
            "weight": 1.0
        },
        DocumentType.MORTGAGE_DEED: {
            "keywords": [
                r"mortgage\s*deed", r"hypothecation", r"charge\s*on\s*property",
                r"ಅಡಮಾನ\s*ಪತ್ರ", r"बंधक\s*पत्र"
            ],
            "weight": 1.0
        },
        DocumentType.AGREEMENT_TO_SELL: {
            "keywords": [
                r"agreement\s*to\s*sell", r"sale\s*agreement",
                r"memorandum\s*of\s*understanding", r"mou",
                r"ಮಾರಾಟ\s*ಒಪ್ಪಂದ", r"बिक्री\s*करार"
            ],
            "weight": 0.9
        },
        DocumentType.POWER_OF_ATTORNEY: {
            "keywords": [
                r"power\s*of\s*attorney", r"poa", r"gpa",
                r"ಮುಖತ್ಯಾರ\s*ನಾಮೆ", r"मुख्तारनामा"
            ],
            "weight": 0.9
        }
    }

    # Document category mapping
    CATEGORY_MAP = {
        DocumentType.SALE_DEED: DocumentCategory.CRITICAL,
        DocumentType.GIFT_DEED: DocumentCategory.CRITICAL,
        DocumentType.PARTITION_DEED: DocumentCategory.CRITICAL,
        DocumentType.RELEASE_DEED: DocumentCategory.CRITICAL,
        DocumentType.EC: DocumentCategory.IMPORTANT,
        DocumentType.KHATA: DocumentCategory.IMPORTANT,
        DocumentType.TAX_RECEIPT: DocumentCategory.SUPPORTING,
        DocumentType.RTC: DocumentCategory.SUPPORTING,
        DocumentType.BETTERMENT_CHARGES: DocumentCategory.SUPPORTING,
        DocumentType.DC_CONVERSION: DocumentCategory.SUPPORTING,
        DocumentType.LEGAL_HEIRSHIP: DocumentCategory.SUPPORTING,
        DocumentType.CTS_EXTRACT: DocumentCategory.SUPPORTING,
        DocumentType.MUTATION_ORDER: DocumentCategory.SUPPORTING,
        DocumentType.MORTGAGE_DEED: DocumentCategory.IMPORTANT,
        DocumentType.AGREEMENT_TO_SELL: DocumentCategory.SUPPORTING,
        DocumentType.POWER_OF_ATTORNEY: DocumentCategory.SUPPORTING,
        DocumentType.UNKNOWN: DocumentCategory.SUPPORTING
    }

    def classify(self, text: str) -> DocumentClassification:
        """
        Classify document type based on content.

        Args:
            text: OCR text from document

        Returns:
            DocumentClassification with type and confidence
        """
        text_lower = text.lower()
        scores = {}
        keywords_found = {}

        # Score each document type
        for doc_type, config in self.DOCUMENT_PATTERNS.items():
            matches = []
            for pattern in config["keywords"]:
                if re.search(pattern, text_lower, re.IGNORECASE):
                    matches.append(pattern)

            if matches:
                # Score based on number of matches and weight
                score = (len(matches) / len(config["keywords"])) * config["weight"]
                scores[doc_type] = score
                keywords_found[doc_type] = matches

        # Get best match
        if scores:
            best_type = max(scores, key=scores.get)
            best_score = scores[best_type]
        else:
            best_type = DocumentType.UNKNOWN
            best_score = 0.0

        # Detect language
        language, lang_confidence = self._detect_language(text)

        # Get category
        category = self.CATEGORY_MAP.get(best_type, DocumentCategory.SUPPORTING)

        return DocumentClassification(
            document_type=best_type,
            confidence=best_score,
            category=category,
            detected_language=language,
            language_confidence=lang_confidence,
            keywords_found=keywords_found.get(best_type, []),
            validity_checks=[],  # Filled by LegalValidityChecker
            validity_score=0.0
        )

    def _detect_language(self, text: str) -> Tuple[Language, float]:
        """Detect primary language of document"""
        # Unicode range-based detection
        lang_scores = defaultdict(int)

        for char in text:
            code = ord(char)

            # Devanagari (Hindi, Marathi)
            if 0x0900 <= code <= 0x097F:
                lang_scores[Language.HINDI] += 1

            # Kannada
            elif 0x0C80 <= code <= 0x0CFF:
                lang_scores[Language.KANNADA] += 1

            # Telugu
            elif 0x0C00 <= code <= 0x0C7F:
                lang_scores[Language.TELUGU] += 1

            # Tamil
            elif 0x0B80 <= code <= 0x0BFF:
                lang_scores[Language.TAMIL] += 1

            # Malayalam
            elif 0x0D00 <= code <= 0x0D7F:
                lang_scores[Language.MALAYALAM] += 1

            # Bengali
            elif 0x0980 <= code <= 0x09FF:
                lang_scores[Language.BENGALI] += 1

            # Gujarati
            elif 0x0A80 <= code <= 0x0AFF:
                lang_scores[Language.GUJARATI] += 1

            # Basic Latin (English)
            elif 0x0041 <= code <= 0x007A:
                lang_scores[Language.ENGLISH] += 1

        if not lang_scores:
            return Language.UNKNOWN, 0.0

        total = sum(lang_scores.values())
        best_lang = max(lang_scores, key=lang_scores.get)
        confidence = lang_scores[best_lang] / total if total > 0 else 0

        return best_lang, confidence


class LegalValidityChecker:
    """Checks legal validity markers in documents"""

    # Validity check weights
    VALIDITY_WEIGHTS = {
        "stamp_duty": 0.25,
        "seal_detection": 0.30,
        "signatures": 0.15,
        "witnesses": 0.10,
        "document_number": 0.10,
        "registration_date": 0.10
    }

    def check_validity(self, text: str, doc_type: DocumentType) -> List[LegalValidityCheck]:
        """
        Perform legal validity checks on document.

        Args:
            text: OCR text
            doc_type: Classified document type

        Returns:
            List of LegalValidityCheck results
        """
        checks = []

        # Stamp Duty Check
        stamp_check = self._check_stamp_duty(text)
        checks.append(stamp_check)

        # Seal Detection
        seal_check = self._check_seal(text)
        checks.append(seal_check)

        # Signature Check
        sig_check = self._check_signatures(text)
        checks.append(sig_check)

        # Witness Check (only for deeds)
        if doc_type in [DocumentType.SALE_DEED, DocumentType.GIFT_DEED, DocumentType.PARTITION_DEED]:
            witness_check = self._check_witnesses(text)
            checks.append(witness_check)

        # Document Number
        doc_num_check = self._check_document_number(text)
        checks.append(doc_num_check)

        # Registration Date
        reg_date_check = self._check_registration_date(text)
        checks.append(reg_date_check)

        return checks

    def _check_stamp_duty(self, text: str) -> LegalValidityCheck:
        """Check for stamp duty payment evidence"""
        patterns = [
            r"stamp\s*duty\s*(?:paid|rs\.?|₹)",
            r"challan", r"e.?challan",
            r"stamp\s*paper", r"non.?judicial",
            r"ಮುದ್ರಾಂಕ\s*ಶುಲ್ಕ", r"स्टाम्प\s*शुल्क",
            r"franking", r"adjudication"
        ]

        text_lower = text.lower()
        matches = sum(1 for p in patterns if re.search(p, text_lower))

        passed = matches >= 2
        confidence = min(matches / 3, 1.0)

        return LegalValidityCheck(
            check_name="stamp_duty",
            passed=passed,
            confidence=confidence,
            details=f"Found {matches} stamp duty indicators",
            weight=self.VALIDITY_WEIGHTS["stamp_duty"]
        )

    def _check_seal(self, text: str) -> LegalValidityCheck:
        """Check for Sub-Registrar seal indication"""
        patterns = [
            r"sub.?registrar", r"sro", r"sr\s*office",
            r"registrar\s*office", r"registered\s*at",
            r"ಉಪ\s*ನೋಂದಣಾಧಿಕಾರಿ", r"उप\s*निबंधक",
            r"registration\s*number", r"book\s*no",
            r"volume\s*no", r"page\s*no"
        ]

        text_lower = text.lower()
        matches = sum(1 for p in patterns if re.search(p, text_lower))

        passed = matches >= 2
        confidence = min(matches / 4, 1.0)

        return LegalValidityCheck(
            check_name="seal_detection",
            passed=passed,
            confidence=confidence,
            details=f"Found {matches} registration/seal indicators",
            weight=self.VALIDITY_WEIGHTS["seal_detection"]
        )

    def _check_signatures(self, text: str) -> LegalValidityCheck:
        """Check for signature indicators"""
        patterns = [
            r"signature", r"signed\s*by", r"thumb\s*impression",
            r"executed\s*by", r"signed\s*and\s*delivered",
            r"ಸಹಿ", r"हस्ताक्षर"
        ]

        text_lower = text.lower()
        matches = sum(1 for p in patterns if re.search(p, text_lower))

        passed = matches >= 1
        confidence = min(matches / 2, 1.0)

        return LegalValidityCheck(
            check_name="signatures",
            passed=passed,
            confidence=confidence,
            details=f"Found {matches} signature indicators",
            weight=self.VALIDITY_WEIGHTS["signatures"]
        )

    def _check_witnesses(self, text: str) -> LegalValidityCheck:
        """Check for witness attestation"""
        patterns = [
            r"witness", r"witnessed\s*by", r"attesting\s*witness",
            r"ಸಾಕ್ಷಿ", r"गवाह", r"attestor"
        ]

        text_lower = text.lower()
        matches = sum(1 for p in patterns if re.search(p, text_lower))

        passed = matches >= 1
        confidence = min(matches / 2, 1.0)

        return LegalValidityCheck(
            check_name="witnesses",
            passed=passed,
            confidence=confidence,
            details=f"Found {matches} witness indicators",
            weight=self.VALIDITY_WEIGHTS["witnesses"]
        )

    def _check_document_number(self, text: str) -> LegalValidityCheck:
        """Check for document/registration number"""
        patterns = [
            r"(?:doc(?:ument)?|deed|reg(?:istration)?)\s*(?:no\.?|number)\s*[:=]?\s*\d+",
            r"\d+[-/]\d+[-/]?\d*", r"book\s*\d+", r"volume\s*\d+"
        ]

        text_lower = text.lower()
        matches = sum(1 for p in patterns if re.search(p, text_lower))

        passed = matches >= 1
        confidence = min(matches / 2, 1.0)

        return LegalValidityCheck(
            check_name="document_number",
            passed=passed,
            confidence=confidence,
            details=f"Found {matches} document number patterns",
            weight=self.VALIDITY_WEIGHTS["document_number"]
        )

    def _check_registration_date(self, text: str) -> LegalValidityCheck:
        """Check for registration date"""
        patterns = [
            r"(?:registered|executed|dated)\s*(?:on)?\s*\d{1,2}[-/\.]\d{1,2}[-/\.]\d{2,4}",
            r"date\s*of\s*(?:registration|execution)",
            r"ನೋಂದಣಿ\s*ದಿನಾಂಕ", r"पंजीकरण\s*दिनांक"
        ]

        text_lower = text.lower()
        matches = sum(1 for p in patterns if re.search(p, text_lower))

        passed = matches >= 1
        confidence = min(matches / 2, 1.0)

        return LegalValidityCheck(
            check_name="registration_date",
            passed=passed,
            confidence=confidence,
            details=f"Found {matches} date indicators",
            weight=self.VALIDITY_WEIGHTS["registration_date"]
        )


class CompletenessScorer:
    """
    Calculates document completeness score based on presence of documents.

    Scoring as specified:
    - Sale Deed = 50%
    - EC = +25%
    - Khata = +10%
    - Tax Receipts = +5%
    - Other docs = +2% each
    """

    # Score weights by document type
    SCORE_WEIGHTS = {
        # Critical documents
        DocumentType.SALE_DEED: 50,
        DocumentType.GIFT_DEED: 50,  # Alternative to Sale Deed
        DocumentType.PARTITION_DEED: 50,
        DocumentType.RELEASE_DEED: 50,

        # Important documents
        DocumentType.EC: 25,
        DocumentType.KHATA: 10,
        DocumentType.MORTGAGE_DEED: 5,

        # Supporting documents
        DocumentType.TAX_RECEIPT: 5,
        DocumentType.RTC: 2,
        DocumentType.BETTERMENT_CHARGES: 2,
        DocumentType.DC_CONVERSION: 2,
        DocumentType.LEGAL_HEIRSHIP: 2,
        DocumentType.CTS_EXTRACT: 2,
        DocumentType.MUTATION_ORDER: 2,
        DocumentType.AGREEMENT_TO_SELL: 2,
        DocumentType.POWER_OF_ATTORNEY: 2
    }

    # Required documents for categories
    CRITICAL_DOCS = {DocumentType.SALE_DEED, DocumentType.GIFT_DEED, DocumentType.PARTITION_DEED, DocumentType.RELEASE_DEED}
    IMPORTANT_DOCS = {DocumentType.EC, DocumentType.KHATA}
    SUPPORTING_DOCS = {DocumentType.TAX_RECEIPT, DocumentType.RTC, DocumentType.BETTERMENT_CHARGES,
                       DocumentType.DC_CONVERSION, DocumentType.LEGAL_HEIRSHIP, DocumentType.CTS_EXTRACT,
                       DocumentType.MUTATION_ORDER}

    def calculate_score(self, classified_docs: List[DocumentClassification]) -> CompletenessScore:
        """
        Calculate completeness score from classified documents.

        Args:
            classified_docs: List of classified documents

        Returns:
            CompletenessScore with detailed breakdown
        """
        present_types = set(doc.document_type for doc in classified_docs)

        # Calculate score
        total_score = 0

        # Check for critical document (only count one)
        has_critical = False
        for doc_type in self.CRITICAL_DOCS:
            if doc_type in present_types:
                total_score += 50
                has_critical = True
                break

        # Add important document scores
        if DocumentType.EC in present_types:
            total_score += 25
        if DocumentType.KHATA in present_types:
            total_score += 10

        # Add supporting document scores
        for doc_type in present_types:
            if doc_type in self.SUPPORTING_DOCS:
                total_score += self.SCORE_WEIGHTS.get(doc_type, 2)

        # Cap at 100
        total_score = min(total_score, 100)

        # Categorize present and missing
        critical_present = [d for d in present_types if d in self.CRITICAL_DOCS]
        critical_missing = [d for d in self.CRITICAL_DOCS if d not in present_types]

        important_present = [d for d in present_types if d in self.IMPORTANT_DOCS]
        important_missing = [d for d in self.IMPORTANT_DOCS if d not in present_types]

        supporting_present = [d for d in present_types if d in self.SUPPORTING_DOCS]
        supporting_missing = [d for d in self.SUPPORTING_DOCS if d not in present_types]

        # Determine confidence level
        if total_score >= 90:
            confidence_level = "high"
        elif total_score >= 75:
            confidence_level = "medium"
        else:
            confidence_level = "low"

        # Can generate opinion if we have at least a critical document
        can_generate = has_critical

        # Generate recommendation
        recommendation = self._generate_recommendation(
            total_score, has_critical, important_present, important_missing
        )

        return CompletenessScore(
            total_score=total_score,
            confidence_level=confidence_level,
            critical_present=critical_present,
            critical_missing=critical_missing if not has_critical else [],
            important_present=important_present,
            important_missing=important_missing,
            supporting_present=supporting_present,
            supporting_missing=supporting_missing,
            can_generate_opinion=can_generate,
            recommendation=recommendation
        )

    def _generate_recommendation(
        self,
        score: float,
        has_critical: bool,
        important_present: List[DocumentType],
        important_missing: List[DocumentType]
    ) -> str:
        """Generate recommendation based on completeness"""
        if not has_critical:
            return "CRITICAL: Sale Deed or equivalent title document is MISSING. Cannot provide full assessment."

        if score >= 90:
            return "All critical and most important documents present. Suitable for transaction."

        if score >= 75:
            missing = [d.value for d in important_missing]
            return f"Acceptable document set with minor gaps. Consider obtaining: {', '.join(missing)}"

        if score >= 50:
            missing = [d.value for d in important_missing]
            return f"Basic documents present but gaps exist. Strongly recommend obtaining: {', '.join(missing)}"

        return "Significant documentation gaps. Additional documents recommended before proceeding."


class DocumentClassifier:
    """
    Main document classifier combining type detection, validity checking, and completeness scoring.
    """

    def __init__(self):
        self.type_classifier = DocumentTypeClassifier()
        self.validity_checker = LegalValidityChecker()
        self.completeness_scorer = CompletenessScorer()

    def classify_document(self, text: str) -> DocumentClassification:
        """
        Classify a single document.

        Args:
            text: OCR text from document

        Returns:
            DocumentClassification with type, validity, and metadata
        """
        # Get document type
        classification = self.type_classifier.classify(text)

        # Run validity checks
        validity_checks = self.validity_checker.check_validity(
            text, classification.document_type
        )

        # Calculate validity score
        validity_score = sum(
            check.weight * 100 if check.passed else 0
            for check in validity_checks
        )

        # Update classification
        classification.validity_checks = validity_checks
        classification.validity_score = validity_score

        return classification

    def classify_documents(self, documents: List[Dict[str, str]]) -> Dict[str, Any]:
        """
        Classify multiple documents and calculate completeness.

        Args:
            documents: List of {"id": str, "text": str}

        Returns:
            Dict with classifications and completeness score
        """
        classifications = []

        for doc in documents:
            classification = self.classify_document(doc.get("text", ""))
            classification.metadata["document_id"] = doc.get("id")
            classifications.append(classification)

        # Calculate completeness
        completeness = self.completeness_scorer.calculate_score(classifications)

        return {
            "classifications": [c.to_dict() for c in classifications],
            "completeness": completeness.to_dict(),
            "summary": {
                "total_documents": len(documents),
                "document_types": [c.document_type.value for c in classifications],
                "overall_validity": sum(c.validity_score for c in classifications) / len(classifications) if classifications else 0,
                "can_generate_opinion": completeness.can_generate_opinion
            }
        }


# Singleton instance
_classifier = None


def get_document_classifier() -> DocumentClassifier:
    """Get or create singleton classifier"""
    global _classifier
    if _classifier is None:
        _classifier = DocumentClassifier()
    return _classifier


# Convenience functions
def classify_document(text: str) -> DocumentClassification:
    """Quick document classification"""
    return get_document_classifier().classify_document(text)


def classify_documents(documents: List[Dict[str, str]]) -> Dict[str, Any]:
    """Classify multiple documents with completeness scoring"""
    return get_document_classifier().classify_documents(documents)


def get_completeness_score(doc_types: List[DocumentType]) -> CompletenessScore:
    """Get completeness score for a set of document types"""
    # Create mock classifications
    classifications = [
        DocumentClassification(
            document_type=dt,
            confidence=1.0,
            category=DocumentCategory.CRITICAL,
            detected_language=Language.ENGLISH,
            language_confidence=1.0,
            keywords_found=[],
            validity_checks=[],
            validity_score=100
        )
        for dt in doc_types
    ]
    return get_document_classifier().completeness_scorer.calculate_score(classifications)
