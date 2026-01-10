"""
Performance Services - Sprint 2
Caching, async job queue, progress polling
"""
import logging
import asyncio
import hashlib
import json
from typing import Dict, Any, Optional
from datetime import datetime, timedelta
from enum import Enum

logger = logging.getLogger(__name__)


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class AsyncJobQueue:
    """Async job queue for OCR and opinion generation."""
    
    def __init__(self):
        self.jobs: Dict[str, Dict[str, Any]] = {}
        self.queue = asyncio.Queue()
    
    async def enqueue_job(
        self,
        job_type: str,
        lawyer_id: str,
        data: Dict[str, Any]
    ) -> str:
        """Enqueue async job."""
        job_id = f"job_{int(datetime.utcnow().timestamp())}_{lawyer_id[:8]}"
        
        job = {
            "job_id": job_id,
            "job_type": job_type,  # "ocr", "opinion_generation"
            "lawyer_id": lawyer_id,
            "status": JobStatus.PENDING,
            "data": data,
            "created_at": datetime.utcnow(),
            "progress": 0,
            "result": None,
            "error": None
        }
        
        self.jobs[job_id] = job
        await self.queue.put(job_id)
        
        logger.info(f"Enqueued {job_type} job {job_id} for lawyer {lawyer_id}")
        
        return job_id
    
    def get_job_status(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get job status for polling."""
        job = self.jobs.get(job_id)
        if not job:
            return None
        
        return {
            "job_id": job["job_id"],
            "status": job["status"],
            "progress": job["progress"],
            "created_at": job["created_at"].isoformat(),
            "result": job["result"],
            "error": job.get("error")
        }
    
    async def update_job_progress(self, job_id: str, progress: int, result: Any = None):
        """Update job progress."""
        if job_id in self.jobs:
            self.jobs[job_id]["progress"] = progress
            if result:
                self.jobs[job_id]["result"] = result
                self.jobs[job_id]["status"] = JobStatus.COMPLETED
            self.jobs[job_id]["last_updated"] = datetime.utcnow()


# Global instances
job_queue = AsyncJobQueue()
