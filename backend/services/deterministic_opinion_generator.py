"""
Deterministic Opinion Generator
Orchestrates entire pipeline: Hash → Canonical JSON → Verification → Opinion
Version: 1.0
Date: November 8, 2025

Core principle: Same document → Same hash → Same canonical → Same opinion
"""

import json
import logging
from pathlib import Path
from typing import Dict, Optional, List
from datetime import datetime

from services.document_hash_service import get_hash_service, DocumentHashService
from services.canonical_json_generator import get_canonical_generator, CanonicalDocument
from services.rule_based_verification import get_verification_service, VerificationResult
from services.dual_ocr_engine import get_dual_ocr_engine

logger = logging.getLogger(__name__)


class DeterministicOpinionGenerator:
    """
    Complete deterministic pipeline for legal opinion generation
    
    Pipeline:
    1. Compute document hash
    2. Check cache (skip OCR if exists)
    3. Run dual OCR if needed
    4. Generate canonical JSON
    5. Apply rule-based verification
    6. Format prompt with canonical data
    7. Generate LLM opinion (deterministic)
    8. Save audit trail
    """
    
    def __init__(self, workspace_dir: str = "./workspace"):
        self.workspace_dir = Path(workspace_dir)
        self.hash_service = get_hash_service()
        self.canonical_generator = get_canonical_generator()
        self.verification_service = get_verification_service()
        self.dual_ocr = get_dual_ocr_engine()
    
    async def generate_opinion(self, client_id: str, file_path: str,
                              client_name: str = "",
                              specific_concerns: Optional[str] = None) -> Dict:
        """
        Generate deterministic opinion for a document
        
        Returns:
            {
                "opinion": str,
                "canonical_json": dict,
                "verification": dict,
                "document_hash": str,
                "cached": bool,
                "processing_time": float
            }
        """
        start_time = datetime.utcnow()
        logger.info(f"Starting deterministic opinion generation for {file_path}")
        
        # 1. Compute document hash
        doc_hash = self.hash_service.compute_document_hash(file_path)
        logger.info(f"Document hash: {doc_hash}")
        
        # 2. Check if canonical JSON exists (cache)
        cached_canonical = self.hash_service.get_cached_canonical_json(client_id, doc_hash)
        
        if cached_canonical:
            logger.info("✓ Using cached canonical JSON - skipping OCR")
            canonical_dict = cached_canonical
            cached = True
        else:
            logger.info("✗ No cache - processing document")
            
            # 3. Create ai_data structure
            self.hash_service.create_ai_data_structure(client_id)
            
            # 4. Run triple OCR (enhanced with PaddleOCR)
            # Wrap in try-catch to handle any OCR errors gracefully
            try:
                ocr_result = self.dual_ocr.process_document_dual_ocr(file_path)
                fused_text = ocr_result["fused_text"]
                stability = ocr_result["stability_score"]
                
                logger.info(f"Triple OCR complete: {stability:.1f}% stability")
                logger.info(f"OCR method: {ocr_result.get('fusion_method', 'unknown')}")
                if ocr_result.get('ocr3_text'):
                    logger.info("✓ PaddleOCR used - better accuracy for Indian languages")
                
                # Validate OCR output
                if not fused_text or len(fused_text.strip()) < 10:
                    raise ValueError("OCR returned empty or insufficient text")
                    
            except Exception as e:
                logger.error(f"OCR processing failed: {e}", exc_info=True)
                # Return error state - don't continue processing
                raise ValueError(f"OCR processing failed: {str(e)}")
            
            # 5. Detect fragments
            fragments = self.hash_service.detect_document_fragments(file_path)
            
            if fragments:
                # Save segmentation map
                self.hash_service.save_segmentation_map(client_id, doc_hash, fragments)
            
            # 6. Generate canonical JSON
            doc_type = fragments[0]["type"] if fragments else "UNKNOWN"
            canonical = self.canonical_generator.generate_canonical_json(
                fused_text, doc_hash, doc_type
            )
            canonical.ocr_stability = stability / 100
            
            # Store raw OCR text for template usage
            canonical.raw_ocr_text = fused_text  # Make OCR text available for templates
            
            # 7. Save canonical JSON
            self.canonical_generator.save_canonical_json(client_id, canonical)
            
            canonical_dict = canonical.to_dict()
            cached = False
        
        # Convert dict back to CanonicalDocument for verification
        canonical = CanonicalDocument(**canonical_dict)
        
        # 8. Check verification cache
        cached_verification = self.verification_service.load_verification_result(
            client_id, doc_hash
        )
        
        if cached_verification:
            logger.info("✓ Using cached verification result")
            verification = cached_verification
        else:
            logger.info("✗ Running rule-based verification")
            
            # Run verification
            verification = self.verification_service.verify_document(canonical)
            
            # Save verification result
            self.verification_service.save_verification_result(
                client_id, doc_hash, verification
            )
        
        # 9. Build deterministic prompt
        prompt = self._build_deterministic_prompt(
            canonical, verification, client_name, specific_concerns
        )
        
        # 10. Save prompt used
        self._save_prompt(client_id, doc_hash, prompt)
        
        # 11. Call LLM (with temperature=0 for consistency)
        opinion_text = await self._call_llm_deterministic(prompt)
        
        # 12. Save audit log
        audit_data = self._create_audit_log(
            doc_hash, canonical, verification, opinion_text,
            cached, start_time
        )
        self._save_audit_log(client_id, doc_hash, audit_data)
        
        # Calculate processing time
        end_time = datetime.utcnow()
        processing_time = (end_time - start_time).total_seconds()
        
        logger.info(f"Opinion generated in {processing_time:.2f}s (cached: {cached})")
        
        return {
            "opinion": opinion_text,
            "canonical_json": canonical_dict,
            "verification": verification.to_dict(),
            "document_hash": doc_hash,
            "cached": cached,
            "processing_time": processing_time,
            "stability": canonical.ocr_stability if hasattr(canonical, 'ocr_stability') else 0.0
        }
    
    def _build_deterministic_prompt(self, canonical: CanonicalDocument,
                                   verification: VerificationResult,
                                   client_name: str,
                                   specific_concerns: Optional[str] = None) -> str:
        """
        Build structured prompt using canonical JSON + raw OCR text
        Template is applied here - OCR text flows through template before LLM
        """
        # Get template (your property opinion template)
        from services.secret_prompts import secret_prompts, PromptModule
        template = secret_prompts.get_prompt(PromptModule.PROPERTY_OPINION)
        
        # If template exists, use it; otherwise use default structure
        if template:
            # Template-based prompt (OCR text → Template → LLM)
            raw_ocr = getattr(canonical, 'raw_ocr_text', '') or ''
            prompt = f"""
{template}

DOCUMENT TEXT (OCR Output):
{raw_ocr[:50000] if raw_ocr else "No OCR text available"}

STRUCTURED DATA (Canonical JSON):

Document Hash: {canonical.document_hash}
Document Type: {canonical.document_type}
Language: {canonical.detected_language}
OCR Stability: {canonical.ocr_stability * 100:.1f}%

PROPERTY DETAILS:
- Survey Number: {canonical.survey_no or "Not found"}
- Extent: {canonical.extent_sqft or 0} sq ft ({canonical.extent_acres or 0} acres)
- Location: {canonical.location or "Not specified"}
- Owner: {canonical.owner or "Not identified"}
- Heirs: {", ".join(canonical.heirs) if canonical.heirs else "None listed"}

TRANSACTION DETAILS:
- Sale Consideration: Rs. {canonical.sale_consideration or "Not specified"}
- Sale Date: {canonical.sale_date or "Not specified"}
- Registration Number: {canonical.registration_number or "Not found"}
- Registration Date: {canonical.registration_date or "Not found"}

OFFICIAL REFERENCES:
- BDA Reference: {canonical.bda_ref or "Not provided"}
- EC Reference: {canonical.ec_ref or "Not provided"}
- Tax Receipts: {len(canonical.tax_receipts) if canonical.tax_receipts else 0} found
- Mutation Reference: {canonical.mutation_ref or "Not provided"}
- RTC Reference: {canonical.rtc_ref or "Not provided"}

ENCUMBRANCE STATUS:
- Encumbrances: {len(canonical.encumbrances) if canonical.encumbrances else 0} found
- Details: {", ".join(canonical.encumbrances) if canonical.encumbrances else "None"}
- Pending Litigation: {"Yes" if canonical.pending_litigation else "No"}

RULE-BASED VERIFICATION RESULTS:

Completeness Analysis:
- Overall Score: {verification.completeness_score * 100:.1f}%
- Categories Present: {verification.categories_present}/{verification.categories_total}
- Missing Categories: {", ".join(verification.missing_categories) if verification.missing_categories else "None"}

Risk Assessment:
- Risk Level: {verification.risk_level}
- Risk Score: {verification.risk_score}/100
- Risk Factors: {", ".join(verification.risk_factors) if verification.risk_factors else "None"}

Confidence Analysis:
- Confidence Level: {verification.confidence_level}
- Confidence Score: {verification.confidence_score:.1f}%

Quality Score:
- Weighted Score: {verification.weighted_score:.1f}/100

Critical Issues:
{chr(10).join(f"- {issue}" for issue in verification.critical_issues) if verification.critical_issues else "- None"}

Warnings:
{chr(10).join(f"- {warning}" for warning in verification.warnings) if verification.warnings else "- None"}

{"SPECIFIC CONCERNS FROM LAWYER:" if specific_concerns else ""}
{specific_concerns or ""}

Generate a comprehensive property legal opinion with the following structure:

1. EXECUTIVE SUMMARY
   - Property overview
   - Current status
   - Overall recommendation

2. PROPERTY IDENTIFICATION
   - Survey details
   - Location and boundaries
   - Extent and measurements

3. OWNERSHIP ANALYSIS
   - Current owner
   - Title chain
   - Heirs and legal representatives

4. TRANSACTION DETAILS
   - Sale consideration and terms
   - Registration status
   - Stamp duty compliance

5. LEGAL COMPLIANCE
   - BDA approval status
   - Municipal approvals
   - RERA compliance

6. ENCUMBRANCE ANALYSIS
   - Encumbrance certificate review
   - Existing encumbrances if any
   - Litigation status

7. RISK ASSESSMENT
   - Risk level: {verification.risk_level}
   - Risk factors identified
   - Mitigation recommendations

8. CONCLUSION AND RECOMMENDATIONS
   - Overall opinion
   - Action items for lawyer
   - Client advisories

Write minimum 1200 words. Use formal legal language. Be specific and reference the structured data provided above.
"""
        
        return prompt
    
    async def _call_llm_deterministic(self, prompt: str) -> str:
        """
        Call LLM with deterministic settings
        Temperature = 0 for consistency
        """
        import httpx
        
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(
                    "http://localhost:1001/research",
                    json={
                        "query": prompt,
                        "temperature": 0.0,  # Deterministic
                        "max_tokens": 4000
                    }
                )
            
            if response.status_code == 200:
                data = response.json()
                return data.get("answer", "")
            else:
                logger.error(f"LLM call failed: {response.status_code}")
                return ""
                
        except Exception as e:
            logger.error(f"LLM call error: {e}")
            return ""
    
    def _save_prompt(self, client_id: str, doc_hash: str, prompt: str):
        """
        Save prompt template used for audit
        """
        prompt_dir = self.workspace_dir / f"clients/{client_id}/ai_data/prompts"
        prompt_dir.mkdir(parents=True, exist_ok=True)
        
        prompt_path = prompt_dir / f"{doc_hash}_prompt.txt"
        
        with open(prompt_path, 'w') as f:
            f.write(prompt)
        
        logger.info(f"Saved prompt: {prompt_path}")
    
    def _create_audit_log(self, doc_hash: str, canonical: CanonicalDocument,
                         verification: VerificationResult, opinion: str,
                         cached: bool, start_time: datetime) -> Dict:
        """
        Create complete audit log entry
        """
        end_time = datetime.utcnow()
        processing_time = (end_time - start_time).total_seconds()
        
        return {
            "document_hash": doc_hash,
            "original_filename": getattr(canonical, 'original_filename', 'unknown'),
            "processed_at": end_time.isoformat(),
            "processing_time_seconds": processing_time,
            "cached": cached,
            "ocr_stability": canonical.ocr_stability if hasattr(canonical, 'ocr_stability') else 0.0,
            "data_completeness": verification.completeness_score * 100,
            "categories_present": verification.categories_present,
            "risk_level": verification.risk_level,
            "risk_score": verification.risk_score,
            "confidence_level": verification.confidence_level,
            "confidence_score": verification.confidence_score,
            "weighted_score": verification.weighted_score,
            "critical_issues_count": len(verification.critical_issues),
            "warnings_count": len(verification.warnings),
            "opinion_length": len(opinion),
            "opinion_generated": bool(opinion),
            "pipeline_version": "1.0",
            "deterministic": True
        }
    
    def _save_audit_log(self, client_id: str, doc_hash: str, audit_data: Dict):
        """
        Save audit log to ai_data/audit/
        """
        audit_dir = self.workspace_dir / f"clients/{client_id}/ai_data/audit"
        audit_dir.mkdir(parents=True, exist_ok=True)
        
        audit_path = audit_dir / f"{doc_hash}_audit.log"
        
        with open(audit_path, 'w') as f:
            json.dump(audit_data, f, indent=2)
        
        logger.info(f"Saved audit log: {audit_path}")


# Singleton instance
_deterministic_generator = None

def get_deterministic_generator() -> DeterministicOpinionGenerator:
    """Get singleton instance"""
    global _deterministic_generator
    if _deterministic_generator is None:
        _deterministic_generator = DeterministicOpinionGenerator()
    return _deterministic_generator



