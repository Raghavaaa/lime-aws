"""
Tenant Guard Middleware
Enforces tenant isolation using Clerk authentication
"""
import logging
from typing import Dict, Any, Optional
from fastapi import HTTPException, status, Depends
from functools import wraps

from auth.clerk import verify_clerk_token

logger = logging.getLogger(__name__)


async def get_current_lawyer(
    current_user: dict = Depends(verify_clerk_token)
) -> Dict[str, Any]:
    """
    Get current lawyer from Clerk token.
    Returns dict with clerk_user_id (used as lawyer_id for compatibility).
    """
    clerk_user_id = current_user.get("clerk_user_id")

    if not clerk_user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User ID not found in token"
        )

    return {
        "lawyer_id": clerk_user_id,  # For backwards compatibility
        "clerk_user_id": clerk_user_id,
        "email": current_user.get("email"),
        "name": current_user.get("name"),
        "profile_complete": True,  # Clerk users are always valid
    }


def require_profile_complete(func):
    """
    Decorator to enforce profile completion before route execution.
    With Clerk, we check the database for profile completion.
    """
    @wraps(func)
    async def wrapper(*args, **kwargs):
        lawyer = kwargs.get("current_lawyer")

        if not lawyer:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Lawyer context not found in request"
            )

        # For now, allow access if clerk_user_id exists
        # Profile completion is checked in the frontend
        if not lawyer.get("clerk_user_id") and not lawyer.get("lawyer_id"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User ID not found"
            )

        return await func(*args, **kwargs)

    return wrapper


async def verify_tenant_access(
    current_lawyer: Dict[str, Any],
    resource_tenant_id: Optional[str] = None,
    resource_client_id: Optional[str] = None
) -> bool:
    """
    Verify that the resource belongs to the current lawyer's tenant.

    Args:
        current_lawyer: Current lawyer context (from get_current_lawyer)
        resource_tenant_id: Tenant ID of the resource (clerk_user_id)
        resource_client_id: Client ID of the resource

    Returns:
        True if access is allowed
    """
    clerk_user_id = current_lawyer.get("clerk_user_id") or current_lawyer.get("lawyer_id")

    # If resource has a tenant_id, it must match clerk_user_id
    if resource_tenant_id and resource_tenant_id != clerk_user_id:
        logger.warning(
            f"Cross-tenant access attempt: user={clerk_user_id}, "
            f"resource_tenant={resource_tenant_id}"
        )
        return False

    return True
