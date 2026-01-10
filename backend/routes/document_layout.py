"""
Document Layout API Routes
Provides endpoints to check and analyze document layouts

Endpoints:
- GET /api/v1/documents/{file_id}/layout - Get full document layout
- GET /api/v1/documents/{file_id}/layout/{page_num} - Get specific page layout
- GET /api/v1/documents/{file_id}/layout/sections - Get document sections
"""

import logging
from fastapi import APIRouter, HTTPException, Query, Depends
from typing import Dict, Any, Optional
from services.document_layout_analyzer import get_layout_analyzer, DocumentLayout
from services.document_hash_service import DocumentHashService
from db import get_client
import os

logger = logging.getLogger(__name__)

router = APIRouter()

# Import auth function (same pattern as ocr.py)
try:
    from auth.clerk import verify_clerk_token
except ImportError:
    try:
        from routes.storage import verify_clerk_token
    except ImportError:
        from fastapi.security import HTTPBearer
        security = HTTPBearer()
        async def verify_clerk_token(credentials = None):
            return {"lawyer_id": "default", "email": "default"}


@router.get("/api/v1/documents/{file_id}/layout")
async def get_document_layout(
    file_id: str,
    current_lawyer: Dict[str, Any] = Depends(verify_clerk_token)
) -> Dict[str, Any]:
    """
    Get complete document layout analysis
    
    Returns:
        DocumentLayout with all pages, regions, and sections
    """
    lawyer_id = current_lawyer.get("lawyer_id")
    
    # Get file info from database
    client = get_client()
    db = client.legalindia
    
    file_doc = await db.uploads.find_one({"file_id": file_id, "lawyer_id": lawyer_id})
    
    if not file_doc:
        raise HTTPException(status_code=404, detail="File not found")
    
    # Get file path
    upload_dir = os.path.join(os.getcwd(), "uploads", lawyer_id)
    file_path = os.path.join(upload_dir, f"{file_id}_{file_doc['filename']}")
    
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found on disk")
    
    try:
        # Analyze layout
        analyzer = get_layout_analyzer()
        hash_service = DocumentHashService()
        doc_hash = hash_service.compute_document_hash(file_path)
        
        layout = analyzer.analyze_document(file_path, doc_hash)
        
        return layout.to_dict()
        
    except Exception as e:
        logger.error(f"Layout analysis failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Layout analysis failed: {str(e)}")


@router.get("/api/v1/documents/{file_id}/layout/{page_num}")
async def get_page_layout(
    file_id: str,
    page_num: int,
    current_lawyer: Dict[str, Any] = Depends(verify_clerk_token)
) -> Dict[str, Any]:
    """
    Get layout for a specific page
    
    Args:
        file_id: Document file ID
        page_num: Page number (1-indexed)
    
    Returns:
        PageLayout for the specified page
    """
    lawyer_id = current_lawyer.get("lawyer_id")
    
    # Get file info
    client = get_client()
    db = client.legalindia
    
    file_doc = await db.uploads.find_one({"file_id": file_id, "lawyer_id": lawyer_id})
    
    if not file_doc:
        raise HTTPException(status_code=404, detail="File not found")
    
    # Get file path
    upload_dir = os.path.join(os.getcwd(), "uploads", lawyer_id)
    file_path = os.path.join(upload_dir, f"{file_id}_{file_doc['filename']}")
    
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found on disk")
    
    try:
        import fitz
        
        doc = fitz.open(file_path)
        
        if page_num < 1 or page_num > len(doc):
            doc.close()
            raise HTTPException(
                status_code=400, 
                detail=f"Page {page_num} out of range (1-{len(doc)})"
            )
        
        page = doc[page_num - 1]  # Convert to 0-indexed
        
        # Analyze page
        analyzer = get_layout_analyzer()
        page_layout = analyzer.analyze_page_pymupdf(page, page_num)
        
        doc.close()
        
        return page_layout.to_dict()
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Page layout analysis failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Page layout analysis failed: {str(e)}")


@router.get("/api/v1/documents/{file_id}/layout/sections")
async def get_document_sections(
    file_id: str,
    current_lawyer: Dict[str, Any] = Depends(verify_clerk_token)
) -> Dict[str, Any]:
    """
    Get detected document sections
    
    Returns:
        List of document sections with page ranges
    """
    lawyer_id = current_lawyer.get("lawyer_id")
    
    # Get file info
    client = get_client()
    db = client.legalindia
    
    file_doc = await db.uploads.find_one({"file_id": file_id, "lawyer_id": lawyer_id})
    
    if not file_doc:
        raise HTTPException(status_code=404, detail="File not found")
    
    # Get file path
    upload_dir = os.path.join(os.getcwd(), "uploads", lawyer_id)
    file_path = os.path.join(upload_dir, f"{file_id}_{file_doc['filename']}")
    
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found on disk")
    
    try:
        # Analyze layout
        analyzer = get_layout_analyzer()
        hash_service = DocumentHashService()
        doc_hash = hash_service.compute_document_hash(file_path)
        
        layout = analyzer.analyze_document(file_path, doc_hash)
        
        return {
            "file_id": file_id,
            "document_type": layout.detected_document_type,
            "total_pages": layout.total_pages,
            "sections": [s.to_dict() for s in layout.sections]
        }
        
    except Exception as e:
        logger.error(f"Section detection failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Section detection failed: {str(e)}")


@router.get("/api/v1/documents/{file_id}/layout/summary")
async def get_layout_summary(
    file_id: str,
    current_lawyer: Dict[str, Any] = Depends(verify_clerk_token)
) -> Dict[str, Any]:
    """
    Get summary of document layout (quick overview)
    
    Returns:
        Summary statistics about document layout
    """
    lawyer_id = current_lawyer.get("lawyer_id")
    
    # Get file info
    client = get_client()
    db = client.legalindia
    
    file_doc = await db.uploads.find_one({"file_id": file_id, "lawyer_id": lawyer_id})
    
    if not file_doc:
        raise HTTPException(status_code=404, detail="File not found")
    
    # Get file path
    upload_dir = os.path.join(os.getcwd(), "uploads", lawyer_id)
    file_path = os.path.join(upload_dir, f"{file_id}_{file_doc['filename']}")
    
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found on disk")
    
    try:
        # Analyze layout
        analyzer = get_layout_analyzer()
        hash_service = DocumentHashService()
        doc_hash = hash_service.compute_document_hash(file_path)
        
        layout = analyzer.analyze_document(file_path, doc_hash)
        
        # Calculate statistics
        total_regions = sum(len(page.regions) for page in layout.pages)
        total_headers = sum(len(page.headers) for page in layout.pages)
        total_body = sum(len(page.body_blocks) for page in layout.pages)
        total_footers = sum(len(page.footers) for page in layout.pages)
        total_tables = sum(len(page.tables) for page in layout.pages)
        total_images = sum(len(page.images) for page in layout.pages)
        
        return {
            "file_id": file_id,
            "document_type": layout.detected_document_type,
            "total_pages": layout.total_pages,
            "total_sections": len(layout.sections),
            "regions": {
                "total": total_regions,
                "headers": total_headers,
                "body": total_body,
                "footers": total_footers,
                "tables": total_tables,
                "images": total_images
            },
            "sections": [
                {
                    "type": s.section_type,
                    "title": s.title[:50],
                    "pages": f"{s.start_page}-{s.end_page}"
                }
                for s in layout.sections
            ]
        }
        
    except Exception as e:
        logger.error(f"Layout summary failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Layout summary failed: {str(e)}")

