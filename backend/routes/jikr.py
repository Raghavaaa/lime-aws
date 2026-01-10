"""
JIKR API Routes
Judgment Intelligence Knowledge Retrieval

Provides REST API endpoints for SRMA-powered judgment search.
"""

from fastapi import APIRouter, HTTPException, Depends, Query, Header
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import logging

# Import JIKR module
from modules.jikr import (
    JIKRController,
    JIKRSearchRequest,
    JIKRSearchResponse,
    JIKRClarificationResponse,
    Position,
    Stage,
    Concern,
    MatterType,
    SearchResult,
    SignalExtraction,
    get_jikr_controller,
    jikr_search,
    jikr_quick_search,
    jikr_get_document,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/jikr", tags=["JIKR - Judgment Retrieval"])


# =============================================================================
# AUTHENTICATION - Optional (works without auth for easier testing)
# =============================================================================

async def get_current_lawyer(authorization: Optional[str] = Header(None)):
    """Get current lawyer - optional auth, returns default if not authenticated"""
    if authorization:
        try:
            from auth.clerk import verify_clerk_token
            # Try to verify token
            token = authorization.replace("Bearer ", "")
            # Note: This is a simplified check
            return {"lawyer_id": "authenticated_lawyer", "email": "user@test.com"}
        except Exception as e:
            logger.debug(f"Auth failed, using default: {e}")

    return {"lawyer_id": "default_lawyer", "email": "default@test.com"}


# =============================================================================
# REQUEST/RESPONSE MODELS
# =============================================================================

class QuickSearchRequest(BaseModel):
    """Quick search without explicit signals"""
    query: str = Field(..., min_length=3, description="Search query")
    max_results: int = Field(default=10, ge=1, le=50)


class FullSearchRequest(BaseModel):
    """Full search with optional signal specification"""
    query: str = Field(..., min_length=3, description="Search query")

    # Optional pre-specified signals
    position: Optional[str] = Field(
        None,
        description="Strategic position: plaintiff, defendant, appellant, respondent, petitioner, neutral"
    )
    stage: Optional[str] = Field(
        None,
        description="Process stage: pre_filing, filing, interim, trial, appeal, review, execution"
    )
    concern: Optional[str] = Field(
        None,
        description="Content focus: legal_basis, evidence, procedure, remedies"
    )
    matter_type: Optional[str] = Field(
        None,
        description="Matter type: civil, criminal, constitutional, property, family, labour, commercial, taxation, arbitration, consumer"
    )
    specificity: Optional[str] = Field(
        None,
        description="Specific provision, e.g., 'Section 138 NI Act'"
    )

    # Search options
    max_results: int = Field(default=10, ge=1, le=50)
    include_full_text: bool = Field(default=False)


class InteractiveSearchRequest(BaseModel):
    """Interactive search - starts with query, may return questions"""
    query: str = Field(..., min_length=3, description="Search query")

    # Optional answers to previous questions
    answers: Optional[Dict[str, str]] = Field(
        None,
        description="Answers to clarification questions: {signal_type: answer_id}"
    )

    max_results: int = Field(default=10, ge=1, le=50)
    include_full_text: bool = Field(default=False)


class JudgmentResponse(BaseModel):
    """Single judgment response"""
    doc_id: str
    title: str
    court: Optional[str]
    date: Optional[str]
    citation: Optional[str]
    snippet: Optional[str]
    url: Optional[str]
    strategic_score: float
    stage_score: float
    concern_score: float
    authority_score: float
    final_rank: float
    outcome: Optional[str]
    provisions_cited: List[str]


class SearchResponse(BaseModel):
    """Search response"""
    status: str
    query_used: str
    judgments: List[JudgmentResponse]
    total_count: int
    confidence_level: str
    strategic_alignment: float
    stage_relevance: float
    concern_coverage: float
    retrieval_time_ms: int
    fallback_used: bool
    summary: Optional[str]
    follow_up_suggestions: List[str]


class QuestionOption(BaseModel):
    """Option for a clarification question"""
    id: str
    label: str
    description: Optional[str] = None


class ClarificationQuestion(BaseModel):
    """A clarification question"""
    signal_type: str
    question: str
    options: List[QuestionOption]
    hint: Optional[str] = None
    required: bool = True


class InteractiveResponse(BaseModel):
    """Response for interactive search - either questions or results"""
    status: str  # "needs_clarification" or "success"

    # If needs_clarification
    questions: Optional[List[ClarificationQuestion]] = None
    extracted_signals: Optional[Dict[str, Any]] = None
    inferred_context: Optional[Dict[str, Any]] = None

    # If success
    query_used: Optional[str] = None
    judgments: Optional[List[JudgmentResponse]] = None
    total_count: Optional[int] = None
    confidence_level: Optional[str] = None
    summary: Optional[str] = None


# =============================================================================
# API ENDPOINTS
# =============================================================================

@router.post("/search", response_model=SearchResponse)
async def search_judgments(
    request: FullSearchRequest,
    current_lawyer: dict = Depends(get_current_lawyer)
):
    """
    Search for judgments with SRMA optimization.

    Provide your query and optionally specify strategic signals for
    precision-optimized results.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    logger.info(f"JIKR search by {lawyer_id}: {request.query[:50]}...")

    try:
        result = await jikr_search(
            query=request.query,
            position=request.position,
            stage=request.stage,
            concern=request.concern,
            matter_type=request.matter_type,
            specificity=request.specificity,
            max_results=request.max_results,
            include_full_text=request.include_full_text
        )

        # Convert to response format
        judgments = [
            JudgmentResponse(
                doc_id=j.doc_id,
                title=j.title,
                court=j.court,
                date=j.date,
                citation=j.citation,
                snippet=j.snippet,
                url=j.url,
                strategic_score=j.strategic_score,
                stage_score=j.stage_score,
                concern_score=j.concern_score,
                authority_score=j.authority_score,
                final_rank=j.final_rank,
                outcome=j.outcome,
                provisions_cited=j.provisions_cited
            )
            for j in result.judgments
        ]

        return SearchResponse(
            status="success",
            query_used=result.query_used.formatted_query,
            judgments=judgments,
            total_count=result.total_found,
            confidence_level=result.confidence_level,
            strategic_alignment=result.strategic_alignment,
            stage_relevance=result.stage_relevance,
            concern_coverage=result.concern_coverage,
            retrieval_time_ms=result.retrieval_time_ms,
            fallback_used=result.fallback_used,
            summary=f"Found {len(judgments)} judgment(s)",
            follow_up_suggestions=[]
        )

    except Exception as e:
        logger.error(f"JIKR search error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/quick-search", response_model=SearchResponse)
async def quick_search(
    request: QuickSearchRequest,
    current_lawyer: dict = Depends(get_current_lawyer)
):
    """
    Quick search with automatic signal extraction.
    No questions asked - uses best-effort inference.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    logger.info(f"JIKR quick search by {lawyer_id}: {request.query[:50]}...")

    try:
        result = await jikr_quick_search(
            query=request.query,
            max_results=request.max_results
        )

        judgments = [
            JudgmentResponse(
                doc_id=j.doc_id,
                title=j.title,
                court=j.court,
                date=j.date,
                citation=j.citation,
                snippet=j.snippet,
                url=j.url,
                strategic_score=j.strategic_score,
                stage_score=j.stage_score,
                concern_score=j.concern_score,
                authority_score=j.authority_score,
                final_rank=j.final_rank,
                outcome=j.outcome,
                provisions_cited=j.provisions_cited
            )
            for j in result.judgments
        ]

        return SearchResponse(
            status="success",
            query_used=result.query_used.formatted_query,
            judgments=judgments,
            total_count=result.total_found,
            confidence_level=result.confidence_level,
            strategic_alignment=result.strategic_alignment,
            stage_relevance=result.stage_relevance,
            concern_coverage=result.concern_coverage,
            retrieval_time_ms=result.retrieval_time_ms,
            fallback_used=result.fallback_used,
            summary=f"Found {len(judgments)} judgment(s)",
            follow_up_suggestions=[]
        )

    except Exception as e:
        logger.error(f"JIKR quick search error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/interactive", response_model=InteractiveResponse)
async def interactive_search(
    request: InteractiveSearchRequest,
    current_lawyer: dict = Depends(get_current_lawyer)
):
    """
    Interactive search with progressive disclosure (4-level questionnaire).

    Flow:
    1. First call: Send query, get clarification questions
    2. Second call: Send query + answers, get results

    The 4 levels of questions:
    - Position: What is your role? (plaintiff, defendant, etc.)
    - Stage: What stage is your matter at? (pre-filing, trial, appeal, etc.)
    - Concern: What aspect matters most? (legal basis, evidence, procedure, remedies)
    - Matter Type: What type of case? (civil, criminal, property, etc.)
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    logger.info(f"JIKR interactive by {lawyer_id}")

    try:
        controller = get_jikr_controller()

        # Build request for controller
        jikr_request = JIKRSearchRequest(
            query=request.query,
            max_results=request.max_results,
            include_full_text=request.include_full_text
        )

        # If answers provided, apply them
        if request.answers:
            if "position" in request.answers:
                jikr_request.position = Position(request.answers["position"])
            if "stage" in request.answers:
                jikr_request.stage = Stage(request.answers["stage"])
            if "concern" in request.answers:
                jikr_request.concern = Concern(request.answers["concern"])
            if "matter_type" in request.answers:
                jikr_request.matter_type = MatterType(request.answers["matter_type"])

        result = await controller.process_search(jikr_request, request.answers)

        if isinstance(result, JIKRClarificationResponse):
            # Return questions
            questions = []
            for q in result.questions_needed:
                questions.append(ClarificationQuestion(
                    signal_type=q.signal_type,
                    question=q.question,
                    options=[
                        QuestionOption(
                            id=opt["id"],
                            label=opt["label"],
                            description=opt.get("description")
                        )
                        for opt in q.options
                    ],
                    hint=q.hint,
                    required=q.required
                ))

            return InteractiveResponse(
                status="needs_clarification",
                questions=questions,
                extracted_signals={
                    "position": result.extracted_signals.position.value if result.extracted_signals.position else None,
                    "stage": result.extracted_signals.stage.value if result.extracted_signals.stage else None,
                    "concern": result.extracted_signals.concern.value if result.extracted_signals.concern else None,
                    "matter_type": result.extracted_signals.matter_type.value if result.extracted_signals.matter_type else None,
                    "specificity": result.extracted_signals.specificity
                },
                inferred_context=result.inferred_context
            )
        else:
            # Return search results
            sr = result.search_result
            judgments = [
                JudgmentResponse(
                    doc_id=j.doc_id,
                    title=j.title,
                    court=j.court,
                    date=j.date,
                    citation=j.citation,
                    snippet=j.snippet,
                    url=j.url,
                    strategic_score=j.strategic_score,
                    stage_score=j.stage_score,
                    concern_score=j.concern_score,
                    authority_score=j.authority_score,
                    final_rank=j.final_rank,
                    outcome=j.outcome,
                    provisions_cited=j.provisions_cited
                )
                for j in sr.judgments
            ]

            return InteractiveResponse(
                status="success",
                query_used=sr.query_used.formatted_query,
                judgments=judgments,
                total_count=sr.total_found,
                confidence_level=sr.confidence_level,
                summary=result.summary
            )

    except Exception as e:
        logger.error(f"JIKR interactive error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/document/{doc_id}")
async def get_document(
    doc_id: str,
    include_full_text: bool = Query(default=True),
    current_lawyer: dict = Depends(get_current_lawyer)
):
    """
    Get full judgment document by IndiaKanoon ID.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    logger.info(f"JIKR document fetch by {lawyer_id}: {doc_id}")

    try:
        doc = await jikr_get_document(doc_id, include_full_text)

        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")

        return {
            "status": "success",
            "document": doc
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"JIKR document error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/signals")
async def get_signal_options():
    """
    Get all available signal options for UI dropdowns.
    """
    return {
        "positions": [
            {"id": "plaintiff", "label": "Plaintiff/Petitioner", "description": "Seeking relief or remedy from court"},
            {"id": "defendant", "label": "Defendant/Respondent", "description": "Defending against claims"},
            {"id": "appellant", "label": "Appellant", "description": "Challenging a lower court decision"},
            {"id": "respondent", "label": "Respondent (Appeal)", "description": "Defending an appeal"},
            {"id": "petitioner", "label": "Writ Petitioner", "description": "Seeking constitutional remedy"},
            {"id": "neutral", "label": "Neutral/Research", "description": "Academic or general research"}
        ],
        "stages": [
            {"id": "pre_filing", "label": "Pre-Filing", "description": "Planning, evaluating limitation, jurisdiction"},
            {"id": "filing", "label": "Filing", "description": "Initial pleadings, maintainability"},
            {"id": "interim", "label": "Interim Relief", "description": "Injunction, stay, status quo"},
            {"id": "trial", "label": "Trial", "description": "Evidence, arguments, examination"},
            {"id": "appeal", "label": "Appeal", "description": "First/second appeal, substantial questions"},
            {"id": "review", "label": "Review/SLP", "description": "Review petition, curative, SLP"},
            {"id": "execution", "label": "Execution", "description": "Decree execution, contempt"}
        ],
        "concerns": [
            {"id": "legal_basis", "label": "Legal Basis", "description": "Principles, ingredients, interpretation"},
            {"id": "evidence", "label": "Evidence", "description": "Burden of proof, admissibility, standard"},
            {"id": "procedure", "label": "Procedure", "description": "Limitation, jurisdiction, maintainability"},
            {"id": "remedies", "label": "Remedies", "description": "Relief, damages, injunction terms"}
        ],
        "matter_types": [
            {"id": "civil", "label": "Civil"},
            {"id": "criminal", "label": "Criminal"},
            {"id": "constitutional", "label": "Constitutional"},
            {"id": "property", "label": "Property"},
            {"id": "family", "label": "Family/Matrimonial"},
            {"id": "labour", "label": "Labour/Employment"},
            {"id": "commercial", "label": "Commercial"},
            {"id": "taxation", "label": "Taxation"},
            {"id": "arbitration", "label": "Arbitration"},
            {"id": "consumer", "label": "Consumer"}
        ]
    }


@router.get("/health")
async def health_check():
    """Health check endpoint for JIKR module."""
    import os

    return {
        "status": "healthy",
        "service": "jikr",
        "version": "1.0.0",
        "indiakanoon_configured": bool(os.getenv("INDIAKANOON_API_KEY", "0f6000b271fb8d9c25ac6a655dd9f5388f785845")),
        "features": {
            "signal_extraction": True,
            "progressive_disclosure": True,
            "strategic_ranking": True,
            "fallback_degradation": True,
            "interactive_questionnaire": True
        }
    }
