"""
Marker Routes - Text Highlighting API

Endpoints for managing text markers/highlights on judgments and documents.
Press 'm' on selected text to toggle marker.
"""

from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel
from typing import Optional, List
import logging

from services.marker_service import get_marker_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/markers", tags=["Markers"])

# Import authentication
try:
    from auth.clerk import verify_clerk_token
    AUTH_AVAILABLE = True
except ImportError:
    AUTH_AVAILABLE = False
    async def verify_clerk_token():
        return {"lawyer_id": "default_lawyer", "email": "default@test.com"}


# ============================================================================
# Request/Response Models
# ============================================================================

class AddMarkerRequest(BaseModel):
    document_id: str
    document_type: str  # "judgment", "research", "document", "consultation"
    text: str
    start_offset: int
    end_offset: int
    context: Optional[str] = None
    color: str = "yellow"
    note: Optional[str] = None


class ToggleMarkerRequest(BaseModel):
    document_id: str
    document_type: str
    text: str
    start_offset: int
    end_offset: int
    context: Optional[str] = None


class UpdateNoteRequest(BaseModel):
    note: str


class UpdateColorRequest(BaseModel):
    color: str


# ============================================================================
# API Endpoints
# ============================================================================

@router.post("/")
async def add_marker(
    request: AddMarkerRequest,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Add a new text marker/highlight.

    Creates a permanent highlight that persists forever.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    service = get_marker_service()

    marker = await service.add_marker(
        lawyer_id=lawyer_id,
        document_id=request.document_id,
        document_type=request.document_type,
        text=request.text,
        start_offset=request.start_offset,
        end_offset=request.end_offset,
        context=request.context,
        color=request.color,
        note=request.note
    )

    return {"success": True, "marker": marker}


@router.post("/toggle")
async def toggle_marker(
    request: ToggleMarkerRequest,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Toggle marker on/off at a position.

    - If marker exists at position: removes it
    - If no marker at position: adds it

    Called when user presses 'm' on selected text.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    service = get_marker_service()

    result = await service.toggle_marker(
        lawyer_id=lawyer_id,
        document_id=request.document_id,
        document_type=request.document_type,
        text=request.text,
        start_offset=request.start_offset,
        end_offset=request.end_offset,
        context=request.context
    )

    return {"success": True, **result}


@router.delete("/{marker_id}")
async def remove_marker(
    marker_id: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Remove a marker by ID.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    service = get_marker_service()

    success = await service.remove_marker(lawyer_id, marker_id)

    if not success:
        raise HTTPException(status_code=404, detail="Marker not found")

    return {"success": True, "message": "Marker removed"}


@router.get("/document/{document_id}")
async def get_document_markers(
    document_id: str,
    document_type: Optional[str] = Query(None),
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Get all markers for a specific document.

    Returns markers sorted by position (start_offset).
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    service = get_marker_service()

    markers = await service.get_markers_for_document(
        lawyer_id=lawyer_id,
        document_id=document_id,
        document_type=document_type
    )

    return {"document_id": document_id, "markers": markers, "count": len(markers)}


@router.get("/all")
async def get_all_markers(
    document_type: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Get all markers for the current lawyer.

    Supports filtering by document type and pagination.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    service = get_marker_service()

    result = await service.get_all_markers(
        lawyer_id=lawyer_id,
        document_type=document_type,
        limit=limit,
        offset=offset
    )

    return result


@router.get("/search")
async def search_markers(
    q: str = Query(..., min_length=2),
    limit: int = Query(50, ge=1, le=200),
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Search markers by text content or notes.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    service = get_marker_service()

    markers = await service.search_markers(
        lawyer_id=lawyer_id,
        search_text=q,
        limit=limit
    )

    return {"query": q, "markers": markers, "count": len(markers)}


@router.put("/{marker_id}/note")
async def update_marker_note(
    marker_id: str,
    request: UpdateNoteRequest,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Update the note/annotation on a marker.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    service = get_marker_service()

    success = await service.update_marker_note(
        lawyer_id=lawyer_id,
        marker_id=marker_id,
        note=request.note
    )

    if not success:
        raise HTTPException(status_code=404, detail="Marker not found")

    return {"success": True, "message": "Note updated"}


@router.put("/{marker_id}/color")
async def update_marker_color(
    marker_id: str,
    request: UpdateColorRequest,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Update marker highlight color.

    Valid colors: yellow, green, blue, red, orange, pink, purple
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    service = get_marker_service()

    success = await service.update_marker_color(
        lawyer_id=lawyer_id,
        marker_id=marker_id,
        color=request.color
    )

    if not success:
        raise HTTPException(status_code=404, detail="Marker not found")

    return {"success": True, "message": "Color updated"}


@router.get("/stats")
async def get_marker_stats(
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Get marker statistics for the current lawyer.

    Returns total count, breakdown by document type and color.
    """
    lawyer_id = current_lawyer.get("lawyer_id", "default_lawyer")
    service = get_marker_service()

    stats = await service.get_marker_stats(lawyer_id)

    return {"lawyer_id": lawyer_id, **stats}
