"""
Factual Legal Research V3 - API Routes
Routes for the 9-algorithm factual legal research system.
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import Dict, Any
import logging

# Import from module
from modules.factual_research import (
    FactualResearchRequest,
    FactualResearchResponse,
    get_factual_research_service,
    ConversationAnchor,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/factual-research", tags=["Factual Legal Research V3"])

# ============================================================================
# AUTHENTICATION
# ============================================================================

try:
    from auth.clerk import verify_clerk_token
    AUTH_AVAILABLE = True
except ImportError:
    AUTH_AVAILABLE = False
    async def verify_clerk_token():
        return {"lawyer_id": "default_lawyer", "email": "default@test.com"}


async def get_lawyer(current_lawyer: dict = Depends(verify_clerk_token) if AUTH_AVAILABLE else {"lawyer_id": "default_lawyer"}):
    return current_lawyer


# ============================================================================
# ENDPOINTS
# ============================================================================

@router.post("/", response_model=FactualResearchResponse)
async def factual_research_endpoint(
    request: FactualResearchRequest,
    current_lawyer: dict = Depends(get_lawyer)
):
    """
    Main Factual Legal Research V3 endpoint.

    Implements 9 algorithms:
    1. Query Intent Classification
    2. Answer Frame Lock
    3. Source Verification (citation on odd queries)
    4. Length Governor
    5. Abstention Logic
    6. Domain Router
    7. Scope Boundary
    8. Conversation Carryover (30-point logic)
    9. Three Follow-Up Generator

    Request Body:
    - query: The legal research question
    - resolved_query: (optional) Pre-resolved query with context
    - client_id: (optional) Client ID for scoping
    - thread_id: (optional) Thread ID for conversation continuity
    - anchor: (optional) Conversation anchor with topic/stage/facts
    - query_type: (optional) Pre-classified query type
    - domain: (optional) Pre-detected legal domain
    - citation_required: (optional) Override citation requirement

    Returns:
    - Full research response with answer, citations, and follow-ups
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    try:
        logger.info(f"[Factual Research V3] Query from {lawyer_id}: {request.query[:100]}")

        service = get_factual_research_service()
        response = await service.process_query(request, lawyer_id)

        logger.info(
            f"[Factual Research V3] Completed in {response.latency_ms}ms, "
            f"type={response.query_type}, domain={response.domain}"
        )

        return response

    except Exception as e:
        logger.error(f"[Factual Research V3] Error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/health")
async def factual_research_health():
    """Health check for Factual Legal Research V3."""
    service = get_factual_research_service()
    return service.get_health()


@router.get("/algorithms")
async def list_algorithms():
    """List all 9 algorithms with descriptions."""
    return {
        "version": "V3",
        "algorithms": [
            {
                "id": 1,
                "name": "Query Intent Classification",
                "description": "Detects BINARY, FACTUAL, PROCESS, TEMPORAL, IMPLICIT_BINARY from vocabulary patterns",
                "markers": ["does/can/is (binary)", "what/which/who (factual)", "how/steps (process)", "when/deadline (temporal)"]
            },
            {
                "id": 2,
                "name": "Answer Frame Lock",
                "description": "Enforces direct answers, validates first token, removes jargon",
                "rules": ["Binary starts with Yes/No/Depends", "No banned phrases", "No preambles"]
            },
            {
                "id": 3,
                "name": "Source Verification Protocol",
                "description": "Judgment citation required on odd queries (1,3,5...)",
                "rule": "citation_required = query_count % 2 == 1"
            },
            {
                "id": 4,
                "name": "Length & Transition Governor",
                "description": "Enforces word limits by query type",
                "limits": {
                    "BINARY": "200-300 words",
                    "FACTUAL": "100-150 words",
                    "PROCESS": "250-350 words",
                    "TEMPORAL": "200-300 words"
                }
            },
            {
                "id": 5,
                "name": "Abstention & Conflict Resolution",
                "description": "Handles uncertainty and conflicting precedents",
                "modes": ["Abstain if no holdings", "Split view if conflict"]
            },
            {
                "id": 6,
                "name": "Domain Router",
                "description": "Detects legal domain, prevents cross-domain drift",
                "domains": ["IBC", "CRIMINAL", "FAMILY", "CIVIL", "CONSTITUTIONAL", "PROPERTY", "CORPORATE", "LABOUR", "TAXATION", "TRADEMARK"]
            },
            {
                "id": 7,
                "name": "Query Scope Boundary",
                "description": "Excludes policy rationale, history, projections",
                "includes": ["Direct answer", "Statutory basis", "Citation", "Applicability"],
                "excludes": ["Policy rationale", "Legislative history", "Future projections"]
            },
            {
                "id": 8,
                "name": "Conversation Carryover",
                "description": "30-point logic for context preservation across queries",
                "features": ["Continuation detection", "Pronoun resolution", "Subject injection", "Stage tracking"]
            },
            {
                "id": 9,
                "name": "Three Follow-Up Generator",
                "description": "Generates contextual follow-up questions",
                "types": [
                    {"type": "EXTENDED", "purpose": "Goes deeper into current topic"},
                    {"type": "ADJACENT", "purpose": "Related legal provision"},
                    {"type": "SOLUTION", "purpose": "Actionable next step"}
                ]
            }
        ]
    }


@router.post("/classify")
async def classify_query(
    query: str,
    current_lawyer: dict = Depends(get_lawyer)
):
    """
    Classify a query without processing.
    Returns query type, domain, and whether citation is needed.
    """
    from modules.factual_research import (
        classify_query_intent,
        detect_domain,
    )

    query_type = classify_query_intent(query)
    domain = detect_domain(query)

    return {
        "query": query,
        "query_type": query_type.value,
        "domain": domain.value,
        "markers_detected": {
            "binary": any(m in query.lower() for m in ["does", "can", "is", "whether"]),
            "factual": any(m in query.lower() for m in ["what", "which", "who"]),
            "process": any(m in query.lower() for m in ["how", "steps", "procedure"]),
            "temporal": any(m in query.lower() for m in ["when", "timeline", "deadline"])
        }
    }
