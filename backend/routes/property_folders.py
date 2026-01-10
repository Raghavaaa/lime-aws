"""
Property Folders Routes - Windows Explorer Style
Each property = Folder named after document
Shows: uploaded.pdf + Property_Opinion.pdf + additional docs
"""

import logging
import tempfile
import asyncio
from pathlib import Path
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form
from fastapi.responses import FileResponse
from pydantic import BaseModel

from auth.clerk import verify_clerk_token
from services.property_folder_manager import get_property_folder_manager

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/property-folders", tags=["Property Folders"])


class CreateFolderRequest(BaseModel):
    client_id: str
    client_name: str
    document_name: str


class GenerateOpinionRequest(BaseModel):
    client_id: str
    folder_name: str


@router.post("/create")
async def create_property_folder(
    request: CreateFolderRequest,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """Create new property folder named after document"""
    folder_mgr = get_property_folder_manager()
    
    try:
        result = folder_mgr.create_property_folder(
            request.client_id,
            request.client_name,
            request.document_name
        )
        
        return {
            "success": True,
            "folder_name": result["folder_name"],
            "display_name": result["folder_name"].rsplit('_', 2)[0].replace('_', ' ')
        }
        
    except Exception as e:
        logger.error(f"Failed to create folder: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/upload-main")
async def upload_main_document(
    file: UploadFile = File(...),
    client_id: str = Form(...),
    folder_name: str = Form(...),
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """Upload main document to property folder"""
    folder_mgr = get_property_folder_manager()
    
    try:
        temp_path = tempfile.mktemp(suffix=f"_{file.filename}")
        
        with open(temp_path, 'wb') as f:
            content = await file.read()
            f.write(content)
        
        saved_path = folder_mgr.save_uploaded_pdf(
            client_id, folder_name, temp_path, file.filename
        )
        
        # Trigger OCR in background
        asyncio.create_task(process_ocr(client_id, folder_name, saved_path))
        
        return {
            "success": True,
            "filename": file.filename,
            "status": "processing"
        }
        
    except Exception as e:
        logger.error(f"Upload failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/upload-additional")
async def upload_additional_document(
    file: UploadFile = File(...),
    client_id: str = Form(...),
    folder_name: str = Form(...),
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """Upload additional document to existing property folder"""
    folder_mgr = get_property_folder_manager()
    
    try:
        temp_path = tempfile.mktemp(suffix=f"_{file.filename}")
        
        with open(temp_path, 'wb') as f:
            content = await file.read()
            f.write(content)
        
        saved_path = folder_mgr.add_additional_document(
            client_id, folder_name, temp_path, file.filename
        )
        
        return {
            "success": True,
            "filename": file.filename
        }
        
    except Exception as e:
        logger.error(f"Additional upload failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


async def process_ocr(client_id: str, folder_name: str, file_path: str):
    """Background OCR processing"""
    try:
        import PyPDF2
        from pdf2image import convert_from_path
        import pytesseract
        
        ocr_text = ""
        
        # Try PyPDF2 first
        with open(file_path, 'rb') as f:
            reader = PyPDF2.PdfReader(f)
            for page in reader.pages:
                ocr_text += page.extract_text() + "\n"
        
        # If text is too short, use Tesseract
        if len(ocr_text.strip()) < 100:
            images = convert_from_path(file_path, dpi=300)
            ocr_text = ""
            for image in images:
                ocr_text += pytesseract.image_to_string(
                    image, 
                    lang='eng+kan+hin+tam+tel+mal+mar+ben'
                ) + "\n"
        
        # Save OCR text to folder
        folder_mgr = get_property_folder_manager()
        property_folder = folder_mgr.workspace_dir / f"clients/{client_id}/properties/{folder_name}"
        ocr_file = property_folder / "ocr_text.txt"
        
        with open(ocr_file, 'w', encoding='utf-8') as f:
            f.write(ocr_text)
        
        # Update meta
        folder_mgr._update_meta(client_id, folder_name, {
            "status": "ready",
            "ocr_chars": len(ocr_text)
        })
        
        logger.info(f"OCR complete for {folder_name}: {len(ocr_text)} chars")
        
    except Exception as e:
        logger.error(f"OCR failed: {e}")


@router.post("/generate")
async def generate_opinion_for_folder(
    request: GenerateOpinionRequest,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """Generate opinion for property folder"""
    folder_mgr = get_property_folder_manager()
    
    try:
        # Read OCR text
        property_folder = folder_mgr.workspace_dir / f"clients/{request.client_id}/properties/{request.folder_name}"
        ocr_file = property_folder / "ocr_text.txt"
        
        if not ocr_file.exists():
            raise HTTPException(status_code=400, detail="OCR not complete")
        
        with open(ocr_file, 'r') as f:
            ocr_text = f.read()
        
        # Call AI
        import httpx
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                "http://localhost:1001/query",
                json={
                    "query": f"You are a property lawyer. Analyze this document:\n\n{ocr_text[:10000]}\n\nProvide comprehensive property legal opinion.",
                    "max_tokens": 2000
                }
            )
        
        if response.status_code != 200:
            raise HTTPException(status_code=500, detail="AI service unavailable")
        
        opinion_content = response.json().get("answer", "")
        
        # Save as PDF
        folder_mgr.save_opinion_pdf(request.client_id, request.folder_name, opinion_content)
        
        return {
            "success": True,
            "folder_name": request.folder_name,
            "status": "completed"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Opinion generation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/list/{client_id}")
async def list_property_folders(
    client_id: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """List all property folders for client"""
    folder_mgr = get_property_folder_manager()
    
    try:
        folders = folder_mgr.list_property_folders(client_id)
        
        return {
            "client_id": client_id,
            "folders": folders,
            "total": len(folders)
        }
        
    except Exception as e:
        logger.error(f"Failed to list folders: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/download/{client_id}/{folder_name}/{filename}")
async def download_file(
    client_id: str,
    folder_name: str,
    filename: str
):
    """Download file from property folder"""
    folder_mgr = get_property_folder_manager()
    
    try:
        property_folder = folder_mgr.workspace_dir / f"clients/{client_id}/properties/{folder_name}"
        
        # Check main folder
        file_path = property_folder / filename
        
        # Check additional documents folder
        if not file_path.exists():
            file_path = property_folder / f"additional_documents/{filename}"
        
        if not file_path.exists():
            raise HTTPException(status_code=404, detail="File not found")
        
        return FileResponse(
            file_path,
            media_type="application/pdf",
            filename=filename
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Download failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/status/{client_id}/{folder_name}")
async def get_folder_status(
    client_id: str,
    folder_name: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """Get status of property folder"""
    folder_mgr = get_property_folder_manager()
    
    try:
        meta = folder_mgr.get_folder_meta(client_id, folder_name)
        
        if not meta:
            raise HTTPException(status_code=404, detail="Folder not found")
        
        return {
            "folder_name": folder_name,
            "status": meta.get("status"),
            "has_uploaded_pdf": meta.get("has_uploaded_pdf"),
            "has_opinion_pdf": meta.get("has_opinion_pdf"),
            "file_count": meta.get("document_count", 0)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get status: {e}")
        raise HTTPException(status_code=500, detail=str(e))

