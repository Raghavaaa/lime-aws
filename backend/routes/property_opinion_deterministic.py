"""
Property Opinion Routes - Deterministic Pipeline
Uses hash-based caching and canonical JSON for consistency
Version: 1.0
Date: November 8, 2025
"""

import logging
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form
from pydantic import BaseModel

from auth.clerk import verify_clerk_token
from services.deterministic_opinion_generator import get_deterministic_generator
from services.document_hash_service import get_hash_service
from services.client_workspace_manager import get_workspace_manager
from services.rule_based_verification import get_verification_service
from db import get_client
from datetime import datetime

async def get_db():
    """Get MongoDB database instance"""
    client = get_client()
    return client.legalindia

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/v3/property-opinion", 
    tags=["Property Opinion - Deterministic"]
)


class GenerateOpinionRequest(BaseModel):
    client_id: str
    client_name: str
    file_path: str
    specific_concerns: Optional[str] = None


@router.post("/generate-deterministic")
async def generate_deterministic_opinion(
    request: GenerateOpinionRequest,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Generate property opinion using deterministic pipeline
    
    Pipeline:
    1. Compute document hash
    2. Check cache (reuse if exists)
    3. Dual OCR if needed
    4. Generate canonical JSON
    5. Rule-based verification
    6. LLM opinion (temperature=0)
    7. Audit logging
    
    Returns consistent opinions for same documents
    """
    lawyer_id = current_lawyer["lawyer_id"]
    det_generator = get_deterministic_generator()
    
    try:
        logger.info(f"Generating deterministic opinion for client {request.client_id}")
        
        # Run complete pipeline
        result = await det_generator.generate_opinion(
            client_id=request.client_id,
            file_path=request.file_path,
            client_name=request.client_name,
            specific_concerns=request.specific_concerns
        )
        
        # Save to MongoDB for tracking
        db = await get_db()
        opinion_doc = {
            "client_id": request.client_id,
            "client_name": request.client_name,
            "lawyer_id": lawyer_id,
            "document_hash": result["document_hash"],
            "opinion_content": result["opinion"],
            "canonical_json": result["canonical_json"],
            "verification": result["verification"],
            "cached": result["cached"],
            "processing_time": result["processing_time"],
            "stability": result.get("stability", 0.0),
            "deterministic": True,
            "pipeline_version": "1.0",
            "created_at": datetime.utcnow().isoformat()
        }
        
        await db.deterministic_opinions.insert_one(opinion_doc)
        
        logger.info(f"Deterministic opinion saved: {result['document_hash']}")
        
        return {
            "success": True,
            "document_hash": result["document_hash"],
            "opinion": result["opinion"],
            "cached": result["cached"],
            "processing_time": result["processing_time"],
            "verification": {
                "completeness": result["verification"]["completeness_score"] * 100,
                "risk_level": result["verification"]["risk_level"],
                "confidence": result["verification"]["confidence_score"],
                "weighted_score": result["verification"]["weighted_score"]
            },
            "canonical_fields": {
                "survey_no": result["canonical_json"].get("survey_no"),
                "owner": result["canonical_json"].get("owner"),
                "extent_sqft": result["canonical_json"].get("extent_sqft"),
                "risk_level": result["canonical_json"].get("risk_level")
            }
        }
        
    except Exception as e:
        logger.error(f"Deterministic opinion generation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/cached-status/{client_id}")
async def check_cached_status(
    client_id: str,
    file_path: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Check if document is already processed and cached
    
    Returns:
        {
            "cached": bool,
            "document_hash": str,
            "canonical_exists": bool,
            "verification_exists": bool
        }
    """
    hash_service = get_hash_service()
    
    try:
        # Compute hash
        doc_hash = hash_service.compute_document_hash(file_path)
        
        # Check caches
        canonical_exists = hash_service.check_hash_exists(client_id, doc_hash)
        
        verification_service = get_verification_service()
        verification_exists = verification_service.load_verification_result(
            client_id, doc_hash
        ) is not None
        
        cached = canonical_exists and verification_exists
        
        return {
            "cached": cached,
            "document_hash": doc_hash,
            "canonical_exists": canonical_exists,
            "verification_exists": verification_exists,
            "processing_required": not cached
        }
        
    except Exception as e:
        logger.error(f"Cache check failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/canonical/{client_id}/{doc_hash}")
async def get_canonical_json(
    client_id: str,
    doc_hash: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Retrieve canonical JSON for a document
    """
    canonical_generator = get_canonical_generator()
    
    try:
        canonical = canonical_generator.load_canonical_json(client_id, doc_hash)
        
        if not canonical:
            raise HTTPException(status_code=404, detail="Canonical JSON not found")
        
        return {
            "document_hash": doc_hash,
            "canonical": canonical.to_dict()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get canonical JSON: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/verification/{client_id}/{doc_hash}")
async def get_verification_result(
    client_id: str,
    doc_hash: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Retrieve verification result for a document
    """
    verification_service = get_verification_service()
    
    try:
        verification = verification_service.load_verification_result(client_id, doc_hash)
        
        if not verification:
            raise HTTPException(status_code=404, detail="Verification not found")
        
        return {
            "document_hash": doc_hash,
            "verification": verification.to_dict()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get verification: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/audit/{client_id}/{doc_hash}")
async def get_audit_log(
    client_id: str,
    doc_hash: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Retrieve complete audit log for a document
    """
    import json
    workspace_mgr = get_workspace_manager()
    
    try:
        workspace_path = workspace_mgr.get_client_workspace_path(client_id, "")
        audit_path = workspace_path / f"../clients/{client_id}/ai_data/audit/{doc_hash}_audit.log"
        
        if not audit_path.exists():
            raise HTTPException(status_code=404, detail="Audit log not found")
        
        with open(audit_path, 'r') as f:
            audit_data = json.load(f)
        
        return {
            "document_hash": doc_hash,
            "audit": audit_data
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get audit log: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/invalidate-cache/{client_id}/{doc_hash}")
async def invalidate_cache(
    client_id: str,
    doc_hash: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Invalidate cache for a document (force reprocessing)
    Use when document content changed but hash might collide
    """
    import os
    workspace_mgr = get_workspace_manager()
    
    try:
        workspace_path = workspace_mgr.get_client_workspace_path(client_id, "")
        ai_data_path = workspace_path / f"../clients/{client_id}/ai_data"
        
        # Remove cached files
        removed = []
        
        canonical_path = ai_data_path / f"canonical/{doc_hash}.json"
        if canonical_path.exists():
            os.remove(canonical_path)
            removed.append("canonical")
        
        verification_path = ai_data_path / f"verification/{doc_hash}.json"
        if verification_path.exists():
            os.remove(verification_path)
            removed.append("verification")
        
        logger.info(f"Cache invalidated for {doc_hash}: {removed}")
        
        return {
            "document_hash": doc_hash,
            "invalidated": removed,
            "reprocessing_required": True
        }
        
    except Exception as e:
        logger.error(f"Cache invalidation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

