"""
Research Final - Enhanced with Citations, Bookmarks, Notes, Search, Export
"""

from fastapi import APIRouter, HTTPException, Depends, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel
from typing import Optional, List
import logging
from datetime import datetime
from io import BytesIO

from modules.research_engine import ResearchController
from services.output_cleaner import strip_template_format

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/research", tags=["Research Final"])


security = HTTPBearer(auto_error=False)

# Initialize controller
research_controller = ResearchController()

# Import proper authentication
try:
    from auth.clerk import verify_clerk_token
    AUTH_AVAILABLE = True
except ImportError:
    AUTH_AVAILABLE = False
    async def verify_clerk_token():
        return {"lawyer_id": "default_lawyer", "email": "default@test.com"}


# Use proper auth - extract lawyer_id from JWT token
async def get_lawyer(current_lawyer: dict = Depends(verify_clerk_token) if AUTH_AVAILABLE else {"lawyer_id": "default_lawyer"}):
    """Extract lawyer from JWT token for proper tenant isolation"""
    return current_lawyer


class ResearchRequest(BaseModel):
    query: str
    client_id: Optional[str] = None
    thread_id: Optional[str] = None  # For threaded conversations
    session_id: Optional[str] = None  # For memory context across queries
    use_memory_context: bool = True  # Enable/disable memory context


class UpdateNotesRequest(BaseModel):
    notes: str


class UpdateTagsRequest(BaseModel):
    tags: List[str]


class RenameRequest(BaseModel):
    custom_title: str


@router.post("/")
async def research_endpoint(
    request: ResearchRequest,
    current_lawyer: dict = Depends(get_lawyer)
):
    """
    Main research endpoint - POST /api/v1/research/
    Returns research with citations and follow-up questions.
    Supports memory context across queries within a session.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    try:
        logger.info(f"Research query from {lawyer_id}: {request.query[:100]}")

        # Execute pipeline with memory context support
        result = await research_controller.process_research_query(
            query=request.query,
            lawyer_id=lawyer_id,
            session_id=request.session_id,
            use_memory_context=request.use_memory_context
        )

        if result.get("status") == "error":
            raise HTTPException(status_code=500, detail=result.get("error"))

        # Strip problematic template format from output
        final_content = strip_template_format(result["final_content"])

        # Return in format frontend expects with session info
        return {
            "id": result["research_id"],
            "query": result["input_query"],
            "answer": final_content,
            "result": final_content,
            "citations": result.get("citations", []),
            "followup_questions": result.get("followup_questions", []),
            "status": result["status"],
            "latency_ms": result["latency_ms"],
            "timestamp": result["timestamp"],
            # Memory context info
            "session_id": result.get("session_id"),
            "is_new_session": result.get("is_new_session", True),
            "context_summary": result.get("context_summary")
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Research failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/history")
async def get_history(
    current_lawyer: dict = Depends(get_lawyer),
    limit: int = Query(50, ge=1, le=200),
    search: Optional[str] = Query(None),
    bookmarked_only: bool = Query(False),
    query_type: Optional[str] = Query(None),
    section: Optional[str] = Query(None)
):
    """Get research history with filters"""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    
    try:
        result = research_controller.get_history(
            lawyer_id=lawyer_id,
            limit=limit,
            search=search,
            bookmarked_only=bookmarked_only,
            query_type=query_type,
            section=section
        )
        return result
    except Exception as e:
        logger.error(f"Get history failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{research_id}")
async def get_research(
    research_id: str,
    current_lawyer: dict = Depends(get_lawyer)
):
    """Get specific research by ID"""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    
    try:
        result = research_controller.get_research(research_id)
        if not result.get("found"):
            raise HTTPException(status_code=404, detail="Research not found")
        
        research = result["research"]
        # Verify ownership
        if research.get("lawyer_id") != lawyer_id:
            raise HTTPException(status_code=403, detail="Access denied")
        
        return research
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get research failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{research_id}/bookmark")
async def toggle_bookmark(
    research_id: str,
    current_lawyer: dict = Depends(get_lawyer)
):
    """Toggle bookmark status"""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    
    try:
        is_bookmarked = research_controller.toggle_bookmark(research_id, lawyer_id)
        return {"is_bookmarked": is_bookmarked}
    except Exception as e:
        logger.error(f"Toggle bookmark failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{research_id}/notes")
async def update_notes(
    research_id: str,
    request: UpdateNotesRequest,
    current_lawyer: dict = Depends(get_lawyer)
):
    """Update notes for research"""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    
    try:
        success = research_controller.update_notes(research_id, lawyer_id, request.notes)
        if not success:
            raise HTTPException(status_code=404, detail="Research not found")
        return {"success": True, "notes": request.notes}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Update notes failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{research_id}/tags")
async def update_tags(
    research_id: str,
    request: UpdateTagsRequest,
    current_lawyer: dict = Depends(get_lawyer)
):
    """Update tags for research"""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    
    try:
        success = research_controller.update_tags(research_id, lawyer_id, request.tags)
        if not success:
            raise HTTPException(status_code=404, detail="Research not found")
        return {"success": True, "tags": request.tags}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Update tags failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{research_id}/rename")
async def rename_research(
    research_id: str,
    request: RenameRequest,
    current_lawyer: dict = Depends(get_lawyer)
):
    """Rename research with custom title"""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    
    try:
        success = research_controller.rename_research(research_id, lawyer_id, request.custom_title)
        if not success:
            raise HTTPException(status_code=404, detail="Research not found")
        return {"success": True, "custom_title": request.custom_title}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Rename failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{research_id}/pdf")
async def export_pdf(
    research_id: str,
    current_lawyer: dict = Depends(get_lawyer)
):
    """Export research as PDF"""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    
    try:
        result = research_controller.get_research(research_id)
        if not result.get("found"):
            raise HTTPException(status_code=404, detail="Research not found")
        
        research = result["research"]
        if research.get("lawyer_id") != lawyer_id:
            raise HTTPException(status_code=403, detail="Access denied")
        
        # Generate PDF
        pdf_bytes = _generate_research_pdf(research)
        
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="research_{research_id}.pdf"'
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"PDF export failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


def _generate_research_pdf(research: dict) -> bytes:
    """Generate PDF from research"""
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
    from reportlab.lib.units import inch
    
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    styles = getSampleStyleSheet()
    story = []
    
    # Title
    title = research.get("custom_title") or research.get("input_query", "Legal Research")
    title_para = Paragraph(f"<b>LEGAL RESEARCH REPORT</b><br/>{title}", styles['Title'])
    story.append(title_para)
    story.append(Spacer(1, 0.3 * inch))
    
    # Metadata
    timestamp = research.get("timestamp", datetime.utcnow())
    if isinstance(timestamp, str):
        timestamp_str = timestamp
    else:
        timestamp_str = timestamp.strftime('%Y-%m-%d %H:%M:%S')
    
    meta_text = f"""
    <b>Query:</b> {research.get('input_query', 'N/A')}<br/>
    <b>Generated:</b> {timestamp_str}<br/>
    <b>Status:</b> {research.get('status', 'complete').title()}<br/>
    """
    meta = Paragraph(meta_text, styles['Normal'])
    story.append(meta)
    story.append(Spacer(1, 0.2 * inch))
    
    # Answer
    answer_title = Paragraph("<b>RESEARCH ANSWER</b>", styles['Heading2'])
    story.append(answer_title)
    story.append(Spacer(1, 0.1 * inch))
    
    answer = research.get("answer", "") or research.get("deepseek_output", {}).get("content", "")
    if not answer:
        answer = "No answer available"
    
    # Split by paragraphs and handle empty content
    paragraphs = answer.split('\n\n') if answer else []
    if not paragraphs:
        paragraphs = [answer] if answer else ["No content available"]
    
    for para in paragraphs:
        if para.strip():
            # Escape HTML and preserve line breaks
            para_escaped = para.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            para_escaped = para_escaped.replace('\n', '<br/>')
            p = Paragraph(para_escaped, styles['Normal'])
            story.append(p)
            story.append(Spacer(1, 0.1 * inch))
    
    # Citations
    citations = research.get("citations", [])
    if citations:
        story.append(Spacer(1, 0.2 * inch))
        citations_title = Paragraph("<b>CITATIONS</b>", styles['Heading2'])
        story.append(citations_title)
        story.append(Spacer(1, 0.1 * inch))
        
        for i, citation in enumerate(citations, 1):
            case_name = citation.get("case_name", "")
            year = citation.get("year", "")
            citation_text = citation.get("citation", "")
            principle = citation.get("principle", "")
            
            citation_para = Paragraph(
                f"<b>{i}. {case_name}</b> ({year}) {citation_text}<br/>{principle}",
                styles['Normal']
            )
            story.append(citation_para)
            story.append(Spacer(1, 0.1 * inch))
    
    # Notes
    notes = research.get("notes", "")
    if notes:
        story.append(Spacer(1, 0.2 * inch))
        notes_title = Paragraph("<b>NOTES</b>", styles['Heading2'])
        story.append(notes_title)
        story.append(Spacer(1, 0.1 * inch))
        notes_para = Paragraph(notes.replace('\n', '<br/>'), styles['Normal'])
        story.append(notes_para)
    
    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()


@router.get("/health")
async def health():
    """Health check"""
    return {
        "service": "research_final",
        "status": "operational",
        "endpoint": "/api/v1/research/",
        "memory_context": "enabled"
    }


# ==================== Session Management Endpoints ====================

class UpdateSessionTagsRequest(BaseModel):
    tags: List[str]


@router.get("/sessions")
async def get_sessions(
    current_lawyer: dict = Depends(get_lawyer),
    limit: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(None, description="Filter by status: active, completed"),
    include_context: bool = Query(False, description="Include full accumulated context")
):
    """
    Get research sessions for the current lawyer.
    Sessions track multiple queries with accumulated context.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    try:
        result = research_controller.get_sessions(
            lawyer_id=lawyer_id,
            limit=limit,
            status=status,
            include_context=include_context
        )
        return result
    except Exception as e:
        logger.error(f"Get sessions failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/sessions/{session_id}")
async def get_session(
    session_id: str,
    current_lawyer: dict = Depends(get_lawyer)
):
    """Get a specific research session with full context"""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    try:
        result = research_controller.get_session(session_id)
        if not result.get("found"):
            raise HTTPException(status_code=404, detail="Session not found")

        session = result["session"]
        # Verify ownership
        if session.get("lawyer_id") != lawyer_id:
            raise HTTPException(status_code=403, detail="Access denied")

        return session
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get session failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/sessions/{session_id}/context")
async def get_session_context(
    session_id: str,
    current_lawyer: dict = Depends(get_lawyer)
):
    """
    Get a readable summary of the session's accumulated context.
    Useful for understanding what has been discussed in the session.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    try:
        # First verify ownership
        session_result = research_controller.get_session(session_id)
        if not session_result.get("found"):
            raise HTTPException(status_code=404, detail="Session not found")
        if session_result["session"].get("lawyer_id") != lawyer_id:
            raise HTTPException(status_code=403, detail="Access denied")

        result = research_controller.get_session_context_summary(session_id)
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get session context failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/sessions/{session_id}/end")
async def end_session(
    session_id: str,
    current_lawyer: dict = Depends(get_lawyer)
):
    """End a research session and mark it as completed"""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    try:
        success = research_controller.end_session(session_id, lawyer_id)
        if not success:
            raise HTTPException(status_code=404, detail="Session not found or access denied")
        return {"success": True, "message": "Session ended"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"End session failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/sessions/{session_id}/bookmark")
async def toggle_session_bookmark(
    session_id: str,
    current_lawyer: dict = Depends(get_lawyer)
):
    """Toggle bookmark status for a session"""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    try:
        is_bookmarked = research_controller.toggle_session_bookmark(session_id, lawyer_id)
        return {"is_bookmarked": is_bookmarked}
    except Exception as e:
        logger.error(f"Toggle session bookmark failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/sessions/{session_id}/tags")
async def update_session_tags(
    session_id: str,
    request: UpdateSessionTagsRequest,
    current_lawyer: dict = Depends(get_lawyer)
):
    """Update tags for a research session"""
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    try:
        success = research_controller.update_session_tags(session_id, lawyer_id, request.tags)
        if not success:
            raise HTTPException(status_code=404, detail="Session not found")
        return {"success": True, "tags": request.tags}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Update session tags failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/sessions/new")
async def start_new_session(
    request: ResearchRequest,
    current_lawyer: dict = Depends(get_lawyer)
):
    """
    Explicitly start a new research session.
    Use this when you want to start fresh even if there's an active session.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")

    try:
        session_id = research_controller.start_new_session(lawyer_id, request.query)
        return {
            "session_id": session_id,
            "message": "New session started",
            "initial_query": request.query
        }
    except Exception as e:
        logger.error(f"Start new session failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
