"""
Consultation V3 - 8-Stage Legal Consultation API
Structured consultation with InLegalBERT enhancement at each stage
"""

from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel
from typing import Optional, List
import logging

# Import output cleaner to strip problematic template format
try:
    from services.output_cleaner import strip_template_format
except ImportError:
    def strip_template_format(content: str) -> str:
        return content  # Fallback: no-op

logger = logging.getLogger(__name__)

# Judgment service placeholder (to be reimplemented)
JUDGMENT_SERVICE_AVAILABLE = False
DYNAMIC_JUDGMENT_AVAILABLE = False

router = APIRouter(prefix="/v3/consultation", tags=["Consultation V3 - 8 Stage"])

# Import authentication
try:
    from auth.clerk import verify_clerk_token
    AUTH_AVAILABLE = True
except ImportError:
    AUTH_AVAILABLE = False
    async def verify_clerk_token():
        return {"lawyer_id": "default_lawyer", "email": "default@test.com"}

# Import consultation controller
from modules.consultation_engine import ConsultationController

# Initialize controller
controller = ConsultationController()


# ============================================================================
# Request/Response Models
# ============================================================================

class StartConsultationRequest(BaseModel):
    initial_query: str
    client_id: Optional[str] = None
    case_id: Optional[str] = None


class RespondRequest(BaseModel):
    response: str


class StartConsultationResponse(BaseModel):
    session_id: str
    status: str
    initial_analysis: Optional[str] = None
    enhanced_query: Optional[str] = None
    matter_type: Optional[str] = None
    current_stage: int
    current_part: int
    stage_name: Optional[str] = None
    part_name: Optional[str] = None
    question: Optional[str] = None
    hint: Optional[str] = None
    progress: dict
    tokens_used: int
    latency_ms: int


class StageResponseModel(BaseModel):
    session_id: str
    status: str
    stage_number: int
    part_number: int
    stage_name: Optional[str] = None
    part_name: Optional[str] = None
    ai_analysis: str
    citations: List[dict] = []
    extracted_facts: List[str] = []
    accumulated_context_summary: Optional[str] = None
    # Judgment retrieval (after Q5 and Q7)
    offer_judgments: bool = False
    judgments: Optional[List[dict]] = None
    judgment_message: Optional[str] = None
    # Dynamic judgment questions (after Q5)
    offer_judgment_questions: bool = False
    judgment_questions: Optional[List[dict]] = None
    # Next stage info
    next_stage: Optional[int] = None
    next_part: Optional[int] = None
    next_question: Optional[str] = None
    next_hint: Optional[str] = None
    final_summary: Optional[str] = None
    recommendations: List[str] = []
    is_complete: bool
    progress: dict
    tokens_used: int
    latency_ms: int




# ============================================================================
# API Endpoints
# ============================================================================

@router.post("/", response_model=StartConsultationResponse)
async def start_consultation(
    request: StartConsultationRequest,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Start a new 8-stage legal consultation.

    Returns initial analysis and the first question (Q1: Chronology).

    The consultation will progress through 8 stages:
    - Part 1 (Q1-Q3): Understanding Facts
    - Part 2 (Q4-Q5): Finding Priorities
    - Part 3 (Q6): Key Legal Points
    - Part 4 (Q7-Q8): Strategy Options
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    logger.info(f"Starting consultation for lawyer {lawyer_id}: {request.initial_query[:100]}")

    result = await controller.start_consultation(
        lawyer_id=lawyer_id,
        initial_query=request.initial_query,
        client_id=request.client_id,
        case_id=request.case_id
    )

    if result.get("status") == "error":
        raise HTTPException(status_code=500, detail=result.get("error", "Unknown error"))

    # Strip problematic template format from initial analysis
    if result.get("initial_analysis"):
        result["initial_analysis"] = strip_template_format(result["initial_analysis"])

    return result


@router.post("/{session_id}/respond", response_model=StageResponseModel)
async def respond_to_stage(
    session_id: str,
    request: RespondRequest,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Submit response to current consultation stage and receive next question.

    Each response goes through:
    1. InLegalBERT enhancement for Indian legal context
    2. Context accumulation with prior stages
    3. DeepSeek analysis (~250 words)
    4. Fact extraction and storage

    After Q5 and Q7, judgment retrieval will be available (coming soon).
    After Q8, returns final summary and recommendations.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    logger.info(f"Processing stage response for session {session_id}")

    result = await controller.process_stage_response(
        session_id=session_id,
        lawyer_id=lawyer_id,
        user_response=request.response
    )

    if result.get("status") == "error":
        raise HTTPException(status_code=400, detail=result.get("error", "Unknown error"))

    # Strip problematic template format from AI analysis
    if result.get("ai_analysis"):
        result["ai_analysis"] = strip_template_format(result["ai_analysis"])

    # Judgment retrieval placeholder (to be reimplemented)
    if result.get("offer_judgments"):
        result["judgments"] = []
        result["judgment_message"] = "Judgment retrieval coming soon."

    return result


@router.get("/{session_id}/context")
async def get_consultation_context(
    session_id: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Get accumulated context for a consultation session.

    Returns all extracted facts organized by stage:
    - Chronology (events, court/forum, status)
    - Prerequisites (statutory requirements, notices)
    - Procedural path (next steps, decision points)
    - Priorities (ranking, timeframe)
    - Hinge issues
    - Determinative issues
    - Strategies
    - Execution requirements
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    result = await controller.get_session_context(
        session_id=session_id,
        lawyer_id=lawyer_id
    )

    if result.get("status") == "error":
        raise HTTPException(status_code=404, detail=result.get("error", "Not found"))

    return result


@router.get("/{session_id}/summary")
async def get_consultation_summary(
    session_id: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Get summary of all stages for a consultation.

    Returns preview of each stage's user response and AI analysis,
    plus final summary and recommendations if complete.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    result = await controller.get_session_summary(
        session_id=session_id,
        lawyer_id=lawyer_id
    )

    if result.get("status") == "error":
        raise HTTPException(status_code=404, detail=result.get("error", "Not found"))

    return result


@router.get("/{session_id}/resume")
async def resume_consultation(
    session_id: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Resume an existing consultation session.

    Returns current stage info, accumulated context, and previous stages.
    Allows continuing from where the consultation left off.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    result = await controller.resume_consultation(
        session_id=session_id,
        lawyer_id=lawyer_id
    )

    if result.get("status") == "error":
        raise HTTPException(status_code=404, detail=result.get("error", "Not found"))

    return result


@router.get("/history")
async def get_consultation_history(
    status: Optional[str] = Query(None, description="Filter by status: active, completed, abandoned"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Get consultation history for the current lawyer.

    Returns list of consultations with preview info.
    Supports filtering by status and pagination.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    result = await controller.get_consultation_history(
        lawyer_id=lawyer_id,
        status=status,
        limit=limit,
        offset=offset
    )

    return result


@router.post("/{session_id}/bookmark")
async def toggle_bookmark(
    session_id: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """Toggle bookmark status for a consultation."""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    success = await controller.session_manager.toggle_bookmark(session_id, lawyer_id)

    if not success:
        raise HTTPException(status_code=404, detail="Session not found")

    return {"success": True, "message": "Bookmark toggled"}


@router.put("/{session_id}/notes")
async def update_notes(
    session_id: str,
    notes: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """Update notes for a consultation."""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    success = await controller.session_manager.update_notes(session_id, lawyer_id, notes)

    if not success:
        raise HTTPException(status_code=404, detail="Session not found")

    return {"success": True, "message": "Notes updated"}


@router.delete("/{session_id}")
async def delete_consultation(
    session_id: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """Delete (soft-delete) a consultation."""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    success = await controller.session_manager.delete_session(session_id, lawyer_id)

    if not success:
        raise HTTPException(status_code=404, detail="Session not found")

    return {"success": True, "message": "Consultation deleted"}


@router.get("/{session_id}/judgments")
async def get_session_judgments(
    session_id: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Get all retrieved judgments for a consultation session.

    Returns judgments retrieved after Q5 and Q7, including:
    - Title, court, date, citation
    - Full text of the judgment
    - Relevance score
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    judgments = await controller.session_manager.get_judgments(session_id, lawyer_id)

    if not judgments:
        return {"session_id": session_id, "judgments": [], "message": "No judgments retrieved yet"}

    return {
        "session_id": session_id,
        "judgments": judgments,
        "total_count": sum(len(j.get("judgments", [])) for j in judgments)
    }


@router.get("/health")
async def health_check():
    """Health check endpoint."""
    import os

    return {
        "status": "healthy",
        "service": "consultation-v3",
        "deepseek_configured": bool(os.getenv("DEEPSEEK_API_KEY")),
        "mongodb_url": bool(os.getenv("MONGODB_URL") or os.getenv("MONGO_URL")),
        "stages": 8,
        "parts": 4
    }
