"""
Job Queue Routes - Sprint 2
Progress polling for async OCR and opinion generation
"""
import logging
from typing import Optional
from fastapi import APIRouter, HTTPException, status, Depends
from pydantic import BaseModel

from middleware.tenant_guard import get_current_lawyer, require_profile_complete
from services.performance import job_queue
from services.opinion_generator import OpinionRequest

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/jobs", tags=["Jobs"])


class OCRJobRequest(BaseModel):
    file_id: str
    file_path: str
    file_type: str
    client_id: Optional[str] = None


@router.post("/ocr")
@require_profile_complete
async def enqueue_ocr_job(
    request: OCRJobRequest,
    current_lawyer: dict = Depends(get_current_lawyer)
):
    """Enqueue OCR job for async processing."""
    lawyer_id = current_lawyer["lawyer_id"]
    
    job_id = await job_queue.enqueue_job(
        job_type="ocr",
        lawyer_id=lawyer_id,
        data={
            "file_id": request.file_id,
            "file_path": request.file_path,
            "file_type": request.file_type,
            "client_id": request.client_id
        }
    )
    
    return {
        "job_id": job_id,
        "status": "pending",
        "message": "OCR job enqueued"
    }


@router.post("/opinion")
@require_profile_complete
async def enqueue_opinion_job(
    request: OpinionRequest,
    current_lawyer: dict = Depends(get_current_lawyer)
):
    """Enqueue opinion generation job for async processing."""
    lawyer_id = current_lawyer["lawyer_id"]
    
    job_id = await job_queue.enqueue_job(
        job_type="opinion_generation",
        lawyer_id=lawyer_id,
        data={
            "client_id": request.client_id,
            "files": request.files,
            "specific_concerns": request.specific_concerns,
            "pipeline_id": request.pipeline_id
        }
    )
    
    return {
        "job_id": job_id,
        "status": "pending",
        "message": "Opinion generation job enqueued"
    }


@router.get("/{job_id}")
@require_profile_complete
async def get_job_status(
    job_id: str,
    current_lawyer: dict = Depends(get_current_lawyer)
):
    """Get job status for polling."""
    status_data = job_queue.get_job_status(job_id)
    
    if not status_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found"
        )
    
    # Verify job belongs to lawyer
    job = job_queue.jobs.get(job_id)
    if job and job["lawyer_id"] != current_lawyer["lawyer_id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied"
        )
    
    return status_data

