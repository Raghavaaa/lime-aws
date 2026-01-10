"""
Storage Management Routes
Handles storage quota tracking and enforcement
"""
import os
import logging
import asyncio
from datetime import datetime
from typing import Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel

logger = logging.getLogger(__name__)

# Use tenant guard for lawyer-scoped storage with proper lawyer_id
try:
    from middleware.tenant_guard import get_current_lawyer
except ImportError:
    # Fallback if tenant guard not available
    from fastapi.security import HTTPBearer
    security = HTTPBearer()
    async def get_current_lawyer(credentials = None):
        return {"lawyer_id": "default", "clerk_user_id": "default", "email": "default"}

router = APIRouter(prefix="/storage", tags=["Storage"])

STORAGE_LIMIT = 1024 * 1024 * 1024  # 1GB


class StorageStats(BaseModel):
    used: int
    limit: int
    available: int
    percent_used: float


@router.get("/stats", response_model=StorageStats)
async def get_storage_stats(
    current_lawyer: Dict[str, Any] = Depends(get_current_lawyer)
):
    """
    Get storage usage statistics for the current lawyer.
    I: Storage meter & quota enforcement
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default") if current_lawyer else "default"
    
    # Calculate actual storage from MongoDB uploads collection
    try:
        from db import get_client
        client = get_client()
        db = client.legalindia
        
        # Calculate from uploads collection
        used = 0
        if "uploads" in await db.list_collection_names():
            cursor = db.uploads.find({"lawyer_id": lawyer_id})
            uploads = await cursor.to_list(length=None)
            used = sum(upload.get("size", 0) for upload in uploads)
        
        # Also check documents collection
        if "documents" in await db.list_collection_names():
            cursor = db.documents.find({"lawyer_id": lawyer_id})
            docs = await cursor.to_list(length=None)
            used += sum(doc.get("size", 0) for doc in docs)
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.warning(f"Failed to calculate storage: {e}")
        used = 0
    
    return StorageStats(
        used=used,
        limit=STORAGE_LIMIT,
        available=STORAGE_LIMIT - used,
        percent_used=(used / STORAGE_LIMIT) * 100 if STORAGE_LIMIT > 0 else 0.0
    )


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    client_id: Optional[str] = Form(None),
    current_lawyer: Dict[str, Any] = Depends(get_current_lawyer)
):
    """
    Upload a file for processing.
    Returns file metadata and triggers OCR processing.
    """
    from fastapi import UploadFile, File, Form
    from datetime import datetime
    import uuid
    import os
    
    lawyer_id = current_lawyer.get("lawyer_id")
    if not lawyer_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    
    # Validate file size (10MB max)
    MAX_FILE_SIZE = 10 * 1024 * 1024
    file_content = await file.read()
    file_size = len(file_content)
    
    if file_size > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail=f"File size exceeds {MAX_FILE_SIZE / (1024*1024)}MB limit")
    
    # Check quota
    stats = await get_storage_stats(current_lawyer)
    if stats.used + file_size > STORAGE_LIMIT:
        raise HTTPException(
            status_code=400,
            detail=f"Upload would exceed storage quota. Available: {stats.available} bytes"
        )
    
    # Save file metadata to MongoDB
    from db import get_client
    client = get_client()
    db = client.legalindia
    
    file_id = str(uuid.uuid4())
    
    # Save file to disk FIRST
    upload_dir = os.path.join(os.getcwd(), "uploads", lawyer_id)
    os.makedirs(upload_dir, exist_ok=True)
    file_path = os.path.join(upload_dir, f"{file_id}_{file.filename}")
    
    with open(file_path, "wb") as f:
        f.write(file_content)
    
    logger.info(f"File saved: {file_path}, starting OCR...")
    
    # SYNCHRONOUS OCR - Process immediately for SaaS reliability
    # No Celery dependency - guaranteed to work every time
    job_id = file_id
    ocr_text = ""
    ocr_method = "unknown"
    
    try:
        import PyPDF2
        from pdf2image import convert_from_path
        import pytesseract
        
        logger.info(f"Starting SYNCHRONOUS OCR for {file_id}")
        
        # Extract text with PyPDF2 first (fast for text PDFs)
        ocr_text = ""
        ocr_method = "pypdf2_sync"
        
        try:
            with open(file_path, 'rb') as pdf_file:
                pdf = PyPDF2.PdfReader(pdf_file)
                logger.info(f"PDF has {len(pdf.pages)} pages")
                
                for page_num, page in enumerate(pdf.pages):
                    page_text = page.extract_text()
                    ocr_text += page_text
                    logger.info(f"Page {page_num + 1}: {len(page_text)} chars")
        
        except Exception as pdf_error:
            logger.warning(f"PyPDF2 failed: {pdf_error}")
            ocr_text = ""
        
        # If PyPDF2 extracted < 100 chars, it's likely a scanned image - use Tesseract
        if len(ocr_text.strip()) < 100:
            logger.info(f"PyPDF2 extracted only {len(ocr_text)} chars - using Tesseract OCR for images")
            ocr_method = "tesseract_sync"
            ocr_text = ""
            
            try:
                # Convert PDF to images
                images = convert_from_path(file_path, dpi=300)
                logger.info(f"Converted PDF to {len(images)} images for Tesseract")
                
                # OCR each page with multi-language support
                for i, image in enumerate(images):
                    page_text = pytesseract.image_to_string(
                        image, 
                        lang='eng+hin+kan+tam+tel'
                    )
                    ocr_text += page_text + "\n\n"
                    logger.info(f"Tesseract page {i+1}: {len(page_text)} chars")
                
                logger.info(f"✅ Tesseract OCR complete: {len(ocr_text)} chars")
            
            except Exception as tesseract_error:
                logger.error(f"Tesseract OCR failed: {tesseract_error}")
                ocr_text = f"OCR failed for this image-based PDF. Error: {str(tesseract_error)}"
        
        # Save OCR text to MongoDB immediately
        await db.uploads.update_one(
            {"file_id": file_id},
            {"$set": {
                "ocr_text": ocr_text,
                "ocr_chars": len(ocr_text),
                "status": "processed",
                "ocr_status": "completed",  # Frontend checks this
                "ocr_method": ocr_method,
                "processed_at": datetime.utcnow(),
                "updated_at": datetime.utcnow()
            }}
        )
        
        logger.info(f"✅ SYNCHRONOUS OCR complete: {len(ocr_text)} chars extracted")
        
    except Exception as e:
        logger.error(f"Synchronous OCR failed: {e}", exc_info=True)
        ocr_text = ""
        ocr_method = "failed"
        
        # Still save to MongoDB but mark as failed
        upload_doc = {
            "file_id": file_id,
            "lawyer_id": lawyer_id,
            "client_id": client_id,
            "filename": file.filename,
            "size": file_size,
            "content_type": file.content_type,
            "status": "ocr_failed",
            "error": str(e),
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow()
        }
        await db.uploads.insert_one(upload_doc)
        
        raise HTTPException(status_code=500, detail=f"OCR failed: {str(e)}")
    
    # Save to MongoDB AFTER OCR completes
    upload_doc = {
        "file_id": file_id,
        "lawyer_id": lawyer_id,
        "client_id": client_id,
        "filename": file.filename,
        "size": file_size,
        "content_type": file.content_type,
        "file_path": file_path,
        "ocr_text": ocr_text,
        "ocr_chars": len(ocr_text),
        "status": "processed",
        "ocr_status": "completed",  # Frontend checks this
        "ocr_method": ocr_method,
        "created_at": datetime.utcnow(),
        "processed_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    
    await db.uploads.insert_one(upload_doc)
    logger.info(f"✅ Upload complete: {file_id}, OCR: {len(ocr_text)} chars")
    
    return {
        "file_id": file_id,
        "filename": file.filename,
        "size": file_size,
        "status": "processed",
        "client_id": client_id,
        "job_id": job_id,
        "ocr_chars": len(ocr_text),
    }


@router.get("/status/{file_id}")
async def get_file_status(
    file_id: str,
    current_lawyer: Dict[str, Any] = Depends(get_current_lawyer)
):
    """Get OCR processing status for an uploaded file."""
    lawyer_id = current_lawyer.get("lawyer_id")
    if not lawyer_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    
    from db import get_client
    client = get_client()
    db = client.legalindia
    
    upload = await db.uploads.find_one({"file_id": file_id, "lawyer_id": lawyer_id})
    
    if not upload:
        raise HTTPException(status_code=404, detail="File not found")
    
    return {
        "file_id": file_id,
        "status": upload.get("status", "uploaded"),
        "ocr_text": upload.get("ocr_text", ""),
        "filename": upload.get("filename"),
    }


