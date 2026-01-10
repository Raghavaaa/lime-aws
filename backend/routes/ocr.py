"""
OCR Routes - Extract text from uploaded documents
Supports PDF, DOCX, Images with Indian language support
"""
import logging
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel

logger = logging.getLogger(__name__)

# Use tenant guard for lawyer-scoped OCR with proper lawyer_id
try:
    from middleware.tenant_guard import get_current_lawyer
except ImportError:
    from fastapi.security import HTTPBearer
    security = HTTPBearer()
    async def get_current_lawyer(credentials = None):
        return {"lawyer_id": "default", "clerk_user_id": "default", "email": "default"}

router = APIRouter(prefix="/ocr", tags=["OCR"])


class OCRResponse(BaseModel):
    """OCR extraction response"""
    file_id: str
    raw_text: str
    pages: List[Dict[str, Any]]
    total_chars: int
    total_pages: int
    languages_detected: List[str]
    ocr_method: str
    processing_time: float


class OCRPageResponse(BaseModel):
    """Single page OCR data"""
    page_num: int
    text: str
    confidence: float
    layout: List[Dict[str, Any]]


@router.post("/extract", response_model=OCRResponse)
async def extract_text_from_document(
    file_id: str,
    languages: Optional[List[str]] = Query(default=None),
    current_lawyer: Dict[str, Any] = Depends(get_current_lawyer)
):
    """
    Extract text from uploaded document using complete OCR pipeline.
    
    Supports:
    - PDF (text-based and scanned/image)
    - DOCX, DOC
    - Images (JPG, PNG, TIFF, etc.)
    
    Languages:
    - English (eng)
    - Hindi (hin)
    - Kannada (kan)
    - Tamil (tam)
    - Telugu (tel)
    - Malayalam (mal)
    - Marathi (mar)
    - Bengali (ben)
    - Gujarati (guj)
    - Punjabi (pan)
    - Oriya (ori)
    
    Returns:
        {
            "raw_text": "Full extracted text",
            "pages": [
                {
                    "page_num": 1,
                    "text": "Page 1 text",
                    "confidence": 0.95,
                    "layout": [{"text": "word", "bbox": [x,y,w,h], "confidence": 0.9}]
                }
            ],
            "total_chars": 1234,
            "total_pages": 5,
            "languages_detected": ["eng", "hin"],
            "ocr_method": "tesseract|paddle|pymupdf",
            "processing_time": 12.5
        }
    """
    lawyer_id = current_lawyer.get("lawyer_id")
    if not lawyer_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    
    # Get file info from database
    from db import get_client
    client = get_client()
    db = client.legalindia
    
    file_doc = await db.uploads.find_one({"file_id": file_id, "lawyer_id": lawyer_id})
    
    if not file_doc:
        raise HTTPException(status_code=404, detail="File not found or access denied")
    
    # Get file path
    import os
    upload_dir = os.path.join(os.getcwd(), "uploads", lawyer_id)
    file_path = os.path.join(upload_dir, f"{file_id}_{file_doc['filename']}")
    
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found on disk")
    
    # Run OCR
    logger.info(f"Starting OCR extraction for file_id={file_id}")
    
    from services.ocr_pipeline import process_document_ocr
    
    if languages is None:
        languages = ["eng", "hin", "kan", "tam", "tel"]  # Default languages
    
    ocr_result = await process_document_ocr(file_path, file_id, lawyer_id, languages)
    
    # Update database with OCR results
    await db.uploads.update_one(
        {"file_id": file_id},
        {"$set": {
            "ocr_status": "completed" if ocr_result["total_chars"] > 0 else "failed",
            "ocr_text": ocr_result["raw_text"],
            "ocr_data": {
                "pages": ocr_result["pages"],
                "total_chars": ocr_result["total_chars"],
                "total_pages": ocr_result["total_pages"],
                "languages": ocr_result["languages_detected"],
                "method": ocr_result["ocr_method"],
                "processing_time": ocr_result["processing_time"]
            },
            "ocr_confidence": sum(p.get("confidence", 0) for p in ocr_result["pages"]) / len(ocr_result["pages"]) if ocr_result["pages"] else 0.0
        }}
    )
    
    logger.info(f"OCR extraction complete: {ocr_result['total_chars']} characters from {ocr_result['total_pages']} pages")
    
    return ocr_result


@router.get("/status/{file_id}")
async def get_ocr_status(
    file_id: str,
    current_lawyer: Dict[str, Any] = Depends(get_current_lawyer)
):
    """Get OCR processing status for a file"""
    lawyer_id = current_lawyer.get("lawyer_id")
    
    from db import get_client
    client = get_client()
    db = client.legalindia
    
    file_doc = await db.uploads.find_one({"file_id": file_id, "lawyer_id": lawyer_id})
    
    if not file_doc:
        raise HTTPException(status_code=404, detail="File not found")
    
    ocr_status = file_doc.get("ocr_status", "pending")
    status = file_doc.get("status", "pending")
    
    # Normalize status for frontend compatibility
    if ocr_status == "completed" or status == "processed":
        normalized_status = "completed"
    elif ocr_status == "failed" or status == "ocr_failed":
        normalized_status = "failed"
    else:
        normalized_status = ocr_status
    
    return {
        "file_id": file_id,
        "filename": file_doc.get("filename"),
        "ocr_status": normalized_status,  # Normalized status
        "status": status,  # Also return original status for compatibility
        "ocr_text": file_doc.get("ocr_text", ""),
        "ocr_confidence": file_doc.get("ocr_confidence", 0.0),
        "ocr_data": file_doc.get("ocr_data", {}),
        "total_chars": len(file_doc.get("ocr_text", "")),
        "total_pages": file_doc.get("ocr_data", {}).get("total_pages", 0)
    }


@router.get("/text/{file_id}")
async def get_extracted_text(
    file_id: str,
    page: Optional[int] = Query(default=None, description="Specific page number (1-indexed)"),
    current_lawyer: Dict[str, Any] = Depends(get_current_lawyer)
):
    """
    Get extracted OCR text for a file.
    
    Query params:
    - page: Optional page number to get specific page (1-indexed)
    
    Returns raw text or specific page text
    """
    lawyer_id = current_lawyer.get("lawyer_id")
    
    from db import get_client
    client = get_client()
    db = client.legalindia
    
    file_doc = await db.uploads.find_one({"file_id": file_id, "lawyer_id": lawyer_id})
    
    if not file_doc:
        raise HTTPException(status_code=404, detail="File not found")
    
    ocr_data = file_doc.get("ocr_data", {})
    pages = ocr_data.get("pages", [])
    
    if page is not None:
        # Return specific page
        page_data = next((p for p in pages if p["page_num"] == page), None)
        if not page_data:
            raise HTTPException(status_code=404, detail=f"Page {page} not found")
        return {
            "file_id": file_id,
            "page": page,
            "text": page_data["text"],
            "confidence": page_data.get("confidence", 0.0),
            "layout": page_data.get("layout", [])
        }
    else:
        # Return all text
        return {
            "file_id": file_id,
            "raw_text": file_doc.get("ocr_text", ""),
            "total_pages": len(pages),
            "total_chars": len(file_doc.get("ocr_text", "")),
            "pages_available": [p["page_num"] for p in pages]
        }





