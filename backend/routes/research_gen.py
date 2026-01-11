"""
Research Gen API - Universal System Decomposition Engine

Exposes the 7 meta-algorithms for system decomposition via REST API.
"""

# Load environment variables
try:
    from dotenv import load_dotenv
    from pathlib import Path
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path)
except ImportError:
    pass

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, Dict, Any, List
import logging
from datetime import datetime
import uuid
import os
import httpx

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/research-gen", tags=["Research Gen - System Decomposition"])

# Simple auth fallback
async def get_lawyer():
    return {"lawyer_id": "default_lawyer"}

# ============================================================================
# ENGINE IMPORT
# ============================================================================

try:
    from modules.research_gen import UniversalDecompositionEngine
    ENGINE_AVAILABLE = True
    logger.info("Research Gen engine loaded successfully")
except ImportError as e:
    logger.warning(f"Research Gen module not available: {e}")
    ENGINE_AVAILABLE = False

# ============================================================================
# SESSION MANAGEMENT
# ============================================================================

class ResearchGenSessionWrapper:
    """Session wrapper for decomposition engine"""
    def __init__(self, session_id: str, lawyer_id: str, domain: str = "general"):
        self.session_id = session_id
        self.lawyer_id = lawyer_id
        self.created = datetime.utcnow()
        self.engine = UniversalDecompositionEngine(domain=domain) if ENGINE_AVAILABLE else None
        self.conversation_history: List[Dict[str, str]] = []

# In-memory session storage
sessions: Dict[str, ResearchGenSessionWrapper] = {}

def get_or_create_session(session_id: str, lawyer_id: str, domain: str = "general") -> ResearchGenSessionWrapper:
    """Get existing session or create new one"""
    if session_id not in sessions:
        sessions[session_id] = ResearchGenSessionWrapper(session_id, lawyer_id, domain)
        if sessions[session_id].engine:
            sessions[session_id].engine.initialize_session(lawyer_id)
    return sessions[session_id]

# ============================================================================
# LLM INTEGRATION (DeepSeek)
# ============================================================================

DEEPSEEK_BASE_URL = "https://api.deepseek.com/v1"

def get_deepseek_key():
    """Get API key at runtime to ensure env is loaded"""
    return os.getenv("DEEPSEEK_API_KEY", "")

SYSTEM_PROMPT = """You are an expert legal research assistant for Indian law.
You help lawyers and legal professionals with:
- Legal research and case analysis
- Understanding statutes, sections, and legal provisions
- Bail applications and criminal procedure
- Property disputes and civil matters
- Contract law and commercial disputes
- Family law and matrimonial matters

When a user asks a legal question:
1. Identify the area of law and relevant provisions
2. Explain the applicable legal framework
3. Provide practical guidance and next steps
4. Cite relevant sections, acts, and case law where applicable

Write in clear, structured prose. Use markdown for formatting.
Focus on actionable legal advice and practical recommendations.
Always mention relevant Indian laws, sections, and procedures."""

async def call_llm(context: str, user_input: str, max_tokens: int = 800) -> Dict[str, Any]:
    """Call DeepSeek API for enhanced analysis"""
    api_key = get_deepseek_key()
    logger.info(f"DeepSeek API key present: {bool(api_key)}, length: {len(api_key) if api_key else 0}")

    if not api_key:
        logger.warning("No DeepSeek API key found, returning raw context")
        return {
            "answer": context,  # Return raw analysis without LLM enhancement
            "tokens_used": 0,
            "model": "none"
        }

    try:
        logger.info(f"Calling DeepSeek API for query: {user_input[:50]}...")
        async with httpx.AsyncClient(timeout=120.0) as client:  # Increased timeout
            response = await client.post(
                f"{DEEPSEEK_BASE_URL}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "deepseek-chat",
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": f"Legal Query: {user_input}\n\nProvide comprehensive legal research and analysis. Include relevant Indian laws, sections, procedures, and practical recommendations."}
                    ],
                    "temperature": 0.7,
                    "max_tokens": max_tokens,
                },
            )

            if response.status_code == 200:
                data = response.json()
                choices = data.get("choices", [])
                if not choices or not isinstance(choices, list):
                    logger.warning("DeepSeek returned empty or invalid choices array")
                    return {
                        "answer": context,
                        "tokens_used": data.get("usage", {}).get("total_tokens", 0),
                        "model": "deepseek-chat",
                        "error_detail": "Empty choices in API response"
                    }
                message = choices[0].get("message", {})
                content = message.get("content", "")
                if not content:
                    logger.warning("DeepSeek returned empty content in message")
                    return {
                        "answer": context,
                        "tokens_used": data.get("usage", {}).get("total_tokens", 0),
                        "model": "deepseek-chat",
                        "error_detail": "Empty content in API response"
                    }
                return {
                    "answer": content,
                    "tokens_used": data.get("usage", {}).get("total_tokens", 0),
                    "model": "deepseek-chat"
                }
            else:
                error_text = response.text[:500]
                logger.error(f"DeepSeek error: {response.status_code} - {error_text}")
                return {
                    "answer": f"{context}\n\n[API Error: {response.status_code}]",
                    "tokens_used": 0,
                    "model": "error"
                }

    except Exception as e:
        import traceback
        logger.error(f"DeepSeek error: {e}")
        logger.error(f"Traceback: {traceback.format_exc()}")
        return {
            "answer": context,
            "tokens_used": 0,
            "model": "error",
            "error_detail": str(e)
        }

# ============================================================================
# DATA MODELS
# ============================================================================

class ResearchGenRequest(BaseModel):
    query: str
    client_id: Optional[str] = None
    session_id: Optional[str] = None
    domain: Optional[str] = "general"

class ResearchGenInitRequest(BaseModel):
    client_id: Optional[str] = None
    domain: Optional[str] = "general"

# ============================================================================
# API ENDPOINTS
# ============================================================================

@router.post("/")
async def research_gen_analyze(
    request: ResearchGenRequest,
    current_lawyer: dict = Depends(get_lawyer)
):
    """
    Main research gen endpoint - POST /api/research-gen/

    Processes system description through Universal Decomposition Engine.
    """
    import time
    start = time.time()

    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    try:
        if not ENGINE_AVAILABLE:
            raise HTTPException(
                status_code=503,
                detail="Research Gen module not available."
            )

        # Get or create session
        session_id = request.session_id or str(uuid.uuid4())
        session = get_or_create_session(session_id, lawyer_id, request.domain or "general")

        # Process through decomposition engine
        engine_response = session.engine.process_input(request.query)

        # Store in conversation history
        session.conversation_history.append({
            "role": "user",
            "content": request.query
        })

        # Always enhance with LLM for better legal analysis
        enhanced_analysis = engine_response.analysis
        llm_result = {"tokens_used": 0, "model": "none"}

        # Call LLM at every stage for enhanced analysis
        max_tokens = 800  # Balanced for speed and quality
        llm_result = await call_llm(
            f"Stage: {engine_response.stage}\n\nEngine Analysis:\n{engine_response.analysis}\n\nUser Query: {request.query}",
            request.query,
            max_tokens=max_tokens
        )
        if llm_result["model"] != "none":
            enhanced_analysis = llm_result["answer"]

        # For legal queries, don't append decomposition engine's follow-up
        answer = enhanced_analysis

        # Add legal-appropriate follow-up if not complete
        if not engine_response.is_complete:
            answer = f"{answer}\n\n---\n\n**Do you have any follow-up questions or need clarification on any aspect of this legal analysis?**"

        # Store AI response
        session.conversation_history.append({
            "role": "assistant",
            "content": answer
        })

        # Build response
        response = {
            "id": session_id,
            "query": request.query,
            "answer": answer,
            "result": answer,
            "model_used": llm_result.get("model", "decomposition-engine"),

            # Research Gen specific fields
            "mode": "research_gen",
            "stage": engine_response.stage,
            "next_stage": engine_response.next_stage,
            "progress_percent": engine_response.progress_percent,
            "is_complete": engine_response.is_complete,

            # Decomposition data
            "decomposition": engine_response.decomposition.to_dict() if engine_response.decomposition else None,

            # Session info
            "session_id": session_id,
            "active": not engine_response.is_complete,

            # Metadata
            "tokens_used": llm_result.get("tokens_used", 0),
            "latency_ms": int((time.time() - start) * 1000),
            "timestamp": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        }

        return response

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Research Gen error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/init")
async def init_research_gen_session(
    request: ResearchGenInitRequest,
    current_lawyer: dict = Depends(get_lawyer)
):
    """Initialize a new research gen session."""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    try:
        if not ENGINE_AVAILABLE:
            raise HTTPException(status_code=503, detail="Research Gen module not available")

        session_id = str(uuid.uuid4())
        session = get_or_create_session(session_id, lawyer_id, request.domain or "general")

        # Get initial message
        initial_message = session.engine._get_initial_message()

        return {
            "session_id": session_id,
            "initial_message": initial_message,
            "stages": [
                "initial", "dimensions", "partitions", "flow",
                "routing", "lifecycle", "evolution", "visibility", "complete"
            ],
            "domain": request.domain or "general",
            "algorithms": [
                "Recursive Dimensional Extraction",
                "Coupling-Based Partitioning",
                "Information Flow Optimization",
                "Multi-Dimensional Routing",
                "Context Lifecycle Management",
                "Exponential Pattern Evolution",
                "Context Visibility & Logical Adoption"
            ],
            "created": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Research Gen init error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/session/{session_id}")
async def get_session_status(
    session_id: str,
    current_lawyer: dict = Depends(get_lawyer)
):
    """Get research gen session status"""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = sessions[session_id]

    if session.engine:
        info = session.engine.get_session_info()
        return {
            "session_id": session_id,
            "lawyer_id": session.lawyer_id,
            "created": session.created.isoformat(),
            **info,
            "conversation_count": len(session.conversation_history)
        }

    return {
        "session_id": session_id,
        "lawyer_id": session.lawyer_id,
        "created": session.created.isoformat(),
        "status": "initialized"
    }


@router.delete("/session/{session_id}")
async def end_session(
    session_id: str,
    current_lawyer: dict = Depends(get_lawyer)
):
    """End a research gen session"""
    if session_id in sessions:
        del sessions[session_id]
        return {"message": "Session ended", "session_id": session_id}
    raise HTTPException(status_code=404, detail="Session not found")


@router.get("/health")
async def health():
    """Health check"""
    return {
        "status": "healthy",
        "engine_available": ENGINE_AVAILABLE,
        "llm_configured": bool(get_deepseek_key()),
        "active_sessions": len(sessions),
        "version": "1.0.0",
        "algorithms": 7,
        "name": "Universal System Decomposition Engine"
    }


@router.get("/algorithms")
async def get_algorithms():
    """Get information about the 7 meta-algorithms"""
    return {
        "algorithms": [
            {
                "number": 1,
                "name": "Recursive Dimensional Extraction",
                "purpose": "Extract ALL variation points (explicit and hidden) from system description",
                "output": "Set of dimensions with domains"
            },
            {
                "number": 2,
                "name": "Coupling-Based Partitioning",
                "purpose": "Partition operations into optimal components with maximum cohesion, minimum coupling",
                "output": "Component partitions with quality score"
            },
            {
                "number": 3,
                "name": "Information Flow Optimization",
                "purpose": "Design optimal data transformation pipeline minimizing unnecessary operations",
                "output": "Flow graph with optimal paths"
            },
            {
                "number": 4,
                "name": "Multi-Dimensional Routing Matrix",
                "purpose": "Generate intelligent routing logic for all dimension combinations",
                "output": "Routing matrix or decision tree"
            },
            {
                "number": 5,
                "name": "Context Lifecycle State Machine",
                "purpose": "Design deterministic state machine for context management",
                "output": "State machine with validation"
            },
            {
                "number": 6,
                "name": "Exponential Pattern Evolution",
                "purpose": "Evolve simple pattern into exponentially complex system",
                "output": "Evolution steps with complexity estimates"
            },
            {
                "number": 7,
                "name": "Context Visibility & Logical Adoption",
                "purpose": "Make internal quality externally visible for logical adoption",
                "output": "Visibility mechanisms with comprehension paths"
            }
        ],
        "properties": [
            "Technology-agnostic",
            "Domain-independent",
            "Scale-invariant",
            "Mathematically optimal"
        ]
    }
