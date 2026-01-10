"""
RBAC API Routes
Endpoints for role management, quota checking, and audit logs
"""
import logging
from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel

from rbac.models import Role, Tier, Permission
from rbac.decorators import (
    get_current_user_with_role,
    get_current_lawyer,
    get_current_admin,
    require_role,
)
from rbac.quotas import QuotaService, ActionType
from rbac.quota_middleware import get_user_quota_status
from rbac.audit import AuditLogger, AuditEventType

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/rbac", tags=["RBAC"])


# Response models
class UserRoleResponse(BaseModel):
    clerk_user_id: str
    email: str
    role: str
    tier: str
    permissions: List[str]


class QuotaStatusResponse(BaseModel):
    tier: str
    period: str
    resets_at: str
    usage: dict


class AuditLogResponse(BaseModel):
    event_id: str
    timestamp: datetime
    event_type: str
    target_resource: str


# User endpoints
@router.get("/me", response_model=UserRoleResponse)
async def get_my_role(
    current_user: dict = Depends(get_current_user_with_role)
):
    """Get current user's role and permissions."""
    return UserRoleResponse(
        clerk_user_id=current_user.get("clerk_user_id"),
        email=current_user.get("email", ""),
        role=current_user.get("role", "LAWYER_FREE"),
        tier=current_user.get("tier", "FREE"),
        permissions=current_user.get("permissions", [])
    )


@router.get("/quota", response_model=QuotaStatusResponse)
async def get_my_quota(
    current_user: dict = Depends(get_current_lawyer)
):
    """Get current user's quota status across all action types."""
    clerk_user_id = current_user.get("clerk_user_id")
    tier_str = current_user.get("tier", "FREE")

    try:
        tier = Tier(tier_str)
    except ValueError:
        tier = Tier.FREE

    quota_status = await get_user_quota_status(clerk_user_id, tier)

    return QuotaStatusResponse(
        tier=quota_status["tier"],
        period=quota_status["period"],
        resets_at=quota_status["resets_at"],
        usage=quota_status["usage"]
    )


@router.get("/quota/{action_type}")
async def get_quota_for_action(
    action_type: str,
    current_user: dict = Depends(get_current_lawyer)
):
    """Get quota status for a specific action type."""
    clerk_user_id = current_user.get("clerk_user_id")
    tier_str = current_user.get("tier", "FREE")

    try:
        tier = Tier(tier_str)
        action = ActionType(action_type)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid action type")

    result = await QuotaService.check_quota(clerk_user_id, action, tier)

    return {
        "action_type": action_type,
        "allowed": result.allowed,
        "current": result.current,
        "limit": result.limit,
        "remaining": result.remaining,
        "upgrade_prompt": result.upgrade_prompt
    }


@router.get("/audit/me")
async def get_my_audit_logs(
    event_type: Optional[str] = Query(None),
    limit: int = Query(50, le=100),
    offset: int = Query(0),
    current_user: dict = Depends(get_current_lawyer)
):
    """Get current user's own audit logs."""
    clerk_user_id = current_user.get("clerk_user_id")
    role_str = current_user.get("role", "LAWYER_FREE")

    try:
        role = Role(role_str)
    except ValueError:
        role = Role.LAWYER_FREE

    logs = await AuditLogger.query(
        viewer_role=role,
        viewer_id=clerk_user_id,
        event_type=event_type,
        limit=limit,
        offset=offset
    )

    return {
        "logs": logs,
        "count": len(logs),
        "limit": limit,
        "offset": offset
    }


@router.get("/audit/me/summary")
async def get_my_activity_summary(
    current_user: dict = Depends(get_current_lawyer)
):
    """Get current user's activity summary."""
    clerk_user_id = current_user.get("clerk_user_id")
    role_str = current_user.get("role", "LAWYER_FREE")

    try:
        role = Role(role_str)
    except ValueError:
        role = Role.LAWYER_FREE

    summary = await AuditLogger.get_user_activity_summary(
        user_id=clerk_user_id,
        viewer_role=role,
        viewer_id=clerk_user_id
    )

    if not summary:
        return {"activity_by_type": {}, "total_events": 0}

    return summary


# Permission checking endpoint
@router.get("/check-permission/{permission}")
async def check_permission(
    permission: str,
    current_user: dict = Depends(get_current_user_with_role)
):
    """Check if current user has a specific permission."""
    user_permissions = set(current_user.get("permissions", []))

    return {
        "permission": permission,
        "has_permission": permission in user_permissions,
        "user_role": current_user.get("role"),
        "user_tier": current_user.get("tier")
    }


# Tier upgrade info
@router.get("/tiers")
async def get_tier_info():
    """Get information about available tiers and pricing."""
    from rbac.quotas import QUOTA_MATRIX, TIER_PRICING

    tiers = {}
    for tier in Tier:
        quotas = QUOTA_MATRIX.get(tier, {})
        tiers[tier.value] = {
            "price_per_month": TIER_PRICING.get(tier, 0),
            "quotas": {
                action.value: quota
                for action, quota in quotas.items()
            }
        }

    return {"tiers": tiers}
