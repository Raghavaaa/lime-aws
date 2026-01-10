"""
MongoDB Schemas - Simple & Flexible
4 collections: users, research_runs, documents, usage_metrics
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


class ModuleType(str, Enum):
    RESEARCH = "research"
    PROPERTY = "property"
    DRAFTING = "drafting"
    CONSULTATION = "consultation"


# =============================================================================
# USERS
# =============================================================================

class User(BaseModel):
    """User document - synced from Clerk"""
    clerk_user_id: str = Field(..., description="Clerk user ID (primary key)")
    email: str
    name: Optional[str] = None
    plan: str = "free"  # free | pro | enterprise
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    # Optional profile
    phone: Optional[str] = None
    bar_council_number: Optional[str] = None
    firm_name: Optional[str] = None


# =============================================================================
# RESEARCH RUNS
# =============================================================================

class ResearchRun(BaseModel):
    """Research run document - stores any research output"""
    clerk_user_id: str
    module: ModuleType

    # Input
    query: str
    client_id: Optional[str] = None

    # Output (flexible schema)
    result: Dict[str, Any] = {}

    # Metadata
    status: str = "completed"  # pending | running | completed | failed
    duration_ms: Optional[int] = None
    model_used: Optional[str] = None
    tokens_used: Optional[int] = None

    created_at: datetime = Field(default_factory=datetime.utcnow)


# =============================================================================
# DOCUMENTS (OCR / Uploads)
# =============================================================================

class Document(BaseModel):
    """Document upload - for OCR and file processing"""
    clerk_user_id: str
    module: ModuleType

    # File info
    filename: str
    file_path: str  # Local path or S3 key
    file_size: int
    mime_type: str

    # OCR result (if applicable)
    ocr_text: Optional[str] = None
    ocr_status: str = "pending"  # pending | processing | completed | failed

    # Metadata
    created_at: datetime = Field(default_factory=datetime.utcnow)


# =============================================================================
# USAGE METRICS
# =============================================================================

class UsageMetric(BaseModel):
    """Usage tracking document"""
    clerk_user_id: str
    month: str  # "2024-01" format

    # Counters
    research_count: int = 0
    property_count: int = 0
    drafting_count: int = 0
    consultation_count: int = 0
    ocr_pages: int = 0

    # Limits (from plan)
    research_limit: int = 50  # Free tier default
    property_limit: int = 10
    drafting_limit: int = 20

    updated_at: datetime = Field(default_factory=datetime.utcnow)


# =============================================================================
# HELPER: Create indexes
# =============================================================================

INDEXES = {
    "users": [
        {"keys": [("clerk_user_id", 1)], "unique": True},
        {"keys": [("email", 1)], "unique": True},
    ],
    "research_runs": [
        {"keys": [("clerk_user_id", 1), ("created_at", -1)]},
        {"keys": [("module", 1), ("created_at", -1)]},
    ],
    "documents": [
        {"keys": [("clerk_user_id", 1), ("created_at", -1)]},
        {"keys": [("ocr_status", 1)]},
    ],
    "usage_metrics": [
        {"keys": [("clerk_user_id", 1), ("month", 1)], "unique": True},
    ],
}
