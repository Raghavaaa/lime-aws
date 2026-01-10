"""
Factual Legal Research V3 - Models
Pydantic models for the 9-algorithm system.
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from enum import Enum
from datetime import datetime


class QueryType(str, Enum):
    """Query intent types (Algorithm 1)."""
    BINARY = "BINARY"
    FACTUAL = "FACTUAL"
    PROCESS = "PROCESS"
    TEMPORAL = "TEMPORAL"
    IMPLICIT_BINARY = "IMPLICIT_BINARY"


class LegalDomain(str, Enum):
    """Legal domains (Algorithm 6)."""
    GENERAL = "GENERAL"
    IBC = "IBC"
    TRADEMARK = "TRADEMARK"
    CRIMINAL = "CRIMINAL"
    FAMILY = "FAMILY"
    CIVIL = "CIVIL"
    CONSTITUTIONAL = "CONSTITUTIONAL"
    PROPERTY = "PROPERTY"
    CORPORATE = "CORPORATE"
    LABOUR = "LABOUR"
    TAXATION = "TAXATION"


class StageType(str, Enum):
    """Procedural stage types (Algorithm 8)."""
    NONE = "none"
    FILED = "filed"
    PENDING = "pending"
    GRANTED = "granted"
    REJECTED = "rejected"
    HC_LEVEL = "HC_level"
    HC_REJECTED = "HC_rejected"
    SC_LEVEL = "SC_level"
    SLP_FILED = "SLP_filed"
    APPEAL_PENDING = "appeal_pending"


class FollowUpType(str, Enum):
    """Follow-up question types (Algorithm 9)."""
    EXTENDED = "EXTENDED"
    ADJACENT = "ADJACENT"
    SOLUTION = "SOLUTION"


class ConversationAnchor(BaseModel):
    """
    Conversation context anchor (Algorithm 8 - 30 point logic).
    Tracks topic, stage, facts across queries.
    """
    topic: str = ""
    stage: Optional[str] = None
    key_facts: List[str] = Field(default_factory=list)
    absent: List[str] = Field(default_factory=list)
    query_count: int = 0

    class Config:
        use_enum_values = True


class Citation(BaseModel):
    """Judgment citation (Algorithm 3)."""
    case_name: str
    court: str
    year: int
    ratio: str
    citation_string: Optional[str] = None
    para_number: Optional[int] = None


class FollowUp(BaseModel):
    """Follow-up question (Algorithm 9)."""
    type: FollowUpType
    question: str

    class Config:
        use_enum_values = True


class FactualResearchRequest(BaseModel):
    """Request model for factual research endpoint."""
    query: str
    resolved_query: Optional[str] = None
    client_id: Optional[str] = None
    thread_id: Optional[str] = None
    anchor: Optional[ConversationAnchor] = None
    query_type: Optional[str] = None
    domain: Optional[str] = None
    citation_required: Optional[bool] = None


class FactualResearchResponse(BaseModel):
    """Response model for factual research endpoint."""
    id: str
    query: str
    resolved_query: str
    answer: str
    result: str
    query_type: str
    domain: str
    citation_required: bool
    citations: List[Citation] = Field(default_factory=list)
    followups: List[FollowUp] = Field(default_factory=list)
    followup_questions: List[str] = Field(default_factory=list)
    anchor: ConversationAnchor
    is_continuation: bool
    model: str
    latency_ms: int
    timestamp: str
    status: str
    algorithm_version: str = "V3"


class ResearchSession(BaseModel):
    """Research session for tracking multi-query conversations."""
    id: str
    lawyer_id: str
    anchor: ConversationAnchor
    messages: List[Dict[str, Any]] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    is_active: bool = True


class ValidationResult(BaseModel):
    """Result of response validation (Algorithm 2)."""
    is_valid: bool
    issues: List[str] = Field(default_factory=list)
    cleaned_content: str = ""
