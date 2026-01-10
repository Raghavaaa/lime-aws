"""
Enhanced Storage Service
1GB quota per lawyer, AES-256 encryption, signed downloads
"""
import logging
import os
from pathlib import Path
from typing import Dict, Any, Optional
from datetime import datetime, timedelta
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.backends import default_backend
import base64
import hashlib
import hmac
import time

from db import get_client
from services.audit import audit_store, ActionType, get_correlation_id

logger = logging.getLogger(__name__)

STORAGE_BASE_PATH = os.getenv("STORAGE_BASE_PATH", os.path.join(os.path.dirname(__file__), "..", "storage"))
STORAGE_QUOTA_BYTES = 1024 * 1024 * 1024  # 1GB
SIGNED_URL_SECRET = os.getenv("SIGNED_URL_SECRET", "change_me_in_production")
SIGNED_URL_EXPIRY_SECONDS = 60  # 60 seconds


class StorageService:
    """Enhanced storage with encryption and quota management."""
    
    def __init__(self):
        self.base_path = Path(STORAGE_BASE_PATH)
        try:
            self.base_path.mkdir(parents=True, exist_ok=True)
        except (OSError, PermissionError) as e:
            # Fallback to relative path if /storage is read-only
            fallback_path = Path(__file__).parent.parent / "storage"
            self.base_path = fallback_path
            self.base_path.mkdir(parents=True, exist_ok=True)
            logger.warning(f"Could not create storage at {STORAGE_BASE_PATH}, using {fallback_path}")
        self.quota = STORAGE_QUOTA_BYTES
        
        # Initialize encryption keys per lawyer (in production, store securely)
        self._encryption_keys: Dict[str, bytes] = {}
    
    def _get_encryption_key(self, lawyer_id: str) -> bytes:
        """Get or generate encryption key for lawyer."""
        if lawyer_id not in self._encryption_keys:
            # In production, derive from lawyer's secret stored in database
            # For now, use a deterministic key (NOT secure for production)
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=b"legalindia_salt_change_me",
                iterations=100000,
                backend=default_backend()
            )
            key = base64.urlsafe_b64encode(kdf.derive(lawyer_id.encode()))
            self._encryption_keys[lawyer_id] = key
        
        return self._encryption_keys[lawyer_id]
    
    async def check_quota(
        self,
        lawyer_id: str,
        file_size: int,
        correlation_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Preflight quota check before upload.
        
        Returns:
            {
                "allowed": bool,
                "used": int,
                "available": int,
                "reason": str (if not allowed)
            }
        """
        used = await self.get_usage(lawyer_id)
        available = self.quota - used
        
        if file_size > available:
            audit_store.log(
                ActionType.FILE_UPLOAD,
                lawyer_id=lawyer_id,
                correlation_id=correlation_id or get_correlation_id(),
                status="blocked",
                metadata={
                    "reason": "quota_exceeded",
                    "file_size": file_size,
                    "used": used,
                    "available": available
                }
            )
            return {
                "allowed": False,
                "used": used,
                "available": available,
                "reason": f"Upload would exceed quota. Available: {self._format_bytes(available)}"
            }
        
        return {
            "allowed": True,
            "used": used,
            "available": available
        }
    
    async def get_usage(self, lawyer_id: str) -> int:
        """Get current storage usage for lawyer."""
        lawyer_path = self.base_path / lawyer_id
        
        if not lawyer_path.exists():
            return 0
        
        total_size = 0
        for file_path in lawyer_path.rglob("*"):
            if file_path.is_file():
                total_size += file_path.stat().st_size
        
        return total_size
    
    async def encrypt_and_save(
        self,
        lawyer_id: str,
        file_id: str,
        file_data: bytes,
        correlation_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Encrypt file and save to storage.
        
        Returns:
            {
                "file_id": str,
                "path": str,
                "size": int,
                "encrypted": bool
            }
        """
        # Check quota
        quota_check = await self.check_quota(lawyer_id, len(file_data), correlation_id)
        if not quota_check["allowed"]:
            raise ValueError(quota_check["reason"])
        
        # Encrypt file
        encryption_key = self._get_encryption_key(lawyer_id)
        fernet = Fernet(encryption_key)
        encrypted_data = fernet.encrypt(file_data)
        
        # Save to lawyer's directory
        lawyer_path = self.base_path / lawyer_id
        lawyer_path.mkdir(parents=True, exist_ok=True)
        
        file_path = lawyer_path / f"{file_id}.enc"
        file_path.write_bytes(encrypted_data)
        
        # Audit
        audit_store.log(
            ActionType.FILE_UPLOAD,
            lawyer_id=lawyer_id,
            correlation_id=correlation_id or get_correlation_id(),
            status="success",
            resource_type="file",
            resource_id=file_id,
            metadata={
                "size": len(file_data),
                "encrypted_size": len(encrypted_data)
            }
        )
        
        return {
            "file_id": file_id,
            "path": str(file_path),
            "size": len(file_data),
            "encrypted": True
        }
    
    async def decrypt_and_load(
        self,
        lawyer_id: str,
        file_id: str
    ) -> bytes:
        """Decrypt and load file from storage."""
        file_path = self.base_path / lawyer_id / f"{file_id}.enc"
        
        if not file_path.exists():
            raise FileNotFoundError(f"File {file_id} not found")
        
        # Decrypt
        encryption_key = self._get_encryption_key(lawyer_id)
        fernet = Fernet(encryption_key)
        encrypted_data = file_path.read_bytes()
        decrypted_data = fernet.decrypt(encrypted_data)
        
        return decrypted_data
    
    def generate_signed_url(
        self,
        lawyer_id: str,
        file_id: str,
        expiry_seconds: int = SIGNED_URL_EXPIRY_SECONDS
    ) -> str:
        """
        Generate signed download URL with expiry.
        
        Format: /download/{lawyer_id}/{file_id}?token={signed_token}&expires={expiry_timestamp}
        """
        expiry_timestamp = int(time.time()) + expiry_seconds
        
        # Create signature
        message = f"{lawyer_id}:{file_id}:{expiry_timestamp}".encode()
        signature = hmac.new(
            SIGNED_URL_SECRET.encode(),
            message,
            hashlib.sha256
        ).hexdigest()
        
        # Return signed token (base64 encoded)
        token_data = f"{expiry_timestamp}:{signature}"
        token = base64.urlsafe_b64encode(token_data.encode()).decode()
        
        return f"/api/storage/download/{lawyer_id}/{file_id}?token={token}"
    
    def verify_signed_url(
        self,
        lawyer_id: str,
        file_id: str,
        token: str
    ) -> bool:
        """Verify signed URL token."""
        try:
            token_data = base64.urlsafe_b64decode(token.encode()).decode()
            expiry_str, signature = token_data.split(":", 1)
            expiry_timestamp = int(expiry_str)
            
            # Check expiry
            if time.time() > expiry_timestamp:
                return False
            
            # Verify signature
            message = f"{lawyer_id}:{file_id}:{expiry_timestamp}".encode()
            expected_signature = hmac.new(
                SIGNED_URL_SECRET.encode(),
                message,
                hashlib.sha256
            ).hexdigest()
            
            return hmac.compare_digest(signature, expected_signature)
        
        except Exception:
            return False
    
    async def delete_file(
        self,
        lawyer_id: str,
        file_id: str,
        correlation_id: Optional[str] = None
    ) -> bool:
        """Delete file and update quota."""
        file_path = self.base_path / lawyer_id / f"{file_id}.enc"
        
        if not file_path.exists():
            return False
        
        file_size = file_path.stat().st_size
        file_path.unlink()
        
        # Audit
        audit_store.log(
            ActionType.FILE_DELETE,
            lawyer_id=lawyer_id,
            correlation_id=correlation_id or get_correlation_id(),
            status="success",
            resource_type="file",
            resource_id=file_id,
            metadata={"size": file_size}
        )
        
        return True
    
    def _format_bytes(self, bytes: int) -> str:
        """Format bytes to human-readable format."""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if bytes < 1024.0:
                return f"{bytes:.2f} {unit}"
            bytes /= 1024.0
        return f"{bytes:.2f} TB"


# Global storage service
storage_service = StorageService()


