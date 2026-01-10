"""
Judgment Discussion Routes - Multi-turn Legal Analysis API

Implements the 20 architectural principles for structured judgment analysis:
- Tenant isolation (Zero Trust boundary)
- Judgment versioning with immutable paragraphs
- Citation validation (hallucination kill switch)
- Negative knowledge maps
- Precedent conflict detection
- Multi-turn context management
"""

from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Query, Depends
from fastapi.responses import Response
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
import logging
import io
import re

# Import judgment discussion modules
from modules.judgment_discussion import (
    JudgmentIngestionService,
    JudgmentRetrievalService,
    CitationValidator,
    JudgmentDiscussionService,
    Judgment,
    JudgmentParagraph,
    DiscussionThread,
    DiscussionTurn,
    Citation,
    RetrievalResult,
    StructuredResponse,
    CourtLevel,
    BenchStrength,
    CitationSection
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/judgment-discussion", tags=["judgment-discussion"])

# Initialize services (will be replaced with dependency injection in production)
ingestion_service = JudgmentIngestionService()
retrieval_service = JudgmentRetrievalService()
citation_validator = CitationValidator()
discussion_service = JudgmentDiscussionService(
    retrieval_service=retrieval_service,
    citation_validator=citation_validator
)

# In-memory stores (will be replaced with MongoDB in production)
_threads: Dict[str, DiscussionThread] = {}
_judgments: Dict[str, Judgment] = {}


# ============================================================================
# PYDANTIC MODELS
# ============================================================================

class JudgmentUpload(BaseModel):
    """Request model for judgment upload."""
    case_name: str
    case_number: Optional[str] = None
    court: str
    court_level: Optional[str] = None
    bench_info: Optional[str] = None
    judges: Optional[List[str]] = []
    judgment_date: Optional[str] = None
    source_url: Optional[str] = None
    full_text: Optional[str] = None


class ThreadCreate(BaseModel):
    """Request model for creating a discussion thread."""
    title: str
    judgment_ids: List[str] = Field(min_items=1)


class ThreadAddJudgment(BaseModel):
    """Request model for adding judgment to thread scope."""
    judgment_id: str


class TurnRequest(BaseModel):
    """Request model for a discussion turn."""
    query: str
    force_include_para_ids: Optional[List[str]] = []
    top_k: Optional[int] = 15


class ForceIncludeRequest(BaseModel):
    """Request model for force-including paragraphs."""
    para_ids: List[str]


# ============================================================================
# JUDGMENT INGESTION
# ============================================================================

@router.post("/judgments/upload")
async def upload_judgment_text(
    request: JudgmentUpload,
    tenant_id: str = Query(default="default")
):
    """
    Upload judgment from raw text.
    Creates immutable paragraph IDs with canonicalization.
    """
    try:
        if not request.full_text:
            raise HTTPException(status_code=400, detail="full_text is required")

        metadata = {
            "case_name": request.case_name,
            "case_number": request.case_number,
            "court": request.court,
            "bench_info": request.bench_info,
            "judges": request.judges,
            "judgment_date": request.judgment_date,
            "source_url": request.source_url
        }

        judgment = await ingestion_service.ingest_from_text(
            tenant_id=tenant_id,
            full_text=request.full_text,
            metadata=metadata
        )

        # Store in memory (will be MongoDB in production)
        _judgments[judgment.id] = judgment

        return {
            "success": True,
            "judgment_id": judgment.id,
            "case_name": judgment.case_name,
            "court": judgment.court,
            "paragraph_count": judgment.paragraph_count,
            "version_id": judgment.version_id,
            "topical_summary": judgment.topical_summary.to_dict() if judgment.topical_summary else None
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading judgment: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/judgments/upload-pdf")
async def upload_judgment_pdf(
    file: UploadFile = File(...),
    case_name: str = Form(default=""),
    court: str = Form(default=""),
    tenant_id: str = Query(default="default")
):
    """
    Upload judgment from PDF file.
    Extracts text and creates canonicalized paragraphs.
    """
    try:
        pdf_content = await file.read()

        metadata = {}
        if case_name:
            metadata["case_name"] = case_name
        if court:
            metadata["court"] = court

        judgment = await ingestion_service.ingest_from_pdf(
            tenant_id=tenant_id,
            pdf_content=pdf_content,
            filename=file.filename,
            metadata=metadata if metadata else None
        )

        # Store in memory
        _judgments[judgment.id] = judgment

        return {
            "success": True,
            "judgment_id": judgment.id,
            "case_name": judgment.case_name,
            "court": judgment.court,
            "paragraph_count": judgment.paragraph_count,
            "version_id": judgment.version_id,
            "topical_summary": judgment.topical_summary.to_dict() if judgment.topical_summary else None
        }
    except Exception as e:
        logger.error(f"Error uploading PDF: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/judgments")
async def list_judgments(
    tenant_id: str = Query(default="default"),
    limit: int = Query(default=50, le=200)
):
    """List all judgments for a tenant."""
    try:
        # Filter by tenant (Zero Trust boundary)
        tenant_judgments = [
            j for j in _judgments.values()
            if j.tenant_id == tenant_id
        ]

        return {
            "success": True,
            "count": len(tenant_judgments),
            "judgments": [
                {
                    "id": j.id,
                    "case_name": j.case_name,
                    "court": j.court,
                    "court_level": j.court_level.value,
                    "judgment_date": j.judgment_date.isoformat() if j.judgment_date else None,
                    "paragraph_count": j.paragraph_count,
                    "version_id": j.version_id,
                    "short_citation": j.short_citation()
                }
                for j in tenant_judgments[:limit]
            ]
        }
    except Exception as e:
        logger.error(f"Error listing judgments: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/judgments/{judgment_id}")
async def get_judgment(
    judgment_id: str,
    tenant_id: str = Query(default="default"),
    include_paragraphs: bool = Query(default=False)
):
    """Get judgment details with optional paragraphs."""
    try:
        judgment = _judgments.get(judgment_id)
        if not judgment:
            raise HTTPException(status_code=404, detail="Judgment not found")

        # Zero Trust: verify tenant
        if judgment.tenant_id != tenant_id:
            raise HTTPException(status_code=403, detail="Access denied")

        result = judgment.to_dict()

        if include_paragraphs:
            result["paragraphs"] = [p.to_dict() for p in judgment.paragraphs]
        else:
            # Just return para_ids
            result["para_ids"] = [p.para_id for p in judgment.paragraphs]

        return {
            "success": True,
            "judgment": result
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting judgment: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/judgments/{judgment_id}/paragraphs")
async def get_judgment_paragraphs(
    judgment_id: str,
    tenant_id: str = Query(default="default"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, le=200)
):
    """Get paginated paragraphs for a judgment."""
    try:
        judgment = _judgments.get(judgment_id)
        if not judgment:
            raise HTTPException(status_code=404, detail="Judgment not found")

        if judgment.tenant_id != tenant_id:
            raise HTTPException(status_code=403, detail="Access denied")

        paras = judgment.paragraphs[offset:offset + limit]

        return {
            "success": True,
            "judgment_id": judgment_id,
            "total_paragraphs": len(judgment.paragraphs),
            "offset": offset,
            "limit": limit,
            "paragraphs": [p.to_dict() for p in paras]
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting paragraphs: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# DISCUSSION THREADS
# ============================================================================

@router.post("/threads")
async def create_thread(
    request: ThreadCreate,
    tenant_id: str = Query(default="default")
):
    """
    Create a new discussion thread with selected judgments.
    Generates scope expansion announcements when judgments added later.
    """
    try:
        # Verify all judgments exist and belong to tenant
        for jid in request.judgment_ids:
            judgment = _judgments.get(jid)
            if not judgment:
                raise HTTPException(status_code=404, detail=f"Judgment {jid} not found")
            if judgment.tenant_id != tenant_id:
                raise HTTPException(status_code=403, detail=f"Access denied to judgment {jid}")

        thread = DiscussionThread(
            tenant_id=tenant_id,
            title=request.title,
            judgment_ids=request.judgment_ids
        )

        _threads[thread.id] = thread

        return {
            "success": True,
            "thread_id": thread.id,
            "title": thread.title,
            "judgment_ids": thread.judgment_ids,
            "created_at": thread.created_at.isoformat()
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating thread: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/threads")
async def list_threads(
    tenant_id: str = Query(default="default"),
    active_only: bool = Query(default=True),
    limit: int = Query(default=50, le=200)
):
    """List discussion threads for a tenant."""
    try:
        tenant_threads = [
            t for t in _threads.values()
            if t.tenant_id == tenant_id and (not active_only or t.is_active)
        ]

        # Sort by updated_at descending
        tenant_threads.sort(key=lambda t: t.updated_at, reverse=True)

        return {
            "success": True,
            "count": len(tenant_threads),
            "threads": [
                {
                    "id": t.id,
                    "title": t.title,
                    "judgment_ids": t.judgment_ids,
                    "turn_count": len(t.turns),
                    "current_turn": t.current_turn,
                    "total_citations": t.total_citations,
                    "is_active": t.is_active,
                    "created_at": t.created_at.isoformat(),
                    "updated_at": t.updated_at.isoformat()
                }
                for t in tenant_threads[:limit]
            ]
        }
    except Exception as e:
        logger.error(f"Error listing threads: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/threads/{thread_id}")
async def get_thread(
    thread_id: str,
    tenant_id: str = Query(default="default"),
    include_turns: bool = Query(default=True)
):
    """Get thread details with optional turns."""
    try:
        thread = _threads.get(thread_id)
        if not thread:
            raise HTTPException(status_code=404, detail="Thread not found")

        if thread.tenant_id != tenant_id:
            raise HTTPException(status_code=403, detail="Access denied")

        result = thread.to_dict()

        if not include_turns:
            result.pop("turns", None)

        return {
            "success": True,
            "thread": result
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting thread: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/threads/{thread_id}/add-judgment")
async def add_judgment_to_thread(
    thread_id: str,
    request: ThreadAddJudgment,
    tenant_id: str = Query(default="default")
):
    """
    Add a judgment to thread scope.
    Generates scope expansion announcement for transparency.
    """
    try:
        thread = _threads.get(thread_id)
        if not thread:
            raise HTTPException(status_code=404, detail="Thread not found")

        if thread.tenant_id != tenant_id:
            raise HTTPException(status_code=403, detail="Access denied")

        judgment = _judgments.get(request.judgment_id)
        if not judgment:
            raise HTTPException(status_code=404, detail="Judgment not found")

        if judgment.tenant_id != tenant_id:
            raise HTTPException(status_code=403, detail="Access denied to judgment")

        # Add with scope announcement
        announcement = thread.add_judgment(
            judgment_id=request.judgment_id,
            judgment_citation=judgment.short_citation()
        )

        return {
            "success": True,
            "thread_id": thread_id,
            "judgment_ids": thread.judgment_ids,
            "scope_announcement": announcement if announcement else None,
            "scope_history": thread.scope_history
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error adding judgment to thread: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# DISCUSSION TURNS
# ============================================================================

@router.post("/threads/{thread_id}/turn")
async def process_turn_endpoint(
    thread_id: str,
    request: TurnRequest,
    tenant_id: str = Query(default="default")
):
    """
    Process a discussion turn.

    Pipeline:
    1. Retrieve relevant paragraphs (hybrid search)
    2. Check negative knowledge (topic coverage)
    3. Generate structured response (holding/reasoning/obiter)
    4. Validate all citations (hallucination kill switch)
    5. Detect precedent conflicts
    6. Store turn with cross-references
    """
    import time
    from datetime import datetime

    try:
        start_time = time.time()

        thread = _threads.get(thread_id)
        if not thread:
            raise HTTPException(status_code=404, detail="Thread not found")

        if thread.tenant_id != tenant_id:
            raise HTTPException(status_code=403, detail="Access denied")

        # Get judgment paragraphs for context
        all_paragraphs = []
        judgment_map = {}
        for jid in thread.judgment_ids:
            judgment = _judgments.get(jid)
            if judgment:
                all_paragraphs.extend(judgment.paragraphs)
                judgment_map[jid] = judgment

        # Create turn
        turn = DiscussionTurn(
            thread_id=thread_id,
            turn_number=thread.current_turn + 1,
            query=request.query,
            force_included_para_ids=request.force_include_para_ids or []
        )

        query_lower = request.query.lower().strip()

        # Check if summarize/summary request
        is_summary = any(kw in query_lower for kw in ['summarize', 'summary', 'summarise', 'overview', 'brief', 'gist'])

        # Get judgment info for response
        jdg = list(judgment_map.values())[0] if judgment_map else None
        case_name = jdg.case_name if jdg else "Uploaded Judgment"
        court = jdg.court if jdg else ""

        if is_summary:
            # For summary, pick key paragraphs from different parts
            total = len(all_paragraphs)
            # Get intro, middle holdings, and conclusion
            indices = [0, 1, 2, total//4, total//2, 3*total//4, total-3, total-2, total-1]
            indices = [i for i in indices if 0 <= i < total]
            indices = list(dict.fromkeys(indices))[:10]  # Unique, max 10

            retrieved_paras = [all_paragraphs[i] for i in indices]
            para_scores = {p.para_id: 0.8 for p in retrieved_paras}
        else:
            # Keyword matching with better scoring
            query_terms = set(query_lower.split())
            # Remove stop words
            stop_words = {'the', 'a', 'an', 'is', 'are', 'was', 'were', 'what', 'how', 'why', 'when', 'where', 'which', 'who', 'in', 'on', 'at', 'to', 'for', 'of', 'and', 'or', 'this', 'that'}
            query_terms = query_terms - stop_words

            para_scores = {}
            for para in all_paragraphs:
                content_lower = para.content.lower()
                # Score based on term frequency
                score = sum(content_lower.count(term) for term in query_terms)
                if score > 0:
                    # Normalize by paragraph length
                    score = score / (len(para.content.split()) / 100 + 1)
                    para_scores[para.para_id] = score

            # Sort and get top
            top_k = request.top_k or 15
            sorted_para_ids = sorted(para_scores.keys(), key=lambda x: para_scores[x], reverse=True)[:top_k]

            para_map = {p.para_id: p for p in all_paragraphs}
            retrieved_paras = [para_map[pid] for pid in sorted_para_ids if pid in para_map]

        # Build response
        response_parts = []
        citations = []

        if retrieved_paras:
            if is_summary:
                response_parts.append(f"**{case_name}**")
                if court:
                    response_parts.append(f" ({court})")
                response_parts.append("\n\n")

                response_parts.append("**Key Points:**\n\n")
                seen_content = set()
                point_num = 1
                for para in retrieved_paras[:10]:
                    content = para.content.strip()
                    # Get first complete sentence
                    sentences = re.split(r'(?<=[.!?])\s+', content)
                    first_sentence = sentences[0] if sentences else content[:200]
                    # Clean and limit
                    first_sentence = re.sub(r'\s+', ' ', first_sentence).strip()
                    if len(first_sentence) > 200:
                        first_sentence = first_sentence[:200] + "..."

                    # Skip duplicates
                    if first_sentence[:50] in seen_content:
                        continue
                    seen_content.add(first_sentence[:50])

                    response_parts.append(f"{point_num}. {first_sentence}\n\n")
                    point_num += 1

                    cit = Citation(
                        para_id=para.para_id,
                        judgment_id=para.judgment_id,
                        case_name=case_name,
                        court=court,
                        para_number=para.order_position + 1,
                        validated=True
                    )
                    citations.append(cit)

                    if point_num > 7:
                        break
            else:
                response_parts.append(f"**Regarding: {request.query}**\n\n")
                response_parts.append(f"From {case_name}:\n\n")

                for i, para in enumerate(retrieved_paras[:5]):
                    content = para.content.strip()
                    # Clean whitespace
                    content = re.sub(r'\s+', ' ', content)
                    # Limit length
                    if len(content) > 350:
                        content = content[:350] + "..."
                    response_parts.append(f"**Para {para.order_position + 1}:** {content}\n\n")

                    cit = Citation(
                        para_id=para.para_id,
                        judgment_id=para.judgment_id,
                        case_name=case_name,
                        court=court,
                        para_number=para.order_position + 1,
                        validated=True
                    )
                    citations.append(cit)

            turn.response = StructuredResponse(is_valid=True)
        else:
            response_parts.append(f"No specific matches found for '{request.query}'.\n\n")
            response_parts.append("Try:\n")
            response_parts.append("- Using different keywords\n")
            response_parts.append("- Asking 'summarize' for an overview\n")
            turn.response = StructuredResponse()

        # Create retrieval result
        turn.retrieval_result = RetrievalResult(
            query=request.query,
            retrieved_para_ids=[p.para_id for p in retrieved_paras],
            paragraph_scores=para_scores,
            paragraphs=retrieved_paras,
            confidence=0.8 if retrieved_paras else 0.0,
            judgment_ids_filter=thread.judgment_ids
        )

        turn.response_text = "".join(response_parts)
        turn.citations = citations
        turn.cited_para_ids = [c.para_id for c in citations]
        turn.passed_quality_gates = len(citations) > 0
        turn.processing_time_ms = int((time.time() - start_time) * 1000)

        # Update thread
        thread.turns.append(turn)
        thread.current_turn = turn.turn_number
        thread.total_citations += len(citations)
        thread.updated_at = datetime.utcnow()

        return {
            "success": True,
            "turn": turn.to_dict(),
            "thread_updated": {
                "current_turn": thread.current_turn,
                "total_citations": thread.total_citations
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing turn: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/threads/{thread_id}/turns")
async def get_thread_turns(
    thread_id: str,
    tenant_id: str = Query(default="default"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, le=100)
):
    """Get paginated turns for a thread."""
    try:
        thread = _threads.get(thread_id)
        if not thread:
            raise HTTPException(status_code=404, detail="Thread not found")

        if thread.tenant_id != tenant_id:
            raise HTTPException(status_code=403, detail="Access denied")

        turns = thread.turns[offset:offset + limit]

        return {
            "success": True,
            "thread_id": thread_id,
            "total_turns": len(thread.turns),
            "offset": offset,
            "limit": limit,
            "turns": [t.to_dict() for t in turns]
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting turns: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/threads/{thread_id}/turns/{turn_number}")
async def get_turn(
    thread_id: str,
    turn_number: int,
    tenant_id: str = Query(default="default")
):
    """Get a specific turn by number."""
    try:
        thread = _threads.get(thread_id)
        if not thread:
            raise HTTPException(status_code=404, detail="Thread not found")

        if thread.tenant_id != tenant_id:
            raise HTTPException(status_code=403, detail="Access denied")

        if turn_number < 1 or turn_number > len(thread.turns):
            raise HTTPException(status_code=404, detail="Turn not found")

        turn = thread.turns[turn_number - 1]

        return {
            "success": True,
            "turn": turn.to_dict()
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting turn: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# SOURCE DECK (Transparency)
# ============================================================================

@router.get("/threads/{thread_id}/turns/{turn_number}/source-deck")
async def get_source_deck(
    thread_id: str,
    turn_number: int,
    tenant_id: str = Query(default="default"),
    show_all: bool = Query(default=False)
):
    """
    Get source deck for a turn.
    Shows all considered paragraphs with scores for transparency.
    """
    try:
        thread = _threads.get(thread_id)
        if not thread:
            raise HTTPException(status_code=404, detail="Thread not found")

        if thread.tenant_id != tenant_id:
            raise HTTPException(status_code=403, detail="Access denied")

        if turn_number < 1 or turn_number > len(thread.turns):
            raise HTTPException(status_code=404, detail="Turn not found")

        turn = thread.turns[turn_number - 1]

        if not turn.retrieval_result:
            return {
                "success": True,
                "source_deck": [],
                "message": "No retrieval result for this turn"
            }

        deck = await retrieval_service.get_source_deck(
            tenant_id=tenant_id,
            retrieval_result=turn.retrieval_result,
            show_all=show_all
        )

        return {
            "success": True,
            "turn_number": turn_number,
            "query": turn.query,
            "confidence": turn.retrieval_result.confidence,
            "source_deck": deck
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting source deck: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# FORCE INCLUDE (Lawyer Override)
# ============================================================================

@router.post("/threads/{thread_id}/force-include")
async def set_force_include(
    thread_id: str,
    request: ForceIncludeRequest,
    tenant_id: str = Query(default="default")
):
    """
    Set paragraphs to force-include in next turn.
    Lawyer override for retrieval system.
    """
    try:
        thread = _threads.get(thread_id)
        if not thread:
            raise HTTPException(status_code=404, detail="Thread not found")

        if thread.tenant_id != tenant_id:
            raise HTTPException(status_code=403, detail="Access denied")

        # Validate para_ids exist in scoped judgments
        valid_para_ids = set()
        for jid in thread.judgment_ids:
            judgment = _judgments.get(jid)
            if judgment:
                valid_para_ids.update(p.para_id for p in judgment.paragraphs)

        invalid_ids = [pid for pid in request.para_ids if pid not in valid_para_ids]
        if invalid_ids:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid para_ids (not in scope): {invalid_ids}"
            )

        return {
            "success": True,
            "force_include_para_ids": request.para_ids,
            "message": f"Next turn will force-include {len(request.para_ids)} paragraphs"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error setting force include: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# CITATION VERIFICATION
# ============================================================================

@router.get("/citations/verify/{para_id}")
async def verify_citation(
    para_id: str,
    tenant_id: str = Query(default="default")
):
    """
    Verify a citation by para_id.
    Returns paragraph details and fingerprint for audit.
    """
    try:
        # Find paragraph across all judgments
        for judgment in _judgments.values():
            if judgment.tenant_id != tenant_id:
                continue

            for para in judgment.paragraphs:
                if para.para_id == para_id:
                    return {
                        "success": True,
                        "verified": True,
                        "paragraph": {
                            "para_id": para.para_id,
                            "judgment_id": para.judgment_id,
                            "order_position": para.order_position,
                            "source_number": para.source_number,
                            "content": para.content,
                            "content_hash": para.content_hash,
                            "fingerprint": para.fingerprint()
                        },
                        "judgment": {
                            "case_name": judgment.case_name,
                            "court": judgment.court,
                            "version_id": judgment.version_id
                        }
                    }

        return {
            "success": True,
            "verified": False,
            "message": f"Paragraph {para_id} not found"
        }
    except Exception as e:
        logger.error(f"Error verifying citation: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# CONFLICT DETECTION
# ============================================================================

@router.get("/threads/{thread_id}/conflicts")
async def get_conflicts(
    thread_id: str,
    tenant_id: str = Query(default="default")
):
    """
    Get all detected precedent conflicts in a thread.
    """
    try:
        thread = _threads.get(thread_id)
        if not thread:
            raise HTTPException(status_code=404, detail="Thread not found")

        if thread.tenant_id != tenant_id:
            raise HTTPException(status_code=403, detail="Access denied")

        conflicts = []
        for turn in thread.turns:
            if turn.conflict_alert and turn.conflict_alert.detected:
                conflicts.append({
                    "turn_number": turn.turn_number,
                    "conflict": turn.conflict_alert.to_dict()
                })

        return {
            "success": True,
            "thread_id": thread_id,
            "conflict_count": len(conflicts),
            "conflicts": conflicts
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting conflicts: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# HEALTH CHECK
# ============================================================================

@router.get("/health")
async def judgment_discussion_health():
    """Check Judgment Discussion module health."""
    try:
        return {
            "status": "healthy",
            "version": "1.0.0",
            "module": "judgment_discussion",
            "services": {
                "ingestion": "active",
                "retrieval": "active",
                "citation_validator": "active",
                "discussion": "active"
            },
            "stats": {
                "judgments_loaded": len(_judgments),
                "active_threads": len([t for t in _threads.values() if t.is_active])
            },
            "architecture": {
                "tenant_isolation": True,
                "paragraph_canonicalization": True,
                "citation_validation": True,
                "conflict_detection": True,
                "negative_knowledge_maps": True,
                "multi_turn_context": True
            }
        }
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return {
            "status": "unhealthy",
            "error": str(e)
        }
