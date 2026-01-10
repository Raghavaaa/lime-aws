"""
PDF OCR API Routes
Converts uploaded PDFs to searchable format with text layer
"""
import os
import logging
from fastapi import APIRouter, UploadFile, File, HTTPException, BackgroundTasks, Depends, Query
from fastapi.responses import FileResponse
from typing import Optional, List
from datetime import datetime
import shutil
from pathlib import Path
import asyncio

import sys
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

# Clerk authentication
from auth.clerk import verify_clerk_token as get_current_user

from services.pdf_ocr_service import pdf_ocr_service
from database.mongodb import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/pdf", tags=["PDF OCR"])

# Storage for OCR PDFs
OCR_PDF_DIR = Path("backend/ocr_pdfs")
OCR_PDF_DIR.mkdir(exist_ok=True, parents=True)

@router.post("/ocr")
async def convert_pdf_to_searchable(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    languages: Optional[str] = Query(None, description="Comma-separated language codes (e.g., 'eng,kan,hin')"),
    force_ocr: bool = Query(False, description="Force OCR even if text exists"),
    current_user: dict = Depends(get_current_user)
):
    """
    Convert uploaded PDF to searchable format with OCR text layer
    
    - Preserves original images and layout
    - Adds invisible text layer for search/copy/paste
    - Supports multiple Indian languages
    - Auto-detects language if not specified
    """
    try:
        # Validate file type
        if not file.filename.endswith('.pdf'):
            raise HTTPException(status_code=400, detail="Only PDF files are supported")
        
        lawyer_id = current_user.get("lawyer_id") or current_user.get("_id")
        
        # Create unique file ID
        import uuid
        file_id = str(uuid.uuid4())
        
        # Save uploaded PDF temporarily
        temp_input = OCR_PDF_DIR / f"temp_input_{file_id}.pdf"
        with open(temp_input, "wb") as f:
            shutil.copyfileobj(file.file, f)
        
        input_size = os.path.getsize(temp_input)
        logger.info(f"PDF uploaded: {file.filename} ({input_size / (1024*1024):.2f} MB)")
        
        # Parse languages
        lang_list = None
        if languages:
            lang_list = [lang.strip() for lang in languages.split(',')]
        
        # Output path
        output_filename = f"{file_id}_searchable_{file.filename}"
        output_path = OCR_PDF_DIR / output_filename
        
        # Store job info in database
        db = await get_db()
        job_doc = {
            "job_id": file_id,
            "lawyer_id": lawyer_id,
            "original_filename": file.filename,
            "output_filename": output_filename,
            "status": "processing",
            "languages": lang_list,
            "force_ocr": force_ocr,
            "created_at": datetime.utcnow(),
            "input_size": input_size
        }
        
        await db.pdf_ocr_jobs.insert_one(job_doc)
        
        # Return immediately, process in background
        background_tasks.add_task(
            process_pdf_ocr,
            file_id,
            str(temp_input),
            str(output_path),
            lang_list,
            force_ocr,
            lawyer_id
        )
        
        return {
            "job_id": file_id,
            "status": "processing",
            "message": "PDF OCR conversion started",
            "original_filename": file.filename,
            "estimated_time": "30-120 seconds depending on page count"
        }
        
    except Exception as e:
        logger.error(f"PDF OCR upload failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


async def process_pdf_ocr(
    job_id: str,
    input_path: str,
    output_path: str,
    languages: Optional[List[str]],
    force_ocr: bool,
    lawyer_id: str
):
    """Background task to process PDF OCR"""
    db = await get_db()
    
    try:
        logger.info(f"Starting OCR processing for job {job_id}")
        
        # Update status
        await db.pdf_ocr_jobs.update_one(
            {"job_id": job_id},
            {"$set": {"status": "converting", "started_at": datetime.utcnow()}}
        )
        
        # Run OCR conversion (blocking, but in background task)
        result = await asyncio.to_thread(
            pdf_ocr_service.convert_to_searchable_pdf,
            input_path,
            output_path,
            languages=languages,
            force_ocr=force_ocr
        )
        
        # Get quality report
        quality = await asyncio.to_thread(
            pdf_ocr_service.get_ocr_quality_report,
            output_path
        )
        
        # Update job with success
        await db.pdf_ocr_jobs.update_one(
            {"job_id": job_id},
            {"$set": {
                "status": "completed",
                "output_path": output_path,
                "output_size": result.get('output_size'),
                "page_count": result.get('page_count'),
                "processing_time": result.get('processing_time'),
                "languages_used": result.get('languages'),
                "quality_report": quality,
                "completed_at": datetime.utcnow()
            }}
        )
        
        # Clean up temp input
        try:
            os.remove(input_path)
        except:
            pass
        
        logger.info(f"OCR processing completed for job {job_id}: {result.get('page_count')} pages")
        
    except Exception as e:
        logger.error(f"OCR processing failed for job {job_id}: {e}", exc_info=True)
        
        # Update job with error
        await db.pdf_ocr_jobs.update_one(
            {"job_id": job_id},
            {"$set": {
                "status": "failed",
                "error": str(e),
                "failed_at": datetime.utcnow()
            }}
        )
        
        # Clean up temp input
        try:
            os.remove(input_path)
        except:
            pass


@router.get("/ocr/status/{job_id}")
async def get_ocr_job_status(
    job_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get status of PDF OCR conversion job"""
    try:
        db = await get_db()
        job = await db.pdf_ocr_jobs.find_one({"job_id": job_id})
        
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        
        # Remove MongoDB _id for JSON serialization
        job.pop('_id', None)
        
        return job
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get job status: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/ocr/download/{job_id}")
async def download_searchable_pdf(
    job_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Download the converted searchable PDF"""
    try:
        db = await get_db()
        job = await db.pdf_ocr_jobs.find_one({"job_id": job_id})
        
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        
        if job['status'] != 'completed':
            raise HTTPException(status_code=400, detail=f"Job status: {job['status']}")
        
        output_path = job.get('output_path')
        if not output_path or not os.path.exists(output_path):
            raise HTTPException(status_code=404, detail="Output file not found")
        
        output_filename = job.get('output_filename', 'searchable.pdf')
        
        return FileResponse(
            output_path,
            media_type='application/pdf',
            filename=output_filename,
            headers={
                "Content-Disposition": f'attachment; filename="{output_filename}"'
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to download PDF: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/ocr/jobs")
async def list_ocr_jobs(
    current_user: dict = Depends(get_current_user),
    status: Optional[str] = Query(None, description="Filter by status"),
    limit: int = Query(20, le=100)
):
    """List OCR conversion jobs for current user"""
    try:
        lawyer_id = current_user.get("lawyer_id") or current_user.get("_id")
        
        db = await get_db()
        query = {"lawyer_id": lawyer_id}
        
        if status:
            query["status"] = status
        
        jobs = await db.pdf_ocr_jobs.find(query).sort("created_at", -1).limit(limit).to_list(limit)
        
        # Remove MongoDB _id
        for job in jobs:
            job.pop('_id', None)
        
        return {
            "jobs": jobs,
            "total": len(jobs)
        }
        
    except Exception as e:
        logger.error(f"Failed to list jobs: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/ocr/{job_id}")
async def delete_ocr_job(
    job_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Delete OCR job and associated files"""
    try:
        db = await get_db()
        job = await db.pdf_ocr_jobs.find_one({"job_id": job_id})
        
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        
        # Delete output file if exists
        output_path = job.get('output_path')
        if output_path and os.path.exists(output_path):
            os.remove(output_path)
        
        # Delete job from database
        await db.pdf_ocr_jobs.delete_one({"job_id": job_id})
        
        return {"message": "Job deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete job: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

