"""
Opinion Generation Service
Handles property opinion generation with draft, rectify, and PDF export
"""
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from pydantic import BaseModel
import uuid

from services.secret_prompts import secret_prompts, PromptModule
from services.ocr_orchestrator import orchestrator, OCRResult
from models.pipeline import registry, Pipeline
from services.audit import audit_store, ActionType, get_correlation_id

logger = logging.getLogger(__name__)


class OpinionDraft(BaseModel):
    """Property opinion draft."""
    id: str
    client_id: Optional[str] = None
    lawyer_id: str
    content: str
    files_referenced: List[str]  # File IDs
    ocr_results: List[Dict[str, Any]]  # OCR metadata
    pipeline_used: str
    created_at: datetime
    rectified_at: Optional[datetime] = None
    rectified_content: Optional[str] = None


class OpinionRequest(BaseModel):
    """Request for opinion generation."""
    client_id: Optional[str] = None
    files: List[str]  # File IDs to process
    specific_concerns: Optional[str] = None
    pipeline_id: Optional[str] = None


class OpinionGenerator:
    """Generates property opinions using OCR and LLM pipeline."""
    
    def __init__(self):
        self.drafts: Dict[str, OpinionDraft] = {}  # In production, use database
    
    async def generate_draft(
        self,
        request: OpinionRequest,
        lawyer_id: str,
        correlation_id: Optional[str] = None
    ) -> OpinionDraft:
        """
        Generate property opinion draft.
        
        Steps:
        1. Extract text from files using OCR orchestrator
        2. Assemble prompt: system_secret_prompt + OCR text + structured checklist
        3. Execute pipeline
        4. Return draft
        """
        if not correlation_id:
            correlation_id = get_correlation_id()
        
        try:
            # Step 1: Extract text from files (never send binary)
            ocr_results = []
            extracted_texts = []
            
            # Get OCR text from MongoDB uploads (already processed during upload)
            from db import get_client
            client = get_client()
            db = client.legalindia
            
            for file_id in request.files:
                # Fetch OCR text from uploads collection
                upload = await db.uploads.find_one({"file_id": file_id, "lawyer_id": lawyer_id})
                
                if upload and upload.get("ocr_text"):
                    # Use already extracted OCR text
                    ocr_text = upload.get("ocr_text", "")
                    ocr_results.append({
                        "file_id": file_id,
                        "text": ocr_text,
                        "language": upload.get("language", "en"),
                        "quality_score": upload.get("quality_score", 0.8),
                        "source_engine": upload.get("source_engine", "pdfplumber")
                    })
                    extracted_texts.append(ocr_text)
                else:
                    # Fallback: If OCR not available, try to extract now
                    try:
                        import os
                        file_path = os.path.join(os.getcwd(), "uploads", lawyer_id, f"{file_id}_*")
                        # Try to find actual file
                        import glob
                        matching_files = glob.glob(file_path)
                        if matching_files:
                            actual_file_path = matching_files[0]
                            ocr_result = await orchestrator.extract_text(
                                actual_file_path,
                                file_type="pdf",
                                client_id=request.client_id
                            )
                            ocr_results.append({
                                "file_id": file_id,
                                "text": ocr_result.text,
                                "language": ocr_result.language,
                                "quality_score": ocr_result.quality_score,
                                "source_engine": ocr_result.source_engine
                            })
                            extracted_texts.append(ocr_result.text)
                        else:
                            logger.warning(f"File not found for OCR: {file_id}")
                            extracted_texts.append("")  # Empty text if file not found
                    except Exception as e:
                        logger.warning(f"OCR extraction failed for {file_id}: {e}")
                        extracted_texts.append("")  # Empty text on error
            
            # Step 2: Assemble prompt
            system_prompt = secret_prompts.get_prompt(PromptModule.PROPERTY_OPINION)
            
            # Structured checklist for property opinion
            checklist = """
            Property Document Checklist:
            1. Encumbrance Certificate (EC) - Check for charges, mortgages
            2. Sale Deed - Verify execution and registration
            3. Ownership Chain - Trace title transfer
            4. Building Plan Approval - Verify if applicable
            5. Property Tax Receipts - Check payment status
            6. Mutation Certificate - Verify ownership transfer
            7. Previous Sale Deeds - Check history
            8. Power of Attorney - Verify if applicable
            
            Analysis Framework:
            - Document completeness
            - Legal compliance
            - Risk assessment
            - Recommendations
            """
            
            user_text = "\n\n".join(extracted_texts)
            if request.specific_concerns:
                user_text += f"\n\nSpecific Concerns: {request.specific_concerns}"
            
            full_prompt = f"{system_prompt}\n\n{checklist}\n\nDocument Text:\n{user_text}"
            
            # Step 3: Select and execute pipeline
            pipeline = registry.select_pipeline(
                pipeline_id=request.pipeline_id,
                lawyer_id=lawyer_id,
                client_id=request.client_id
            )
            
            # Execute pipeline (placeholder - actual execution would be in pipeline executor)
            # For now, assume we get a result
            draft_content = await self._execute_pipeline(full_prompt, pipeline, lawyer_id, correlation_id)
            
            # Step 4: Create draft
            draft_id = str(uuid.uuid4())
            draft = OpinionDraft(
                id=draft_id,
                client_id=request.client_id,
                lawyer_id=lawyer_id,
                content=draft_content,
                files_referenced=request.files,
                ocr_results=ocr_results,
                pipeline_used=pipeline.id,
                created_at=datetime.utcnow()
            )
            
            self.drafts[draft_id] = draft
            
            # Audit
            audit_store.log(
                ActionType.OPINION_GENERATE,
                lawyer_id=lawyer_id,
                correlation_id=correlation_id,
                status="success",
                resource_type="opinion",
                resource_id=draft_id,
                pipeline_id=pipeline.id,
                metadata={"files_count": len(request.files)}
            )
            
            return draft
        
        except Exception as e:
            logger.error(f"Opinion generation failed: {str(e)}", exc_info=True)
            audit_store.log(
                ActionType.OPINION_GENERATE,
                lawyer_id=lawyer_id,
                correlation_id=correlation_id,
                status="error",
                error_type=type(e).__name__,
                error_message=str(e)
            )
            raise
    
    async def _execute_pipeline(
        self,
        prompt: str,
        pipeline: Pipeline,
        lawyer_id: str,
        correlation_id: str
    ) -> str:
        """Execute pipeline steps."""
        from services.pipeline_executor import pipeline_executor
        
        result = await pipeline_executor.execute_pipeline(
            pipeline=pipeline,
            input_text=prompt,
            lawyer_id=lawyer_id,
            correlation_id=correlation_id,
            client_id=None
        )
        
        return result["output"]
    
    async def rectify_draft(
        self,
        draft_id: str,
        rectified_content: str,
        lawyer_id: str,
        correlation_id: Optional[str] = None
    ) -> OpinionDraft:
        """
        Rectify draft with edits.
        
        Optimization:
        - If changes < 30% of original, don't re-run full pipeline
        - Just update the draft
        """
        if not correlation_id:
            correlation_id = get_correlation_id()
        
        draft = self.drafts.get(draft_id)
        if not draft:
            raise ValueError(f"Draft {draft_id} not found")
        
        if draft.lawyer_id != lawyer_id:
            raise ValueError("Draft does not belong to this lawyer")
        
        # Calculate diff
        original_length = len(draft.content)
        new_length = len(rectified_content)
        diff_ratio = abs(new_length - original_length) / max(original_length, 1)
        
        # If large change (>30%), could re-run pipeline
        # For now, just update
        draft.rectified_content = rectified_content
        draft.rectified_at = datetime.utcnow()
        
        # Audit
        audit_store.log(
            ActionType.OPINION_RECTIFY,
            lawyer_id=lawyer_id,
            correlation_id=correlation_id,
            status="success",
            resource_type="opinion",
            resource_id=draft_id,
            metadata={
                "diff_ratio": diff_ratio,
                "re_pipeline": diff_ratio > 0.3
            }
        )
        
        return draft
    
    async def generate_pdf(
        self,
        draft_id: str,
        lawyer_id: str
    ) -> bytes:
        """Generate PDF from draft (placeholder)."""
        draft = self.drafts.get(draft_id)
        if not draft:
            raise ValueError(f"Draft {draft_id} not found")
        
        if draft.lawyer_id != lawyer_id:
            raise ValueError("Draft does not belong to this lawyer")
        
        # Use rectified content if available, else original
        content = draft.rectified_content or draft.content
        
        # TODO: Generate actual PDF using reportlab or similar
        # For now, return placeholder
        pdf_bytes = f"PDF content for draft {draft_id}".encode()
        return pdf_bytes


# Global generator instance
opinion_generator = OpinionGenerator()


