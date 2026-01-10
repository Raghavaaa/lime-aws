"""
Case Discussion Routes - V4.2 TCRE Implementation
Multi-turn legal consultation API with Kernel/Shell architecture
"""

from fastapi import APIRouter, HTTPException, Depends, Query
from typing import Optional, List
from datetime import datetime
from pathlib import Path
import logging
import time
import json

# Import case discussion module
from modules.case_discussion import (
    CaseDiscussionKernel,
    CaseDiscussionShell,
    CaseDiscussionLLM,
    Session,
    Turn,
    Mode,
    Action,
    StartSessionRequest,
    TurnRequest,
    TurnResponse,
    SessionStateResponse,
    SessionListItem,
    get_iteration_info,
    get_llm_service,
    build_turns_summary,
)

# Import authentication
try:
    from auth.clerk import verify_clerk_token
    AUTH_AVAILABLE = True
except ImportError:
    AUTH_AVAILABLE = False
    async def verify_clerk_token():
        return {"lawyer_id": "default_lawyer", "email": "default@test.com"}

# Import MongoDB
try:
    from db import get_database
    DB_AVAILABLE = True
except ImportError:
    DB_AVAILABLE = False
    get_database = None

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/case-discussion", tags=["Case Discussion V4.2"])

# Collection name
COLLECTION_NAME = "case_discussion_sessions"

# Data folder for storing responses
DATA_FOLDER = Path(__file__).parent.parent / "data" / "case_discussion"
DATA_FOLDER.mkdir(parents=True, exist_ok=True)

# =============================================================================
# IN-MEMORY SESSION STORAGE (fallback when MongoDB unavailable)
# =============================================================================
_session_cache: dict = {}  # session_id -> Session dict


def save_response_to_file(session_id: str, turn_number: int, data: dict):
    """Save each response to a timestamped file for debugging."""
    try:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{timestamp}_session_{session_id[:8]}_turn_{turn_number}.json"
        filepath = DATA_FOLDER / filename

        with open(filepath, "w") as f:
            json.dump(data, f, indent=2, default=str)

        logger.info(f"Saved response to: {filepath}")
    except Exception as e:
        logger.error(f"Failed to save response file: {e}")


# =============================================================================
# DATABASE HELPERS
# =============================================================================

def get_collection():
    """Get MongoDB collection for sessions."""
    if not DB_AVAILABLE or not get_database:
        return None
    try:
        db = get_database()
        return db[COLLECTION_NAME]
    except Exception as e:
        logger.error(f"Failed to get database: {e}")
        return None


def _session_to_dict(session: Session) -> dict:
    """Convert session to dict for storage."""
    session_dict = session.model_dump()
    # Convert datetime to string
    session_dict["created_at"] = session.created_at.isoformat()
    session_dict["updated_at"] = session.updated_at.isoformat()

    # Convert enum values
    if session_dict.get("side"):
        session_dict["side"] = session.side.value if session.side else None
    if session_dict.get("domain"):
        session_dict["domain"] = session.domain.value if session.domain else None
    if session_dict.get("posture"):
        session_dict["posture"] = session.posture.value if session.posture else None
    if session_dict.get("last_layer"):
        session_dict["last_layer"] = session.last_layer.value if session.last_layer else None

    # Convert signals.raw_extractions keys to strings (MongoDB requires string keys)
    if "signals" in session_dict and "raw_extractions" in session_dict["signals"]:
        raw_extractions = session_dict["signals"]["raw_extractions"]
        session_dict["signals"]["raw_extractions"] = {
            str(k): v for k, v in raw_extractions.items()
        }

    # Convert turns
    for turn in session_dict.get("turns", []):
        if turn.get("mode"):
            turn["mode"] = turn["mode"].value if hasattr(turn["mode"], "value") else turn["mode"]
        if turn.get("layer"):
            turn["layer"] = turn["layer"].value if hasattr(turn["layer"], "value") else turn["layer"]
        if turn.get("action"):
            turn["action"] = turn["action"].value if hasattr(turn["action"], "value") else turn["action"]
        if turn.get("created_at"):
            turn["created_at"] = turn["created_at"].isoformat() if hasattr(turn["created_at"], "isoformat") else turn["created_at"]

    return session_dict


async def save_session(session: Session):
    """Save session to MongoDB with in-memory fallback."""
    try:
        session_dict = _session_to_dict(session)
    except Exception as e:
        logger.error(f"Failed to convert session to dict: {e}", exc_info=True)
        return  # Don't raise, just return

    # Always save to in-memory cache
    cache_key = f"{session.lawyer_id}:{session.id}"
    _session_cache[cache_key] = session_dict

    # Save to MongoDB
    collection = get_collection()
    if collection is None:
        logger.warning("MongoDB collection unavailable, session saved to memory only")
        return

    try:
        result = await collection.update_one(
            {"id": session.id},
            {"$set": session_dict},
            upsert=True
        )
        logger.debug(f"Session {session.id} saved to MongoDB")
    except Exception as e:
        logger.error(f"Failed to save session to MongoDB: {e}", exc_info=True)
        # Don't raise - session is still in memory cache


def _dict_to_session(doc: dict) -> Session:
    """Convert dict back to Session object."""
    from modules.case_discussion.models import Side, Domain, Posture, Layer, Mode as ModeEnum, Action as ActionEnum

    if doc.get("side"):
        doc["side"] = Side(doc["side"]) if isinstance(doc["side"], str) else doc["side"]
    if doc.get("domain"):
        doc["domain"] = Domain(doc["domain"]) if isinstance(doc["domain"], str) else doc["domain"]
    if doc.get("posture"):
        doc["posture"] = Posture(doc["posture"]) if isinstance(doc["posture"], str) else doc["posture"]
    if doc.get("last_layer"):
        doc["last_layer"] = Layer(doc["last_layer"]) if isinstance(doc["last_layer"], str) else doc["last_layer"]

    # Convert turns
    for turn in doc.get("turns", []):
        if turn.get("mode"):
            turn["mode"] = ModeEnum(turn["mode"]) if isinstance(turn["mode"], str) else turn["mode"]
        if turn.get("layer"):
            turn["layer"] = Layer(turn["layer"]) if turn["layer"] and isinstance(turn["layer"], str) else turn.get("layer")
        if turn.get("action"):
            turn["action"] = ActionEnum(turn["action"]) if isinstance(turn["action"], str) else turn["action"]
        if turn.get("created_at") and isinstance(turn["created_at"], str):
            turn["created_at"] = datetime.fromisoformat(turn["created_at"])

    # Parse dates
    if doc.get("created_at") and isinstance(doc["created_at"], str):
        doc["created_at"] = datetime.fromisoformat(doc["created_at"])
    if doc.get("updated_at") and isinstance(doc["updated_at"], str):
        doc["updated_at"] = datetime.fromisoformat(doc["updated_at"])

    # Remove MongoDB _id if present
    doc.pop("_id", None)

    return Session(**doc)


async def load_session(session_id: str, lawyer_id: str) -> Optional[Session]:
    """Load session from memory cache or MongoDB."""
    # First check in-memory cache
    cache_key = f"{lawyer_id}:{session_id}"
    if cache_key in _session_cache:
        logger.info(f"Session {session_id} loaded from memory cache")
        doc = _session_cache[cache_key].copy()  # Make a copy to avoid mutation
        return _dict_to_session(doc)

    # Try MongoDB if available
    collection = get_collection()
    if collection is None:
        logger.warning(f"Session {session_id} not in cache and MongoDB unavailable")
        return None

    try:
        doc = await collection.find_one({"id": session_id, "lawyer_id": lawyer_id})
        if not doc:
            logger.warning(f"Session {session_id} not found in MongoDB")
            return None

        logger.info(f"Session {session_id} loaded from MongoDB")
        return _dict_to_session(doc)
    except Exception as e:
        logger.error(f"Failed to load session: {e}")
        return None


async def list_sessions(lawyer_id: str, limit: int = 20, offset: int = 0) -> List[SessionListItem]:
    """List sessions for a lawyer from memory cache and MongoDB."""
    sessions = []
    seen_ids = set()

    # First, get sessions from memory cache
    for cache_key, doc in _session_cache.items():
        if cache_key.startswith(f"{lawyer_id}:"):
            session_id = doc.get("id")
            if session_id and session_id not in seen_ids:
                seen_ids.add(session_id)
                sessions.append(SessionListItem(
                    id=session_id,
                    initial_query=doc.get("initial_query"),
                    iteration=doc.get("iteration", 0),
                    is_complete=doc.get("is_complete", False),
                    domain=doc.get("domain"),
                    side=doc.get("side"),
                    created_at=datetime.fromisoformat(doc["created_at"]) if isinstance(doc.get("created_at"), str) else doc.get("created_at", datetime.utcnow()),
                    updated_at=datetime.fromisoformat(doc["updated_at"]) if isinstance(doc.get("updated_at"), str) else doc.get("updated_at", datetime.utcnow()),
                ))

    # Then try MongoDB if available
    collection = get_collection()
    if collection is not None:
        try:
            cursor = collection.find(
                {"lawyer_id": lawyer_id},
                {"id": 1, "initial_query": 1, "iteration": 1, "is_complete": 1,
                 "domain": 1, "side": 1, "created_at": 1, "updated_at": 1}
            ).sort("updated_at", -1).limit(limit * 2)  # Get more to account for duplicates

            async for doc in cursor:
                session_id = doc.get("id")
                if session_id and session_id not in seen_ids:
                    seen_ids.add(session_id)
                    sessions.append(SessionListItem(
                        id=session_id,
                        initial_query=doc.get("initial_query"),
                        iteration=doc.get("iteration", 0),
                        is_complete=doc.get("is_complete", False),
                        domain=doc.get("domain"),
                        side=doc.get("side"),
                        created_at=datetime.fromisoformat(doc["created_at"]) if isinstance(doc.get("created_at"), str) else doc.get("created_at", datetime.utcnow()),
                        updated_at=datetime.fromisoformat(doc["updated_at"]) if isinstance(doc.get("updated_at"), str) else doc.get("updated_at", datetime.utcnow()),
                    ))
        except Exception as e:
            logger.error(f"Failed to list sessions from MongoDB: {e}")

    # Sort by updated_at descending and apply pagination
    sessions.sort(key=lambda s: s.updated_at, reverse=True)
    return sessions[offset:offset + limit]


# =============================================================================
# API ENDPOINTS
# =============================================================================

@router.post("/sessions", response_model=TurnResponse)
async def start_session(
    request: StartSessionRequest,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Start a new case discussion session.

    The V4.2 algorithm will:
    1. Extract signals from initial query
    2. Detect domain (trademark, property, etc.)
    3. Check G0 gate (side determination)
    4. Return first question or side clarification request
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    start_time = time.time()

    logger.info(f"Starting case discussion for lawyer {lawyer_id}")

    # Create session
    session = Session(
        lawyer_id=lawyer_id,
        initial_query=request.initial_query,
    )

    # Create kernel and shell
    kernel = CaseDiscussionKernel()
    shell = CaseDiscussionShell(kernel)

    # Process first turn
    shell_output = shell.process_turn(request.initial_query)
    logger.info(f"Shell output text: {shell_output.text[:100] if shell_output.text else 'EMPTY'}")
    logger.info(f"Shell output mode: {shell_output.mode}")

    # Get LLM service for response expansion
    llm = get_llm_service()

    # Expand response with LLM
    if shell_output.mode == Mode.SYNTHESIS:
        response_text = await llm.generate_synthesis(
            kernel.state,
            build_turns_summary(session.turns)
        )
    else:
        # Always use LLM to expand, including G0 questions
        response_text = await llm.expand_response(
            shell_output,
            kernel.state,
            request.initial_query
        )

    logger.info(f"Final response_text: {response_text[:200] if response_text else 'EMPTY'}")

    # Save response to file for debugging
    save_response_to_file(session.id, shell.iteration, {
        "timestamp": datetime.now().isoformat(),
        "session_id": session.id,
        "turn_number": shell.iteration,
        "user_input": request.initial_query,
        "shell_output_text": shell_output.text,
        "llm_response": response_text,
        "mode": shell_output.mode.value,
        "side_locked": kernel.state.side_locked,
        "side": kernel.state.side.value if kernel.state.side else None,
        "domain": kernel.state.domain.value if kernel.state.domain else None,
        "api_key_present": bool(llm.api_key),
        "api_key_preview": llm.api_key[:10] + "..." if llm.api_key else "NONE",
    })

    # Create turn record
    turn = Turn(
        turn_number=shell.iteration,
        user_input=request.initial_query,
        response_text=response_text,
        mode=shell_output.mode,
        layer=shell_output.kernel_output.layer if shell_output.kernel_output else None,
        action=shell_output.kernel_output.action if shell_output.kernel_output else Action.QUESTION,
        let_me_used=shell.let_me_count > 0,
        processing_time_ms=int((time.time() - start_time) * 1000),
    )

    # Update session
    shell.update_session(session)
    session.turns.append(turn)
    session.is_complete = shell_output.is_complete

    # Save to MongoDB
    await save_session(session)

    # Build response
    return TurnResponse(
        session_id=session.id,
        iteration=shell.iteration,
        mode=shell_output.mode.value,
        response_text=response_text,
        is_complete=shell_output.is_complete,
        state=SessionStateResponse(
            iteration=shell.iteration,
            mode=shell_output.mode.value,
            let_me_count=shell.let_me_count,
            side=kernel.state.side.value if kernel.state.side else None,
            side_locked=kernel.state.side_locked,
            domain=kernel.state.domain.value if kernel.state.domain else None,
            posture=kernel.state.posture.value if kernel.state.posture else None,
            is_complete=shell_output.is_complete,
        )
    )


@router.post("/sessions/{session_id}/turn", response_model=TurnResponse)
async def process_turn(
    session_id: str,
    request: TurnRequest,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Process a turn in the case discussion.

    The V4.2 algorithm will:
    1. Load session state
    2. Extract new signals
    3. Check gates (G0, synthesis readiness)
    4. Determine next question or synthesize
    5. Format response according to mode
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    start_time = time.time()

    logger.info(f"Processing turn for session {session_id}")

    # Load session
    session = await load_session(session_id, lawyer_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if session.is_complete:
        raise HTTPException(status_code=400, detail="Session is already complete")

    # Create shell from session
    shell = CaseDiscussionShell.from_session(session)

    # Process turn
    shell_output = shell.process_turn(request.response)

    # Get LLM service for response expansion
    llm = get_llm_service()

    # Expand response with LLM
    if shell_output.mode == Mode.SYNTHESIS:
        response_text = await llm.generate_synthesis(
            shell.kernel.state,
            build_turns_summary(session.turns)
        )
    else:
        # Always use LLM to expand, including G0 questions
        response_text = await llm.expand_response(
            shell_output,
            shell.kernel.state,
            request.response
        )

    # Save response to file for debugging
    save_response_to_file(session.id, shell.iteration, {
        "timestamp": datetime.now().isoformat(),
        "session_id": session.id,
        "turn_number": shell.iteration,
        "user_input": request.response,
        "shell_output_text": shell_output.text,
        "llm_response": response_text,
        "mode": shell_output.mode.value,
        "side_locked": shell.kernel.state.side_locked,
        "side": shell.kernel.state.side.value if shell.kernel.state.side else None,
        "domain": shell.kernel.state.domain.value if shell.kernel.state.domain else None,
        "posture": shell.kernel.state.posture.value if shell.kernel.state.posture else None,
        "api_key_present": bool(llm.api_key),
    })

    # Create turn record
    turn = Turn(
        turn_number=shell.iteration,
        user_input=request.response,
        response_text=response_text,
        mode=shell_output.mode,
        layer=shell_output.kernel_output.layer if shell_output.kernel_output else None,
        action=shell_output.kernel_output.action if shell_output.kernel_output else Action.QUESTION,
        let_me_used=shell.let_me_count > (len([t for t in session.turns if t.let_me_used])),
        processing_time_ms=int((time.time() - start_time) * 1000),
    )

    # Update session
    shell.update_session(session)
    session.turns.append(turn)
    session.is_complete = shell_output.is_complete

    # Save to MongoDB
    await save_session(session)

    # Build response
    return TurnResponse(
        session_id=session.id,
        iteration=shell.iteration,
        mode=shell_output.mode.value,
        response_text=response_text,
        is_complete=shell_output.is_complete,
        state=SessionStateResponse(
            iteration=shell.iteration,
            mode=shell_output.mode.value,
            let_me_count=shell.let_me_count,
            side=shell.kernel.state.side.value if shell.kernel.state.side else None,
            side_locked=shell.kernel.state.side_locked,
            domain=shell.kernel.state.domain.value if shell.kernel.state.domain else None,
            posture=shell.kernel.state.posture.value if shell.kernel.state.posture else None,
            is_complete=shell_output.is_complete,
        )
    )


@router.get("/sessions/{session_id}")
async def get_session(
    session_id: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """Get session details with all turns."""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    session = await load_session(session_id, lawyer_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    return {
        "success": True,
        "session": {
            "id": session.id,
            "iteration": session.iteration,
            "is_complete": session.is_complete,
            "side": session.side.value if session.side else None,
            "side_locked": session.side_locked,
            "domain": session.domain.value if session.domain else None,
            "posture": session.posture.value if session.posture else None,
            "let_me_count": session.let_me_count,
            "initial_query": session.initial_query,
            "turns": [
                {
                    "turn_number": t.turn_number,
                    "user_input": t.user_input,
                    "response_text": t.response_text,
                    "mode": t.mode.value,
                    "layer": t.layer.value if t.layer else None,
                    "created_at": t.created_at.isoformat(),
                }
                for t in session.turns
            ],
            "created_at": session.created_at.isoformat(),
            "updated_at": session.updated_at.isoformat(),
        }
    }


@router.get("/sessions")
async def list_user_sessions(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """List sessions for the current lawyer."""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    sessions = await list_sessions(lawyer_id, limit, offset)

    return {
        "success": True,
        "count": len(sessions),
        "sessions": [
            {
                "id": s.id,
                "initial_query": s.initial_query[:100] + "..." if s.initial_query and len(s.initial_query) > 100 else s.initial_query,
                "iteration": s.iteration,
                "is_complete": s.is_complete,
                "domain": s.domain,
                "side": s.side,
                "created_at": s.created_at.isoformat(),
                "updated_at": s.updated_at.isoformat(),
            }
            for s in sessions
        ]
    }


@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """Delete a session."""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    collection = get_collection()
    if collection is None:
        raise HTTPException(status_code=500, detail="Database not available")

    result = await collection.delete_one({"id": session_id, "lawyer_id": lawyer_id})

    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Session not found")

    return {"success": True, "message": "Session deleted"}


@router.get("/iteration-info/{iteration}")
async def get_iteration_details(iteration: int):
    """Get information about a specific iteration."""
    if iteration < 1 or iteration > 9:
        raise HTTPException(status_code=400, detail="Iteration must be between 1 and 9")

    info = get_iteration_info(iteration)
    return {"success": True, "iteration_info": info}


@router.get("/test-mongo")
async def test_mongo_save():
    """Test MongoDB save using save_session function."""
    collection = get_collection()

    if collection is None:
        return {"error": "Collection is None", "DB_AVAILABLE": DB_AVAILABLE}

    try:
        # Test with a real session object
        test_session = Session(
            lawyer_id="test_lawyer",
            initial_query="test query from test-mongo endpoint",
        )

        # Use save_session function (same as the actual endpoint)
        await save_session(test_session)

        # Verify in memory cache
        cache_key = f"{test_session.lawyer_id}:{test_session.id}"
        in_cache = cache_key in _session_cache

        # Verify in MongoDB
        doc = await collection.find_one({"id": test_session.id})

        # Count total
        total = await collection.count_documents({})

        # Clean up MongoDB (but leave in cache for comparison)
        if doc:
            await collection.delete_one({"id": test_session.id})

        return {
            "success": True,
            "session_id": test_session.id,
            "in_memory_cache": in_cache,
            "in_mongodb": doc is not None,
            "total_in_mongodb": total,
            "collection_name": collection.name,
        }
    except Exception as e:
        import traceback
        return {"error": str(e), "type": type(e).__name__, "traceback": traceback.format_exc()}


@router.get("/health")
async def health_check():
    """Health check endpoint."""
    import os

    collection = get_collection()
    api_key = os.getenv("DEEPSEEK_API_KEY", "")

    return {
        "status": "healthy",
        "service": "case-discussion-v42",
        "version": "4.2.1",
        "architecture": "kernel-shell",
        "deepseek_configured": bool(api_key),
        "deepseek_key_preview": f"{api_key[:10]}..." if api_key else "NOT SET",
        "mongodb_available": collection is not None,
        "memory_cache_sessions": len(_session_cache),
        "max_iterations": 9,
        "modes": ["first_response", "question_only", "hinge", "synthesis"],
        "features": {
            "g0_hard_gate": True,
            "domain_detection": True,
            "posture_classification": True,
            "layer_rotation": True,
            "let_me_quota": True,
            "drift_blocklist": True,
            "synthesis_ceiling": True,
            "memory_cache_fallback": True,
        }
    }
