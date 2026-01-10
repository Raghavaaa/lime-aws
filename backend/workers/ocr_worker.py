"""
OCR Worker - Asyncio Background Processing
==========================================

NEVER run OCR inline on API threads.

Features:
- Concurrency limit per worker (default: 2)
- Temp file isolation and cleanup
- Size/page limits enforcement
- Dead Letter Queue for failures
- Tenant isolation

Limits:
- Max file size: 50MB
- Max pages: 100
- Concurrency per worker: 2
- Timeout: 5 minutes

Usage:
    # Submit job (returns immediately)
    job_id = await submit_ocr_job(tenant_id, file_path)

    # Check status
    status = await get_ocr_status(job_id)
"""

import os
import tempfile
import shutil
import logging
import asyncio
from typing import Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime

from .job_queue import JobQueue, JobStatus, Job, get_job_queue

logger = logging.getLogger(__name__)


@dataclass
class OCRConfig:
    """OCR processing configuration."""
    max_file_size_mb: int = 50
    max_pages: int = 100
    timeout_seconds: int = 300
    max_concurrent_per_worker: int = 2
    cleanup_temp_files: bool = True
    temp_dir: str = "/tmp/legalindia_ocr"


# Default config
DEFAULT_OCR_CONFIG = OCRConfig()


class OCRWorker:
    """
    Asyncio-based OCR worker.

    Processes OCR jobs from the Redis queue with:
    - Concurrency control via semaphore
    - Temp file isolation
    - Automatic cleanup
    - DLQ for failures
    """

    def __init__(
        self,
        job_queue: JobQueue,
        config: OCRConfig = None,
    ):
        self.job_queue = job_queue
        self.config = config or DEFAULT_OCR_CONFIG
        self._semaphore = asyncio.Semaphore(self.config.max_concurrent_per_worker)
        self._running = False
        self._tasks: list = []

    async def start(self) -> None:
        """Start the OCR worker loop."""
        self._running = True
        logger.info(f"OCR Worker started (concurrency={self.config.max_concurrent_per_worker})")

        while self._running:
            try:
                # Get next job from queue (blocking with timeout)
                job_id = await self.job_queue.get_next_job("ocr", timeout=5)

                if job_id:
                    # Process with concurrency control
                    task = asyncio.create_task(self._process_with_semaphore(job_id))
                    self._tasks.append(task)

                    # Cleanup completed tasks
                    self._tasks = [t for t in self._tasks if not t.done()]

            except asyncio.CancelledError:
                logger.info("OCR Worker shutting down...")
                break
            except Exception as e:
                logger.error(f"OCR Worker error: {e}")
                await asyncio.sleep(1)

        # Wait for pending tasks
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

    async def stop(self) -> None:
        """Stop the OCR worker gracefully."""
        self._running = False
        logger.info("OCR Worker stop requested")

    async def _process_with_semaphore(self, job_id: str) -> None:
        """Process job with concurrency control."""
        async with self._semaphore:
            await self._process_job(job_id)

    async def _process_job(self, job_id: str) -> None:
        """Process a single OCR job."""
        workspace = None
        start_time = datetime.utcnow()

        try:
            # Get job details
            job = await self.job_queue.get_status(job_id)
            if not job:
                logger.warning(f"Job not found: {job_id}")
                return

            # Update status to processing
            await self.job_queue.update_status(job_id, JobStatus.PROCESSING)

            logger.info(
                f"OCR task started: {job_id} (tenant={job.tenant_id})"
            )

            # Extract payload
            file_path = job.payload.get("file_path")
            file_type = job.payload.get("file_type", "pdf")
            options = job.payload.get("options", {})

            if not file_path:
                raise ValueError("Missing file_path in job payload")

            # Validate file size
            _validate_file_size(file_path, self.config.max_file_size_mb)

            # Create isolated workspace
            workspace = _create_temp_workspace(
                job.tenant_id,
                job_id,
                self.config.temp_dir
            )

            # Copy file to workspace (isolation)
            workspace_file = os.path.join(workspace, os.path.basename(file_path))
            shutil.copy2(file_path, workspace_file)

            # Process with timeout
            result = await asyncio.wait_for(
                self._run_ocr(workspace_file, workspace, file_type, options),
                timeout=self.config.timeout_seconds
            )

            # Calculate duration
            duration_ms = (datetime.utcnow() - start_time).total_seconds() * 1000

            # Update status to completed
            await self.job_queue.update_status(
                job_id,
                JobStatus.COMPLETED,
                result={
                    "text": result.get("text", ""),
                    "pages": result.get("pages", 0),
                    "duration_ms": duration_ms,
                }
            )

            logger.info(
                f"OCR task completed: {job_id} "
                f"(pages={result.get('pages', 0)}, duration={duration_ms:.0f}ms)"
            )

        except asyncio.TimeoutError:
            logger.error(f"OCR task timeout: {job_id}")
            await self._handle_failure(job_id, "Task timeout exceeded")

        except Exception as e:
            logger.error(f"OCR task failed: {job_id} - {e}")
            await self._handle_failure(job_id, str(e))

        finally:
            # ALWAYS cleanup temp files
            if workspace and self.config.cleanup_temp_files:
                _cleanup_temp_workspace(workspace)

    async def _handle_failure(self, job_id: str, error: str) -> None:
        """Handle job failure with retry logic."""
        job = await self.job_queue.get_status(job_id)
        if not job:
            return

        job.error = error

        if job.retries < job.max_retries:
            # Requeue for retry
            await self.job_queue.requeue(job)
        else:
            # Max retries exceeded - send to DLQ
            await self.job_queue.send_to_dlq(job, error)

    async def _run_ocr(
        self,
        file_path: str,
        workspace: str,
        file_type: str,
        options: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Run OCR processing in thread pool.

        OCR is CPU-bound, so we run it in a thread to avoid blocking.
        """
        loop = asyncio.get_event_loop()

        if file_type == "pdf":
            return await loop.run_in_executor(
                None,
                _process_pdf_ocr,
                file_path,
                workspace,
                options,
                self.config.max_pages
            )
        else:
            return await loop.run_in_executor(
                None,
                _process_image_ocr,
                file_path,
                workspace,
                options
            )


# ============================================================================
# Helper Functions
# ============================================================================

def _validate_file_size(file_path: str, max_size_mb: int) -> bool:
    """Validate file size is within limits."""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    file_size_mb = os.path.getsize(file_path) / (1024 * 1024)
    if file_size_mb > max_size_mb:
        raise ValueError(f"File size {file_size_mb:.1f}MB exceeds limit of {max_size_mb}MB")
    return True


def _create_temp_workspace(tenant_id: str, job_id: str, base_dir: str) -> str:
    """
    Create isolated temp workspace for OCR processing.

    Path: /tmp/legalindia_ocr/{tenant_id}/{job_id}/
    """
    workspace = os.path.join(base_dir, tenant_id, job_id)
    os.makedirs(workspace, exist_ok=True)
    return workspace


def _cleanup_temp_workspace(workspace: str) -> None:
    """
    Clean up temp workspace after processing.

    CRITICAL: Don't leave OCR artifacts in /tmp indefinitely.
    """
    try:
        if os.path.exists(workspace):
            shutil.rmtree(workspace)
            logger.debug(f"Cleaned up OCR workspace: {workspace}")
    except Exception as e:
        logger.warning(f"Failed to cleanup workspace {workspace}: {e}")


def _process_pdf_ocr(
    file_path: str,
    workspace: str,
    options: Dict[str, Any],
    max_pages: int,
) -> Dict[str, Any]:
    """
    Process PDF OCR.

    Uses PyMuPDF for text extraction, falls back to Tesseract for images.
    """
    try:
        import fitz  # PyMuPDF

        doc = fitz.open(file_path)

        # Enforce page limit
        if doc.page_count > max_pages:
            doc.close()
            raise ValueError(
                f"PDF has {doc.page_count} pages, exceeds limit of {max_pages}"
            )

        extracted_text = []
        page_count = doc.page_count

        for page_num in range(page_count):
            page = doc[page_num]

            # Try text extraction first
            text = page.get_text()

            if text.strip():
                extracted_text.append(text)
            else:
                # Fall back to OCR for image-based pages
                ocr_text = _ocr_page_image(page, workspace, options)
                extracted_text.append(ocr_text)

        doc.close()

        return {
            "text": "\n\n".join(extracted_text),
            "pages": page_count,
        }

    except ImportError:
        logger.warning("PyMuPDF not available, falling back to basic OCR")
        return _fallback_pdf_ocr(file_path, workspace, options, max_pages)


def _process_image_ocr(
    file_path: str,
    workspace: str,
    options: Dict[str, Any],
) -> Dict[str, Any]:
    """Process image OCR using Tesseract."""
    try:
        import pytesseract
        from PIL import Image

        image = Image.open(file_path)
        text = pytesseract.image_to_string(
            image,
            lang=options.get("language", "eng+hin"),
        )

        return {
            "text": text,
            "pages": 1,
        }

    except ImportError:
        logger.error("pytesseract not available")
        raise RuntimeError("OCR engine not available")


def _ocr_page_image(page, workspace: str, options: Dict[str, Any]) -> str:
    """OCR a single page as image."""
    try:
        import pytesseract
        from PIL import Image

        # Render page as image
        pix = page.get_pixmap(dpi=150)
        img_path = os.path.join(workspace, f"page_{page.number}.png")
        pix.save(img_path)

        # OCR the image
        image = Image.open(img_path)
        text = pytesseract.image_to_string(
            image,
            lang=options.get("language", "eng+hin"),
        )

        # Cleanup page image
        os.remove(img_path)

        return text

    except Exception as e:
        logger.warning(f"Page OCR failed: {e}")
        return ""


def _fallback_pdf_ocr(
    file_path: str,
    workspace: str,
    options: Dict[str, Any],
    max_pages: int,
) -> Dict[str, Any]:
    """Fallback PDF OCR using pdf2image + Tesseract."""
    try:
        from pdf2image import convert_from_path
        import pytesseract

        images = convert_from_path(
            file_path,
            dpi=150,
            first_page=1,
            last_page=max_pages,
        )

        extracted_text = []
        for i, image in enumerate(images):
            text = pytesseract.image_to_string(
                image,
                lang=options.get("language", "eng+hin"),
            )
            extracted_text.append(text)

        return {
            "text": "\n\n".join(extracted_text),
            "pages": len(images),
        }

    except Exception as e:
        logger.error(f"Fallback PDF OCR failed: {e}")
        raise


# ============================================================================
# Public API Functions
# ============================================================================

async def submit_ocr_job(
    tenant_id: str,
    file_path: str,
    file_type: str = "pdf",
    options: Optional[Dict[str, Any]] = None,
    priority: int = 5,
) -> str:
    """
    Submit OCR job to the queue.

    Returns immediately with job_id.

    Args:
        tenant_id: Tenant ID for isolation
        file_path: Path to file
        file_type: "pdf" or "image"
        options: OCR options (language, etc.)
        priority: 1=highest, 10=lowest

    Returns:
        job_id: Unique job identifier
    """
    job_queue = get_job_queue()

    job_id = await job_queue.submit(
        job_type="ocr",
        tenant_id=tenant_id,
        payload={
            "file_path": file_path,
            "file_type": file_type,
            "options": options or {},
        },
        priority=priority,
    )

    return job_id


async def get_ocr_status(job_id: str) -> Optional[Dict[str, Any]]:
    """
    Get OCR job status.

    Returns:
        Dict with status, result (if completed), or error (if failed)
    """
    job_queue = get_job_queue()
    job = await job_queue.get_status(job_id)

    if not job:
        return None

    return {
        "job_id": job.job_id,
        "status": job.status.value if hasattr(job.status, 'value') else job.status,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "completed_at": job.completed_at,
        "result": job.result,
        "error": job.error,
        "retries": job.retries,
    }
