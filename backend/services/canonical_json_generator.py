"""
Canonical JSON Generator
Single Source of Truth for Legal Documents
Version: 1.0
Date: November 8, 2025

Core principle: Raw OCR → Structured Canonical JSON → Deterministic Opinions
"""

import json
import re
import logging
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime
from dataclasses import dataclass, asdict

logger = logging.getLogger(__name__)


@dataclass
class CanonicalDocument:
    """Standardized document structure - single source of truth"""
    
    # Document identification
    document_hash: str
    document_type: str  # SALEDEED, EC, TAX, etc.
    detected_language: str
    script: str  # Latin, Kannada, etc.
    
    # Property details
    survey_no: Optional[str] = None
    extent_sqft: Optional[float] = None
    extent_acres: Optional[float] = None
    location: Optional[str] = None
    boundaries: Optional[Dict[str, str]] = None
    
    # Ownership details
    owner: Optional[str] = None
    previous_owners: Optional[List[str]] = None
    heirs: Optional[List[str]] = None
    
    # Transaction details
    sale_consideration: Optional[float] = None
    sale_date: Optional[str] = None
    registration_date: Optional[str] = None
    registration_number: Optional[str] = None
    
    # Official references
    bda_ref: Optional[str] = None
    ec_ref: Optional[str] = None
    tax_receipts: Optional[List[str]] = None
    mutation_ref: Optional[str] = None
    rtc_ref: Optional[str] = None
    
    # Risk indicators
    encumbrances: Optional[List[str]] = None
    pending_litigation: Optional[bool] = None
    title_defects: Optional[List[str]] = None
    
    # Metadata
    completeness_score: float = 0.0  # 0-1 scale
    confidence_score: float = 0.0    # 0-1 scale
    risk_level: Optional[str] = None  # Low, Medium, High
    
    # Provenance
    created_at: str = ""
    ocr_method: str = ""
    ocr_stability: float = 0.0
    
    # Raw OCR text (for template usage)
    raw_ocr_text: Optional[str] = None
    
    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        return asdict(self)


class CanonicalJSONGenerator:
    """
    Generates deterministic canonical JSON from OCR output
    Eliminates randomness through normalization and validation
    """
    
    def __init__(self, workspace_dir: str = "./workspace"):
        self.workspace_dir = Path(workspace_dir)
    
    def generate_canonical_json(self, ocr_text: str, doc_hash: str, 
                               document_type: str = "UNKNOWN") -> CanonicalDocument:
        """
        Transform raw OCR text into canonical JSON structure
        
        Process:
        1. Detect language and script
        2. Extract structured fields
        3. Normalize values
        4. Calculate completeness
        5. Return deterministic structure
        """
        logger.info(f"Generating canonical JSON for {doc_hash}")
        
        # 1. Detect language
        detected_language, script = self._detect_language(ocr_text)
        
        # 2. Extract fields
        extracted_data = self._extract_fields(ocr_text, document_type)
        
        # 3. Create canonical structure
        canonical = CanonicalDocument(
            document_hash=doc_hash,
            document_type=document_type,
            detected_language=detected_language,
            script=script,
            **extracted_data,
            created_at=datetime.utcnow().isoformat(),
            ocr_method="dual_ocr_majority_voting"
        )
        
        # 4. Calculate scores
        canonical.completeness_score = self._calculate_completeness(canonical)
        canonical.confidence_score = self._calculate_confidence(canonical)
        
        logger.info(f"Canonical JSON generated: {canonical.completeness_score:.2f} complete")
        
        return canonical
    
    def _detect_language(self, text: str) -> tuple[str, str]:
        """
        Detect document language and script
        """
        # Kannada detection
        if any(char in text for char in "ಅಆಇಈಉಊಋಎಏಐಒಓಔಕಖಗಘಙಚಛಜಝಞಟಠಡಢಣತಥದಧನಪಫಬಭಮಯರಲವಶಷಸಹಳ"):
            return "Kannada", "Kannada"
        
        # Hindi detection
        if any(char in text for char in "अआइईउऊऋएऐओऔकखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह"):
            return "Hindi", "Devanagari"
        
        # Tamil detection
        if any(char in text for char in "அஆஇஈஉஊஎஏஐஒஓஔகஙசஞடணதநனபமயரலவழளறன"):
            return "Tamil", "Tamil"
        
        # Telugu detection
        if any(char in text for char in "అఆఇఈఉఊఋఎఏఐఒఓఔకఖగఘఙచఛజఝఞటఠడఢణతథదధనపఫబభమయరలవశషసహళ"):
            return "Telugu", "Telugu"
        
        # Default to English
        return "English", "Latin"
    
    def _extract_fields(self, text: str, doc_type: str) -> Dict[str, Any]:
        """
        Extract structured fields from OCR text
        Uses regex patterns and keyword matching
        """
        extracted = {}
        
        # Survey number extraction
        survey_match = re.search(r"Survey\s+No\.?\s*:?\s*(\d+[/\d]*)", text, re.IGNORECASE)
        if survey_match:
            extracted["survey_no"] = survey_match.group(1)
        
        # Extent/Area extraction
        sqft_match = re.search(r"(\d+[\d,]*)\s*(sq\.?\s*ft|square\s+feet)", text, re.IGNORECASE)
        if sqft_match:
            sqft_str = sqft_match.group(1).replace(",", "")
            extracted["extent_sqft"] = float(sqft_str)
        
        acres_match = re.search(r"(\d+\.?\d*)\s*acres?", text, re.IGNORECASE)
        if acres_match:
            extracted["extent_acres"] = float(acres_match.group(1))
        
        # Owner extraction
        owner_match = re.search(r"(?:owner|vendor|seller)[\s:]+([A-Z][a-zA-Z\s]+?)(?:\n|,|\s+son)", text, re.IGNORECASE)
        if owner_match:
            extracted["owner"] = owner_match.group(1).strip()
        
        # Sale consideration
        consideration_match = re.search(r"(?:consideration|sale\s+value|price)[\s:]+Rs\.?\s*([\d,]+)", text, re.IGNORECASE)
        if consideration_match:
            amount_str = consideration_match.group(1).replace(",", "")
            extracted["sale_consideration"] = float(amount_str)
        
        # BDA reference
        bda_match = re.search(r"BDA[-\s]*([\d-]+)", text, re.IGNORECASE)
        if bda_match:
            extracted["bda_ref"] = f"BDA-{bda_match.group(1)}"
        
        # Tax receipts (extract dates)
        tax_dates = re.findall(r"\d{2}/\d{2}/\d{4}", text)
        if tax_dates:
            extracted["tax_receipts"] = tax_dates[:5]  # Max 5
        
        # Encumbrances detection
        if "encumbrance" in text.lower() or "mortgage" in text.lower():
            encumbrance_matches = re.findall(r"(?:mortgage|lien|charge)[\s:]+([\w\s]+?)(?:\n|\.)", text, re.IGNORECASE)
            if encumbrance_matches:
                extracted["encumbrances"] = [e.strip() for e in encumbrance_matches[:3]]
        
        # Heirs extraction
        heir_keywords = ["heir", "legal representative", "successor"]
        if any(kw in text.lower() for kw in heir_keywords):
            heir_names = re.findall(r"(?:heir|successor)[\s:]+([A-Z][a-zA-Z\s]+?)(?:\n|,|and)", text, re.IGNORECASE)
            if heir_names:
                extracted["heirs"] = [h.strip() for h in heir_names[:10]]
        
        return extracted
    
    def _calculate_completeness(self, canonical: CanonicalDocument) -> float:
        """
        Calculate data completeness score (0-1)
        
        Essential fields checklist:
        - Survey number
        - Owner
        - Extent
        - Location
        - Transaction details
        - Official references
        """
        essential_fields = [
            canonical.survey_no,
            canonical.owner,
            canonical.extent_sqft or canonical.extent_acres,
            canonical.sale_consideration,
            canonical.bda_ref or canonical.ec_ref,
            canonical.tax_receipts
        ]
        
        filled_count = sum(1 for field in essential_fields if field)
        total_count = len(essential_fields)
        
        return filled_count / total_count
    
    def _calculate_confidence(self, canonical: CanonicalDocument) -> float:
        """
        Calculate confidence score based on data quality
        """
        confidence = 0.7  # Base confidence
        
        # Boost for key fields
        if canonical.survey_no:
            confidence += 0.05
        if canonical.owner:
            confidence += 0.05
        if canonical.bda_ref or canonical.ec_ref:
            confidence += 0.1
        if canonical.tax_receipts:
            confidence += 0.05
        if canonical.extent_sqft or canonical.extent_acres:
            confidence += 0.05
        
        return min(confidence, 1.0)
    
    def save_canonical_json(self, client_id: str, canonical: CanonicalDocument) -> str:
        """
        Save canonical JSON to ai_data/canonical/{hash}.json
        """
        canonical_dir = self.workspace_dir / f"clients/{client_id}/ai_data/canonical"
        canonical_dir.mkdir(parents=True, exist_ok=True)
        
        canonical_path = canonical_dir / f"{canonical.document_hash}.json"
        
        with open(canonical_path, 'w') as f:
            json.dump(canonical.to_dict(), f, indent=2)
        
        logger.info(f"Saved canonical JSON: {canonical_path}")
        return str(canonical_path)
    
    def load_canonical_json(self, client_id: str, doc_hash: str) -> Optional[CanonicalDocument]:
        """
        Load cached canonical JSON
        """
        canonical_path = self.workspace_dir / f"clients/{client_id}/ai_data/canonical/{doc_hash}.json"
        
        if not canonical_path.exists():
            return None
        
        try:
            with open(canonical_path, 'r') as f:
                data = json.load(f)
            
            return CanonicalDocument(**data)
            
        except Exception as e:
            logger.error(f"Failed to load canonical JSON: {e}")
            return None
    
    def merge_canonical_jsons(self, canonicals: List[CanonicalDocument]) -> CanonicalDocument:
        """
        Merge multiple canonical JSONs from document fragments
        Used when one PDF contains multiple document types
        """
        if not canonicals:
            raise ValueError("No canonicals to merge")
        
        if len(canonicals) == 1:
            return canonicals[0]
        
        # Start with first document
        merged = canonicals[0]
        
        # Merge fields from other documents
        for canon in canonicals[1:]:
            # Merge lists
            if canon.heirs and merged.heirs:
                merged.heirs = list(set(merged.heirs + canon.heirs))
            elif canon.heirs:
                merged.heirs = canon.heirs
            
            if canon.encumbrances and merged.encumbrances:
                merged.encumbrances = list(set(merged.encumbrances + canon.encumbrances))
            elif canon.encumbrances:
                merged.encumbrances = canon.encumbrances
            
            if canon.tax_receipts and merged.tax_receipts:
                merged.tax_receipts = list(set(merged.tax_receipts + canon.tax_receipts))
            elif canon.tax_receipts:
                merged.tax_receipts = canon.tax_receipts
            
            # Fill missing fields
            if not merged.survey_no and canon.survey_no:
                merged.survey_no = canon.survey_no
            if not merged.bda_ref and canon.bda_ref:
                merged.bda_ref = canon.bda_ref
            if not merged.ec_ref and canon.ec_ref:
                merged.ec_ref = canon.ec_ref
        
        # Recalculate scores
        merged.completeness_score = self._calculate_completeness(merged)
        merged.confidence_score = self._calculate_confidence(merged)
        
        logger.info(f"Merged {len(canonicals)} canonical JSONs")
        
        return merged


# Singleton instance
_canonical_generator = None

def get_canonical_generator() -> CanonicalJSONGenerator:
    """Get singleton instance"""
    global _canonical_generator
    if _canonical_generator is None:
        _canonical_generator = CanonicalJSONGenerator()
    return _canonical_generator



