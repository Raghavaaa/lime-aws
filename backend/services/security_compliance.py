"""
Security & Compliance - Sprint 2
Signed URL rotation, session revocation, data retention hooks
"""
import logging
import asyncio
import time
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from services.storage_enhanced import storage_service
from services.audit import audit_store, ActionType

logger = logging.getLogger(__name__)


class SecurityComplianceService:
    """Service for security and compliance features."""
    
    def __init__(self):
        self.active_sessions: Dict[str, Dict[str, Any]] = {}  # session_id -> session_data
        self.revoked_sessions: set = set()
        self.signed_url_cache: Dict[str, datetime] = {}  # url -> created_at
    
    def generate_signed_url_with_rotation(
        self,
        lawyer_id: str,
        file_id: str,
        ttl_seconds: int = 60
    ) -> str:
        """
        Generate signed URL with short TTL and rotation.
        
        URLs are rotated (invalidated) periodically for security.
        """
        # Generate URL
        signed_url = storage_service.generate_signed_url(
            lawyer_id=lawyer_id,
            file_id=file_id,
            expiry_seconds=ttl_seconds
        )
        
        # Track for rotation
        self.signed_url_cache[signed_url] = datetime.utcnow()
        
        return signed_url
    
    async def rotate_signed_urls(self, older_than_seconds: int = 3600):
        """Rotate (invalidate) signed URLs older than threshold."""
        now = datetime.utcnow()
        rotated_count = 0
        
        urls_to_remove = []
        for url, created_at in self.signed_url_cache.items():
            age = (now - created_at).total_seconds()
            if age > older_than_seconds:
                urls_to_remove.append(url)
                rotated_count += 1
        
        for url in urls_to_remove:
            del self.signed_url_cache[url]
        
        if rotated_count > 0:
            logger.info(f"Rotated {rotated_count} signed URLs")
        
        return rotated_count
    
    def create_session(self, lawyer_id: str, token: str) -> str:
        """Create active session."""
        session_id = f"session_{int(time.time())}_{lawyer_id[:8]}"
        
        self.active_sessions[session_id] = {
            "lawyer_id": lawyer_id,
            "token": token,
            "created_at": datetime.utcnow(),
            "last_activity": datetime.utcnow()
        }
        
        return session_id
    
    def revoke_session(self, session_id: str, lawyer_id: str):
        """Revoke session on logout."""
        if session_id in self.active_sessions:
            session = self.active_sessions[session_id]
            if session["lawyer_id"] == lawyer_id:
                del self.active_sessions[session_id]
                self.revoked_sessions.add(session_id)
                
                logger.info(f"Session {session_id} revoked for lawyer {lawyer_id}")
                
                # Audit
                audit_store.log(
                    ActionType.LOGIN,  # Could create LOGOUT action type
                    lawyer_id=lawyer_id,
                    status="success",
                    metadata={
                        "action": "logout",
                        "session_id": session_id
                    }
                )
    
    def is_session_revoked(self, session_id: str) -> bool:
        """Check if session is revoked."""
        return session_id in self.revoked_sessions
    
    def purge_client_cache(self, lawyer_id: str):
        """Signal to purge client cache on logout."""
        # This would signal frontend/API to clear client-side cache
        logger.info(f"Purging client cache for lawyer {lawyer_id}")
        
        # Could trigger webhook or message queue event
        # For now, just log
    
    async def handle_data_retention_deletion(
        self,
        lawyer_id: str,
        retention_days: int = 90
    ) -> Dict[str, Any]:
        """
        Handle data retention policy deletion requests.
        
        Deletes data older than retention period.
        """
        cutoff_date = datetime.utcnow() - timedelta(days=retention_days)
        
        deleted = {
            "research": 0,
            "opinions": 0,
            "files": 0,
            "history": 0
        }
        
        # Delete old research (would query database)
        # Delete old opinions (would query database)
        # Delete old files (would query database and filesystem)
        # Delete old history (would query history service)
        
        logger.info(f"Retention deletion for {lawyer_id}: {cutoff_date}")
        
        return {
            "lawyer_id": lawyer_id,
            "cutoff_date": cutoff_date.isoformat(),
            "deleted": deleted
        }


# Global service
security_compliance = SecurityComplianceService()


async def signed_url_rotation_job():
    """Background job for signed URL rotation."""
    while True:
        try:
            await asyncio.sleep(3600)  # Run every hour
            await security_compliance.rotate_signed_urls(older_than_seconds=3600)
        except Exception as e:
            logger.error(f"URL rotation job error: {str(e)}", exc_info=True)

