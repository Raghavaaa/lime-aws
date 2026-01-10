"""
History Routes - Sprint 2
List by scope, restore state, tenant-scoped pagination
"""
import logging
from typing import Optional
from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel

from middleware.tenant_guard import get_current_lawyer, require_profile_complete
from services.history_service import history_service
from services.audit import audit_store, ActionType

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/history", tags=["History"])


@router.get("/")
@require_profile_complete
async def list_history(
    scope: Optional[str] = Query(None, description="Filter by scope: 'general' or 'client:<id>'"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Items per page"),
    current_lawyer: dict = Depends(get_current_lawyer)
):
    """
    List history items by scope with pagination.
    
    Scope options:
    - None: All scopes
    - "general": General scope only
    - "client:<id>": Client-specific scope
    """
    lawyer_id = current_lawyer["lawyer_id"]
    
    result = await history_service.list_by_scope(
        lawyer_id=lawyer_id,
        scope=scope,
        page=page,
        page_size=page_size
    )
    
    return result


@router.get("/search")
@require_profile_complete
async def search_history(
    q: str = Query(..., description="Search query"),
    scope: Optional[str] = Query(None, description="Filter by scope"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    current_lawyer: dict = Depends(get_current_lawyer)
):
    """Search history with tenant-scoped results."""
    lawyer_id = current_lawyer["lawyer_id"]
    
    result = await history_service.search(
        lawyer_id=lawyer_id,
        query=q,
        scope=scope,
        page=page,
        page_size=page_size
    )
    
    return result


@router.get("/{item_id}/restore")
@require_profile_complete
async def restore_state(
    item_id: str,
    current_lawyer: dict = Depends(get_current_lawyer)
):
    """
    Restore past state from history item.
    
    Returns full state data without mutating current unsaved drafts.
    Frontend should handle state restoration.
    """
    lawyer_id = current_lawyer["lawyer_id"]
    
    try:
        state = history_service.restore_state(
            lawyer_id=lawyer_id,
            item_id=item_id
        )
        
        # Audit restore action
        audit_store.log(
            ActionType.HISTORY_RESTORE,
            lawyer_id=lawyer_id,
            status="success",
            metadata={
                "item_id": item_id,
                "item_type": state.get("type"),
                "scope": state.get("scope")
            }
        )
        
        return state
    
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )

