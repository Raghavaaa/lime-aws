"""
Audit Trail System
Tracks all actions with correlation IDs and PII-safe metrics
"""
import logging
import uuid
from typing import Dict, Any, Optional
from datetime import datetime
from enum import Enum
from pydantic import BaseModel

logger = logging.getLogger(__name__)


class ActionType(str, Enum):
    """Types of actions to audit."""
    LOGIN = "login"
    LOGOUT = "logout"
    PROFILE_UPDATE = "profile_update"
    CLIENT_CREATE = "client_create"
    CLIENT_UPDATE = "client_update"
    CLIENT_DELETE = "client_delete"
    RESEARCH_QUERY = "research_query"
    OPINION_GENERATE = "opinion_generate"
    OPINION_RECTIFY = "opinion_rectify"
    FILE_UPLOAD = "file_upload"
    FILE_DELETE = "file_delete"
    PIPELINE_EXECUTE = "pipeline_execute"
    HISTORY_RESTORE = "history_restore"


class AuditEntry(BaseModel):
    """Audit trail entry."""
    correlation_id: str
    action_type: ActionType
    lawyer_id: str
    timestamp: datetime
    status: str  # "success", "failure", "error"
    
    # Request details
    request_path: Optional[str] = None
    request_method: Optional[str] = None
    
    # Resource details
    resource_type: Optional[str] = None  # "client", "file", "opinion", etc.
    resource_id: Optional[str] = None
    
    # Pipeline/model details
    pipeline_id: Optional[str] = None
    model_used: Optional[str] = None
    tokens_used: Optional[int] = None
    cost_hint: Optional[float] = None
    
    # Metadata (PII-safe)
    metadata: Dict[str, Any] = {}
    
    # Error details (if any)
    error_type: Optional[str] = None
    error_message: Optional[str] = None


class AuditStore:
    """In-memory audit store. In production, use database."""
    
    def __init__(self):
        self.entries: list[AuditEntry] = []
        self.max_entries = 10000  # Keep last 10k entries
    
    def log(
        self,
        action_type: ActionType,
        lawyer_id: str,
        correlation_id: Optional[str] = None,
        status: str = "success",
        **kwargs
    ) -> str:
        """
        Log an audit entry.
        
        Returns:
            correlation_id for this entry
        """
        if not correlation_id:
            correlation_id = str(uuid.uuid4())
        
        entry = AuditEntry(
            correlation_id=correlation_id,
            action_type=action_type,
            lawyer_id=lawyer_id,
            timestamp=datetime.utcnow(),
            status=status,
            **kwargs
        )
        
        self.entries.append(entry)
        
        # Trim if too large
        if len(self.entries) > self.max_entries:
            self.entries = self.entries[-self.max_entries:]
        
        # Log to logger as well
        logger.info(
            f"Audit: {action_type.value} | lawyer_id={lawyer_id} | "
            f"correlation_id={correlation_id} | status={status}",
            extra={
                "audit_entry": entry.dict(),
                "correlation_id": correlation_id
            }
        )
        
        return correlation_id
    
    def get_entries(
        self,
        lawyer_id: Optional[str] = None,
        action_type: Optional[ActionType] = None,
        limit: int = 100
    ) -> list[AuditEntry]:
        """Get audit entries with filters."""
        entries = self.entries.copy()
        
        if lawyer_id:
            entries = [e for e in entries if e.lawyer_id == lawyer_id]
        
        if action_type:
            entries = [e for e in entries if e.action_type == action_type]
        
        # Sort by timestamp (newest first)
        entries.sort(key=lambda e: e.timestamp, reverse=True)
        
        return entries[:limit]
    
    def get_entry_by_correlation_id(self, correlation_id: str) -> Optional[AuditEntry]:
        """Get audit entry by correlation ID."""
        for entry in self.entries:
            if entry.correlation_id == correlation_id:
                return entry
        return None


# Global audit store
audit_store = AuditStore()


def get_correlation_id() -> str:
    """Generate a new correlation ID."""
    return str(uuid.uuid4())


