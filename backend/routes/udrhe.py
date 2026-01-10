"""
UDRHE Routes - Case Research 2 API

Strategic legal consultation using UDRHE algorithm.
Senior-to-senior tone (Nariman-Salve style).
"""

from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import logging

from services.udrhe import get_udrhe_controller

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/udrhe", tags=["UDRHE - Case Research 2"])

# Import authentication
try:
    from auth.clerk import verify_clerk_token
    AUTH_AVAILABLE = True
except ImportError:
    AUTH_AVAILABLE = False
    async def verify_clerk_token():
        return {"lawyer_id": "default_lawyer", "email": "default@test.com"}


# =============================================================================
# Request/Response Models
# =============================================================================

class StartConsultationRequest(BaseModel):
    initial_query: str = Field(..., min_length=10, description="Initial matter description")
    client_id: Optional[str] = None


class StartConsultationResponse(BaseModel):
    session_id: str
    status: str
    stage: str
    stage_number: int
    stage_name: str
    initial_analysis: str
    greeting: str
    hint: str
    consideration: Optional[str]
    min_words: int
    is_critical: bool


class RespondRequest(BaseModel):
    response: str = Field(..., min_length=1, description="Response to current stage")


class RespondResponse(BaseModel):
    session_id: str
    status: str
    stage: str
    stage_number: int
    stage_name: str
    ai_analysis: str
    extracted_facts: Dict[str, Any] = {}
    decision_dimensions: Dict[str, Any] = {}
    decision_voids: List[Dict] = []
    hinges: List[Dict] = []
    strategies: List[Dict] = []
    hint: Optional[str] = None
    consideration: Optional[str] = None
    min_words: Optional[int] = None
    is_critical: bool = False
    friction_prompt: Optional[str] = None
    is_complete: bool = False
    memory_summary: Optional[Dict] = None


class SelectStrategyRequest(BaseModel):
    strategy_name: str


class WordCountErrorResponse(BaseModel):
    session_id: str
    status: str = "word_count_insufficient"
    stage: str
    stage_number: int
    rejection_prompt: str
    word_count: int
    min_words: int


# =============================================================================
# API Endpoints
# =============================================================================

@router.post("/", response_model=StartConsultationResponse)
async def start_consultation(
    request: StartConsultationRequest,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Start a new UDRHE consultation (Case Research 2).

    This initiates a strategic legal consultation using the UDRHE algorithm:
    - 8-stage progressive disclosure
    - Minimum word enforcement
    - Decision tracking across 9 dimensions
    - Hinge detection and strategy generation

    Tone: Senior counsel discussion (Nariman-Salve style)
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    controller = get_udrhe_controller()

    try:
        result = await controller.initialize_session(
            lawyer_id=lawyer_id,
            initial_query=request.initial_query,
            client_id=request.client_id
        )
        return result
    except Exception as e:
        logger.error(f"Failed to start UDRHE consultation: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{session_id}/respond")
async def submit_response(
    session_id: str,
    request: RespondRequest,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Submit response to current stage.

    The system will:
    1. Enforce minimum word count (10 regular, 40 critical)
    2. Extract factual layer
    3. Detect behavioral signals
    4. Update decision dimensions
    5. Generate AI analysis (Nariman-Salve tone)
    6. Advance to appropriate next stage

    Returns rejection prompt if word count insufficient.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    controller = get_udrhe_controller()

    try:
        result = await controller.process_stage_response(
            session_id=session_id,
            lawyer_id=lawyer_id,
            user_response=request.response
        )

        # Return appropriate model based on status
        if result.get("status") == "word_count_insufficient":
            return WordCountErrorResponse(**result)

        return result

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to process UDRHE response: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{session_id}/context")
async def get_context(
    session_id: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Get full session context including:
    - Factual layer
    - Decision dimensions
    - Decision voids
    - Detected hinges
    - Risk profile
    - Generated strategies
    - Q&A history
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    controller = get_udrhe_controller()

    try:
        return await controller.get_session_context(session_id, lawyer_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to get UDRHE context: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{session_id}/strategies")
async def get_strategies(
    session_id: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Get generated strategy envelope.

    Returns 2-3 philosophically opposite strategies with:
    - Description and assumptions
    - Timeline and cost estimates
    - Success probability
    - Failure consequences
    - Switching costs between strategies
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    controller = get_udrhe_controller()

    try:
        context = await controller.get_session_context(session_id, lawyer_id)
        return {
            "session_id": session_id,
            "strategies": context.get("strategies", []),
            "strategy_selected": context.get("strategy_selected"),
            "hinges": context.get("hinges", [])
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to get UDRHE strategies: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{session_id}/select-strategy")
async def select_strategy(
    session_id: str,
    request: SelectStrategyRequest,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Select a strategy and proceed to execution planning.

    Once selected, the system moves to execution planning stage
    where concrete action steps are developed.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    controller = get_udrhe_controller()

    try:
        return await controller.select_strategy(
            session_id=session_id,
            lawyer_id=lawyer_id,
            strategy_name=request.strategy_name
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to select strategy: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/history")
async def get_history(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Get lawyer's UDRHE consultation history.

    Returns sessions with:
    - Initial query preview
    - Current stage
    - Status
    - Matter type (from compressed memory)
    - Timestamps
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    controller = get_udrhe_controller()

    try:
        return await controller.get_history(
            lawyer_id=lawyer_id,
            limit=limit,
            offset=offset
        )
    except Exception as e:
        logger.error(f"Failed to get UDRHE history: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/health")
async def health_check():
    """Health check for UDRHE service."""
    return {
        "service": "UDRHE - Case Research 2",
        "status": "healthy",
        "features": {
            "stages": 8,
            "decision_dimensions": 9,
            "min_words_regular": 10,
            "min_words_critical": 40,
            "tone": "Nariman-Salve (senior counsel)",
            "memory_compression": "50:1"
        }
    }
