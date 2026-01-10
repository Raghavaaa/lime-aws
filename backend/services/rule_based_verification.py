"""
Rule-Based Verification Layer
Deterministic logic applied before LLM processing
Version: 1.0
Date: November 8, 2025

Core principle: Verify data completeness and calculate risk BEFORE AI generation
"""

import json
import logging
from pathlib import Path
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict
from datetime import datetime

from services.canonical_json_generator import CanonicalDocument

logger = logging.getLogger(__name__)


@dataclass
class VerificationResult:
    """Deterministic verification output"""
    
    # Completeness
    completeness_score: float  # 0-1 scale
    categories_present: int
    categories_total: int
    missing_categories: List[str]
    
    # Risk assessment
    risk_level: str  # Low, Medium, High, Critical
    risk_factors: List[str]
    risk_score: float  # 0-100 scale
    
    # Confidence
    confidence_level: str  # High (>90%), Medium (70-90%), Low (<70%)
    confidence_score: float  # 0-100 scale
    
    # Weighted scoring
    weighted_score: float  # Overall document quality (0-100)
    
    # Flags
    requires_attention: bool
    critical_issues: List[str]
    warnings: List[str]
    
    # Metadata
    verified_at: str
    verification_version: str = "1.0"
    
    def to_dict(self) -> Dict:
        return asdict(self)


class RuleBasedVerification:
    """
    Apply deterministic rules to canonical JSON
    No LLM involved - pure logic
    """
    
    def __init__(self, workspace_dir: str = "./workspace"):
        self.workspace_dir = Path(workspace_dir)
        self.verification_version = "1.0"
    
    def verify_document(self, canonical: CanonicalDocument) -> VerificationResult:
        """
        Apply complete verification ruleset
        
        Checks:
        1. Data completeness (8 categories)
        2. Risk factors (EC, litigation, encumbrances)
        3. Document validity (dates, references)
        4. Confidence scoring
        """
        logger.info(f"Verifying document {canonical.document_hash}")
        
        # 1. Check completeness
        completeness, missing = self._check_completeness(canonical)
        
        # 2. Assess risk
        risk_level, risk_factors, risk_score = self._assess_risk(canonical)
        
        # 3. Calculate confidence
        confidence_level, confidence_score = self._calculate_confidence(canonical, completeness)
        
        # 4. Detect critical issues
        critical_issues, warnings = self._detect_issues(canonical)
        
        # 5. Calculate weighted score
        weighted_score = self._calculate_weighted_score(
            completeness, risk_score, confidence_score
        )
        
        # 6. Determine if requires attention
        requires_attention = (
            risk_level in ["High", "Critical"] or
            len(critical_issues) > 0 or
            completeness < 0.5
        )
        
        result = VerificationResult(
            completeness_score=completeness,
            categories_present=8 - len(missing),
            categories_total=8,
            missing_categories=missing,
            risk_level=risk_level,
            risk_factors=risk_factors,
            risk_score=risk_score,
            confidence_level=confidence_level,
            confidence_score=confidence_score,
            weighted_score=weighted_score,
            requires_attention=requires_attention,
            critical_issues=critical_issues,
            warnings=warnings,
            verified_at=datetime.utcnow().isoformat()
        )
        
        logger.info(f"Verification complete: {risk_level} risk, {completeness:.2f} complete")
        
        return result
    
    def _check_completeness(self, canonical: CanonicalDocument) -> tuple[float, List[str]]:
        """
        Check 8 essential categories
        
        Categories:
        1. Property identification (survey_no, location)
        2. Extent/Area (sqft or acres)
        3. Ownership (owner, heirs)
        4. Transaction (consideration, dates)
        5. Registration (registration_number, date)
        6. Official references (BDA, EC)
        7. Tax records (tax_receipts)
        8. Encumbrance status
        """
        categories = {
            "property_identification": bool(canonical.survey_no and canonical.location),
            "extent": bool(canonical.extent_sqft or canonical.extent_acres),
            "ownership": bool(canonical.owner),
            "transaction": bool(canonical.sale_consideration and canonical.sale_date),
            "registration": bool(canonical.registration_number or canonical.registration_date),
            "official_refs": bool(canonical.bda_ref or canonical.ec_ref),
            "tax_records": bool(canonical.tax_receipts and len(canonical.tax_receipts) > 0),
            "encumbrance_status": canonical.encumbrances is not None  # Even if empty list, it's checked
        }
        
        present_count = sum(categories.values())
        total_count = len(categories)
        
        missing = [name for name, present in categories.items() if not present]
        
        completeness = present_count / total_count
        
        return completeness, missing
    
    def _assess_risk(self, canonical: CanonicalDocument) -> tuple[str, List[str], float]:
        """
        Assess risk level using deterministic rules
        
        Risk factors:
        - Missing EC (High risk)
        - Pending litigation (Critical)
        - Encumbrances present (Medium-High)
        - Missing heirship certificate (Medium)
        - No mutation/RTC (Medium)
        - Incomplete data (varies)
        """
        risk_factors = []
        risk_score = 0.0
        
        # Critical risks
        if canonical.pending_litigation:
            risk_factors.append("Pending litigation detected")
            risk_score += 40
        
        # High risks
        if not canonical.ec_ref:
            risk_factors.append("Encumbrance Certificate missing")
            risk_score += 25
        
        if canonical.encumbrances and len(canonical.encumbrances) > 0:
            risk_factors.append(f"{len(canonical.encumbrances)} encumbrance(s) present")
            risk_score += 20
        
        if canonical.title_defects and len(canonical.title_defects) > 0:
            risk_factors.append(f"{len(canonical.title_defects)} title defect(s)")
            risk_score += 15
        
        # Medium risks
        if not canonical.heirs and "heir" in canonical.document_type.lower():
            risk_factors.append("Heirship certificate required but not provided")
            risk_score += 15
        
        if not canonical.mutation_ref and not canonical.rtc_ref:
            risk_factors.append("No mutation or RTC record")
            risk_score += 10
        
        if not canonical.tax_receipts:
            risk_factors.append("Tax receipts not provided")
            risk_score += 10
        
        # Low risks
        if not canonical.bda_ref:
            risk_factors.append("BDA approval not found")
            risk_score += 5
        
        # Determine risk level
        if risk_score >= 40:
            risk_level = "Critical"
        elif risk_score >= 25:
            risk_level = "High"
        elif risk_score >= 10:
            risk_level = "Medium"
        else:
            risk_level = "Low"
        
        return risk_level, risk_factors, risk_score
    
    def _calculate_confidence(self, canonical: CanonicalDocument, 
                            completeness: float) -> tuple[str, float]:
        """
        Calculate confidence in document analysis
        """
        confidence_score = 50.0  # Base
        
        # Boost for completeness
        confidence_score += completeness * 30
        
        # Boost for key fields
        if canonical.survey_no:
            confidence_score += 5
        if canonical.owner:
            confidence_score += 5
        if canonical.ec_ref:
            confidence_score += 10
        if canonical.tax_receipts:
            confidence_score += 5
        if canonical.bda_ref:
            confidence_score += 5
        
        # Penalty for issues
        if canonical.pending_litigation:
            confidence_score -= 10
        if canonical.encumbrances:
            confidence_score -= 5
        
        confidence_score = max(0, min(100, confidence_score))
        
        # Determine level
        if confidence_score >= 90:
            confidence_level = "High"
        elif confidence_score >= 70:
            confidence_level = "Medium"
        else:
            confidence_level = "Low"
        
        return confidence_level, confidence_score
    
    def _detect_issues(self, canonical: CanonicalDocument) -> tuple[List[str], List[str]]:
        """
        Detect critical issues and warnings
        """
        critical_issues = []
        warnings = []
        
        # Critical issues
        if canonical.pending_litigation:
            critical_issues.append("CRITICAL: Pending litigation on property")
        
        if not canonical.survey_no:
            critical_issues.append("CRITICAL: Survey number not found")
        
        if not canonical.owner:
            critical_issues.append("CRITICAL: Owner name not identified")
        
        # Warnings
        if not canonical.ec_ref:
            warnings.append("WARNING: Encumbrance Certificate not provided")
        
        if canonical.encumbrances:
            warnings.append(f"WARNING: {len(canonical.encumbrances)} encumbrance(s) detected")
        
        if not canonical.tax_receipts:
            warnings.append("WARNING: Property tax receipts missing")
        
        if canonical.completeness_score < 0.5:
            warnings.append("WARNING: Document data less than 50% complete")
        
        return critical_issues, warnings
    
    def _calculate_weighted_score(self, completeness: float, 
                                  risk_score: float, confidence_score: float) -> float:
        """
        Calculate overall document quality score
        
        Formula:
        Weighted = (Completeness * 40) + ((100-Risk) * 35) + (Confidence * 25)
        """
        completeness_points = completeness * 40
        risk_points = (100 - risk_score) * 0.35
        confidence_points = confidence_score * 0.25
        
        weighted_score = completeness_points + risk_points + confidence_points
        
        return round(weighted_score, 2)
    
    def save_verification_result(self, client_id: str, doc_hash: str, 
                                result: VerificationResult) -> str:
        """
        Save verification result to ai_data/verification/{hash}.json
        """
        verification_dir = self.workspace_dir / f"clients/{client_id}/ai_data/verification"
        verification_dir.mkdir(parents=True, exist_ok=True)
        
        verification_path = verification_dir / f"{doc_hash}.json"
        
        with open(verification_path, 'w') as f:
            json.dump(result.to_dict(), f, indent=2)
        
        logger.info(f"Saved verification result: {verification_path}")
        return str(verification_path)
    
    def load_verification_result(self, client_id: str, doc_hash: str) -> Optional[VerificationResult]:
        """
        Load cached verification result
        """
        verification_path = self.workspace_dir / f"clients/{client_id}/ai_data/verification/{doc_hash}.json"
        
        if not verification_path.exists():
            return None
        
        try:
            with open(verification_path, 'r') as f:
                data = json.load(f)
            
            return VerificationResult(**data)
            
        except Exception as e:
            logger.error(f"Failed to load verification result: {e}")
            return None


# Singleton instance
_verification_service = None

def get_verification_service() -> RuleBasedVerification:
    """Get singleton instance"""
    global _verification_service
    if _verification_service is None:
        _verification_service = RuleBasedVerification()
    return _verification_service



