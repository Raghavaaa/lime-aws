"""
Streaming Upload Service
========================

Production-grade file upload handling with:
- Streaming validation (size checked during upload, not after)
- PDF page limit enforcement
- Per-tenant rate limiting
- Integration with OCR worker queue

Limits:
- Max file size: 50MB
- Max PDF pages: 100
- Streaming chunks: 64KB

NEVER buffer entire file in memory for large uploads.
"""

import os
import uuid
import logging
import asyncio
import aiofiles
from pathlib import Path
from typing import Optional, Dict, Any, AsyncIterator
from datetime import datetime
from dataclasses import dataclass

from fastapi import UploadFile, HTTPException, Request
from starlette.datastructures import UploadFile as StarletteUploadFile

logger = logging.getLogger(__name__)


@dataclass
class UploadConfig:
    """Upload configuration with production limits."""
    max_file_size_mb: int = 50  # 50MB max
    max_pdf_pages: int = 100    # 100 pages max
    chunk_size: int = 65536     # 64KB chunks
    storage_base_path: str = "./storage"
    allowed_extensions: tuple = ('.pdf', '.doc', '.docx', '.txt', '.jpg', '.jpeg', '.png')
    temp_dir: str = "/tmp/legalindia_uploads"


DEFAULT_UPLOAD_CONFIG = UploadConfig()


class UploadSizeLimitExceeded(Exception):
    """Raised when upload size exceeds limit."""
    pass


class PDFPageLimitExceeded(Exception):
    """Raised when PDF page count exceeds limit."""
    pass


class StreamingUploadService:
    """
    Production file upload service with streaming validation.

    Key features:
    - Validates size DURING upload (not after)
    - Validates PDF pages before accepting
    - Tenant-isolated storage
    - Returns file_id for OCR queue submission
    """

    def __init__(self, config: UploadConfig = None):
        self.config = config or DEFAULT_UPLOAD_CONFIG
        self._max_bytes = self.config.max_file_size_mb * 1024 * 1024

    async def stream_upload(
        self,
        file: UploadFile,
        user_id: str,
        tenant_id: str,
        tab_type: str = "documents",
        client_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Stream upload with real-time size validation.

        Args:
            file: FastAPI UploadFile
            user_id: User ID (for storage path)
            tenant_id: Tenant ID (for isolation)
            tab_type: Upload context
            client_id: Optional client reference

        Returns:
            Dict with file_id, path, size, etc.

        Raises:
            HTTPException: On validation errors
        """
        # Validate extension
        self._validate_extension(file.filename)

        # Generate unique IDs
        file_id = f"upload_{int(datetime.utcnow().timestamp())}_{uuid.uuid4().hex[:8]}"
        safe_filename = f"{file_id}_{Path(file.filename).name}"

        # Create tenant/user-specific storage directory
        storage_dir = Path(self.config.storage_base_path) / tenant_id / user_id / tab_type
        storage_dir.mkdir(parents=True, exist_ok=True)

        file_path = storage_dir / safe_filename
        temp_path = Path(self.config.temp_dir) / tenant_id / f"{file_id}.tmp"
        temp_path.parent.mkdir(parents=True, exist_ok=True)

        total_size = 0

        try:
            # Stream to temp file with size validation
            async with aiofiles.open(temp_path, 'wb') as f:
                async for chunk in self._stream_with_limit(file):
                    total_size += len(chunk)
                    await f.write(chunk)

            # For PDFs, validate page count
            if file.filename.lower().endswith('.pdf'):
                await self._validate_pdf_pages(temp_path)

            # Move to final location
            temp_path.rename(file_path)

            logger.info(
                f"Upload complete: {file_id} ({total_size} bytes) "
                f"tenant={tenant_id} user={user_id}"
            )

            return {
                "file_id": file_id,
                "filename": file.filename,
                "size": total_size,
                "content_type": file.content_type,
                "storage_path": str(file_path),
                "tab_type": tab_type,
                "client_id": client_id,
                "user_id": user_id,
                "tenant_id": tenant_id,
                "created_at": datetime.utcnow().isoformat(),
            }

        except UploadSizeLimitExceeded:
            # Clean up temp file
            if temp_path.exists():
                temp_path.unlink()
            raise HTTPException(
                status_code=413,
                detail=f"File size exceeds maximum of {self.config.max_file_size_mb}MB"
            )

        except PDFPageLimitExceeded:
            if temp_path.exists():
                temp_path.unlink()
            raise HTTPException(
                status_code=413,
                detail=f"PDF exceeds maximum of {self.config.max_pdf_pages} pages"
            )

        except Exception as e:
            # Clean up on any error
            if temp_path.exists():
                temp_path.unlink()
            logger.error(f"Upload failed: {e}")
            raise HTTPException(status_code=500, detail="Upload failed")

    async def _stream_with_limit(self, file: UploadFile) -> AsyncIterator[bytes]:
        """
        Stream file chunks with size limit enforcement.

        Raises UploadSizeLimitExceeded if limit exceeded during stream.
        """
        total = 0

        while True:
            chunk = await file.read(self.config.chunk_size)
            if not chunk:
                break

            total += len(chunk)
            if total > self._max_bytes:
                raise UploadSizeLimitExceeded(
                    f"Upload size {total} exceeds limit {self._max_bytes}"
                )

            yield chunk

    def _validate_extension(self, filename: str) -> None:
        """Validate file extension."""
        if not filename:
            raise HTTPException(status_code=400, detail="Filename is required")

        ext = Path(filename).suffix.lower()
        if ext not in self.config.allowed_extensions:
            raise HTTPException(
                status_code=400,
                detail=f"File type {ext} not allowed. Allowed: {', '.join(self.config.allowed_extensions)}"
            )

    async def _validate_pdf_pages(self, file_path: Path) -> None:
        """
        Validate PDF page count.

        Run in thread pool to avoid blocking.
        """
        loop = asyncio.get_event_loop()
        page_count = await loop.run_in_executor(
            None,
            self._count_pdf_pages,
            str(file_path)
        )

        if page_count > self.config.max_pdf_pages:
            raise PDFPageLimitExceeded(
                f"PDF has {page_count} pages, exceeds limit of {self.config.max_pdf_pages}"
            )

    @staticmethod
    def _count_pdf_pages(file_path: str) -> int:
        """Count PDF pages (synchronous, for thread pool)."""
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(file_path)
            count = doc.page_count
            doc.close()
            return count
        except ImportError:
            # PyMuPDF not available, skip page validation
            logger.warning("PyMuPDF not available, skipping page count validation")
            return 0
        except Exception as e:
            logger.warning(f"Failed to count PDF pages: {e}")
            return 0

    async def validate_ownership(
        self,
        file_id: str,
        user_id: str,
        tenant_id: str,
        db,  # MongoDB database
    ) -> bool:
        """
        Validate file ownership via database lookup.

        SECURITY: Always verify ownership before allowing file access.
        """
        upload_record = await db.uploads.find_one({
            "file_id": file_id,
            "user_id": user_id,
            "tenant_id": tenant_id,
        })

        return upload_record is not None

    def get_file_path(
        self,
        file_id: str,
        user_id: str,
        tenant_id: str,
    ) -> Optional[Path]:
        """
        Get file path for a validated upload.

        SECURITY: Path is constructed from tenant/user IDs, not from user input.
        """
        base_dir = Path(self.config.storage_base_path) / tenant_id / user_id

        # Search for file in user's directories
        for file_path in base_dir.rglob(f"{file_id}_*"):
            if file_path.is_file():
                return file_path

        return None


# Singleton instance
_upload_service: Optional[StreamingUploadService] = None


def get_upload_service(config: UploadConfig = None) -> StreamingUploadService:
    """Get or create upload service instance."""
    global _upload_service

    if _upload_service is None:
        _upload_service = StreamingUploadService(config)

    return _upload_service


# FastAPI dependency
async def get_upload_service_dep() -> StreamingUploadService:
    """FastAPI dependency for upload service."""
    return get_upload_service()
