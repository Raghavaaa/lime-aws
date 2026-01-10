"""
OCR Display Routes
Fetch and display OCR text for files
"""
import logging
from fastapi import APIRouter, HTTPException
from typing import List
from db import get_client

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ocr", tags=["OCR Display"])


@router.get("/text/{file_id}")
async def get_ocr_text(file_id: str):
    """Get OCR text for a specific file"""
    client = get_client()
    db = client.legalindia
    
    # Check storage collection first
    file_doc = await db.storage.find_one({"file_id": file_id})
    
    if not file_doc:
        raise HTTPException(status_code=404, detail="File not found")
    
    ocr_text = file_doc.get("ocr_text", "")
    
    if not ocr_text:
        # Check OCR results collection
        ocr_doc = await db.ocr_results.find_one({"file_id": file_id})
        if ocr_doc:
            ocr_text = ocr_doc.get("ocr_text", "")
    
    if not ocr_text:
        raise HTTPException(status_code=404, detail="OCR text not found for this file")
    
    return {
        "file_id": file_id,
        "filename": file_doc.get("filename", "Unknown"),
        "ocr_text": ocr_text,
        "char_count": len(ocr_text),
        "word_count": len(ocr_text.split()),
        "processed_at": file_doc.get("processed_at")
    }


@router.get("/text/opinion/{draft_id}")
async def get_opinion_ocr_texts(draft_id: str):
    """Get all OCR texts for an opinion's source files"""
    client = get_client()
    db = client.legalindia
    
    # Find the opinion
    opinion = await db.property_opinions.find_one({"draft_id": draft_id})
    
    if not opinion:
        raise HTTPException(status_code=404, detail="Opinion not found")
    
    # Get file IDs
    file_ids = opinion.get("file_ids", opinion.get("files", []))
    
    if not file_ids:
        raise HTTPException(status_code=404, detail="No files associated with this opinion")
    
    # Collect OCR texts
    ocr_texts = []
    total_chars = 0
    
    for file_id in file_ids:
        file_doc = await db.storage.find_one({"file_id": file_id})
        
        if file_doc and file_doc.get("ocr_text"):
            ocr_text = file_doc["ocr_text"]
            ocr_texts.append({
                "file_id": file_id,
                "filename": file_doc.get("filename", "Unknown"),
                "ocr_text": ocr_text,
                "char_count": len(ocr_text),
                "word_count": len(ocr_text.split())
            })
            total_chars += len(ocr_text)
    
    if not ocr_texts:
        raise HTTPException(status_code=404, detail="No OCR text found for opinion files")
    
    # Combine all texts
    combined_text = "\n\n---\n\n".join([item["ocr_text"] for item in ocr_texts])
    
    return {
        "draft_id": draft_id,
        "files": ocr_texts,
        "combined_text": combined_text,
        "total_chars": total_chars,
        "total_words": len(combined_text.split()),
        "file_count": len(ocr_texts)
    }


@router.get("/list/{client_id}")
async def list_client_ocr_files(client_id: str):
    """List all OCR-processed files for a client"""
    client = get_client()
    db = client.legalindia
    
    files = await db.storage.find({
        "client_id": client_id,
        "ocr_text": {"$exists": True}
    }).sort("uploaded_at", -1).to_list(length=50)
    
    return {
        "client_id": client_id,
        "files": [
            {
                "file_id": f["file_id"],
                "filename": f.get("filename", "Unknown"),
                "ocr_chars": len(f.get("ocr_text", "")),
                "ocr_words": len(f.get("ocr_text", "").split()),
                "uploaded_at": f.get("uploaded_at"),
                "processed_at": f.get("processed_at")
            }
            for f in files
        ],
        "total_files": len(files)
    }


