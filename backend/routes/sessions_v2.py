"""
Session Management Routes - Sprint 2
Session revocation on logout, client cache purge
"""
import logging
from fastapi import APIRouter, HTTPException, status, Depends

from middleware.tenant_guard import get_current_lawyer
from services.security_compliance import security_compliance
from services.audit import audit_store, ActionType, get_correlation_id

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/sessions", tags=["Sessions"])


@router.post("/logout")
async def logout(
    current_lawyer: dict = Depends(get_current_lawyer)
):
    """
    Logout endpoint:
    - Revokes session
    - Purges client cache
    - Blocks re-entry without login
    """
    lawyer_id = current_lawyer["lawyer_id"]
    session_id = current_lawyer.get("session_id")  # Would be from token
    
    if session_id:
        security_compliance.revoke_session(session_id, lawyer_id)
    
    # Purge client cache
    security_compliance.purge_client_cache(lawyer_id)
    
    # Audit
    audit_store.log(
        ActionType.LOGOUT,
        lawyer_id=lawyer_id,
        correlation_id=get_correlation_id(),
        status="success",
        metadata={"session_id": session_id}
    )
    
    return {
        "status": "logged_out",
        "message": "Session revoked. Please login again to continue."
    }


@router.get("/validate")
async def validate_session(
    current_lawyer: dict = Depends(get_current_lawyer)
):
    """Validate session is not revoked."""
    session_id = current_lawyer.get("session_id")
    
    if session_id and security_compliance.is_session_revoked(session_id):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session revoked. Please login again."
        )
    
    return {
        "status": "active",
        "lawyer_id": current_lawyer["lawyer_id"]
    }

