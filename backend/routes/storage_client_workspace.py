"""
Client Workspace Storage Routes
Handles file uploads with client-isolated folder structure
Version: 1.0
Date: November 8, 2025
"""

import logging
import asyncio
from typing import Optional
from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException
from fastapi.responses import JSONResponse

from auth.clerk import verify_clerk_token
from services.client_workspace_manager import get_workspace_manager
from db import get_client

async def get_db():
    """Get MongoDB database instance"""
    client = get_client()
    return client.legalindia

# Import OCR function if available
try:
    from services.ocr_pipeline import process_document_ocr
except ImportError:
    async def process_document_ocr(file_path, file_id, languages=None):
        """Fallback OCR using PyPDF2"""
        import PyPDF2
        try:
            with open(file_path, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                text = ""
                for page in reader.pages:
                    text += page.extract_text() + "\n"
                return {"full_text": text}
        except:
            return {"full_text": ""}

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/storage/workspace", tags=["Client Workspace Storage"])


@router.post("/upload")
async def upload_to_client_workspace(
    file: UploadFile = File(...),
    client_id: str = Form(...),
    client_name: str = Form(...),
    is_addition: bool = Form(False),
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Upload file to client workspace
    
    Args:
        file: Uploaded file
        client_id: Client ID
        client_name: Client name
        is_addition: If True, save to Additions/ (for progressive documents)
        
    Returns:
        {
            "file_id": str,
            "filename": str,
            "workspace_path": str,
            "status": "uploaded",
            "processing_status": "in_progress"
        }
    """
    lawyer_id = current_lawyer["lawyer_id"]
    workspace_mgr = get_workspace_manager()
    
    try:
        # Ensure workspace exists (auto-create if missing)
        workspace_path = workspace_mgr.ensure_workspace_exists(
            client_id, client_name, lawyer_id
        )
        
        # Save file temporarily
        import tempfile
        import uuid
        
        file_id = str(uuid.uuid4())
        temp_path = tempfile.mktemp(suffix=f"_{file.filename}")
        
        with open(temp_path, 'wb') as f:
            content = await file.read()
            f.write(content)
        
        # Save to client workspace
        saved_path = workspace_mgr.save_document(
            client_id, client_name, temp_path, file.filename, is_addition=is_addition
        )
        
        # Save metadata to MongoDB
        db = await get_db()
        file_doc = {
            "file_id": file_id,
            "filename": file.filename,
            "client_id": client_id,
            "client_name": client_name,
            "lawyer_id": lawyer_id,
            "workspace_path": str(workspace_path),
            "saved_path": saved_path,
            "is_addition": is_addition,
            "size": len(content),
            "processing_status": "in_progress",
            "ocr_status": "pending"
        }
        
        await db.client_files.insert_one(file_doc)
        
        # Trigger OCR processing in background
        asyncio.create_task(
            process_ocr_for_client_file(file_id, saved_path, client_id, client_name)
        )
        
        logger.info(f"Uploaded {file.filename} to client {client_id} workspace")
        
        return {
            "file_id": file_id,
            "filename": file.filename,
            "workspace_path": str(workspace_path),
            "status": "uploaded",
            "processing_status": "in_progress",
            "is_addition": is_addition
        }
        
    except Exception as e:
        logger.error(f"Upload failed for client {client_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


async def process_ocr_for_client_file(file_id: str, file_path: str, 
                                      client_id: str, client_name: str,
                                      retries: int = 2):
    """
    Background task: Process OCR and save to client OCR folder
    Includes retry logic
    """
    workspace_mgr = get_workspace_manager()
    db = await get_db()
    
    for attempt in range(retries + 1):
        try:
            logger.info(f"Processing OCR for file {file_id}, attempt {attempt + 1}")
            
            # Extract OCR text
            ocr_result = await process_document_ocr(
                file_path, 
                file_id,
                languages=['eng', 'kan', 'hin', 'tam', 'tel']
            )
            
            ocr_text = ocr_result.get("full_text", "")
            
            if not ocr_text:
                raise ValueError("OCR extraction returned empty text")
            
            # Save OCR to client workspace
            import os
            filename = os.path.basename(file_path)
            ocr_path = workspace_mgr.save_ocr_output(
                client_id, client_name, filename, ocr_text
            )
            
            # Update MongoDB
            await db.client_files.update_one(
                {"file_id": file_id},
                {"$set": {
                    "processing_status": "complete",
                    "ocr_status": "completed",
                    "ocr_path": ocr_path,
                    "ocr_char_count": len(ocr_text)
                }}
            )
            
            logger.info(f"OCR completed for file {file_id}: {len(ocr_text)} chars")
            return
            
        except Exception as e:
            logger.error(f"OCR attempt {attempt + 1} failed for file {file_id}: {e}")
            if attempt == retries:
                # Final failure
                await db.client_files.update_one(
                    {"file_id": file_id},
                    {"$set": {
                        "processing_status": "failed",
                        "ocr_status": "failed",
                        "error": str(e)
                    }}
                )
                
                # Update workspace config
                workspace_mgr.update_config(client_id, client_name, {
                    "status": {"ocr_done": False}
                })


@router.get("/status/{client_id}")
async def get_client_workspace_status(
    client_id: str,
    client_name: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Get processing status for client workspace
    
    Returns:
        {
            "processing_status": "idle" | "in_progress" | "complete" | "failed",
            "workspace_exists": bool,
            "status": {...},
            "warnings": [...]
        }
    """
    workspace_mgr = get_workspace_manager()
    
    try:
        # Check workspace status
        status_info = workspace_mgr.check_workspace_status(client_id, client_name)
        
        # Determine overall processing status
        if not status_info["complete"]:
            if "No documents uploaded" in status_info["warnings"]:
                processing_status = "idle"
            elif "OCR processing incomplete" in status_info["warnings"]:
                processing_status = "in_progress"
            else:
                processing_status = "failed"
        else:
            if status_info["status"].get("opinion_done"):
                processing_status = "complete"
            elif status_info["status"].get("ocr_done"):
                processing_status = "complete"  # Ready for opinion generation
            else:
                processing_status = "in_progress"
        
        return {
            "processing_status": processing_status,
            "workspace_exists": status_info["complete"],
            "status": status_info["status"],
            "warnings": status_info["warnings"],
            "missing": status_info["missing"]
        }
        
    except Exception as e:
        logger.error(f"Failed to get status for client {client_id}: {e}")
        return {
            "processing_status": "failed",
            "workspace_exists": False,
            "error": str(e)
        }


@router.get("/history/{client_id}")
async def get_client_opinion_history(
    client_id: str,
    client_name: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Get opinion history for client
    
    Returns list of all generated opinions chronologically
    """
    workspace_mgr = get_workspace_manager()
    
    try:
        history = workspace_mgr.get_opinion_history(client_id, client_name)
        
        return {
            "client_id": client_id,
            "client_name": client_name,
            "opinions": history,
            "total_versions": len(history)
        }
        
    except Exception as e:
        logger.error(f"Failed to get history for client {client_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/opinion/{client_id}")
async def get_client_opinion(
    client_id: str,
    client_name: str,
    version: Optional[int] = None,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Get opinion content by version
    If version not specified, returns latest
    """
    workspace_mgr = get_workspace_manager()
    
    try:
        opinion_content = workspace_mgr.get_opinion(client_id, client_name, version)
        
        if not opinion_content:
            raise HTTPException(status_code=404, detail="Opinion not found")
        
        config = workspace_mgr.get_config(client_id, client_name)
        version_used = version or config.get("opinion_versions", 1)
        
        return {
            "client_id": client_id,
            "version": version_used,
            "content": opinion_content,
            "char_count": len(opinion_content)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get opinion for client {client_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/workspace-info/{client_id}")
async def get_workspace_info(
    client_id: str,
    client_name: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """Get complete workspace information"""
    workspace_mgr = get_workspace_manager()
    
    try:
        config = workspace_mgr.get_config(client_id, client_name)
        stats = workspace_mgr.get_workspace_stats(client_id, client_name)
        status = workspace_mgr.check_workspace_status(client_id, client_name)
        
        return {
            "client_id": client_id,
            "client_name": client_name,
            "config": config,
            "stats": stats,
            "status": status
        }
        
    except Exception as e:
        logger.error(f"Failed to get workspace info for client {client_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

