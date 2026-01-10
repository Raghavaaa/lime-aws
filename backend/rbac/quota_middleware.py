"""
Quota Enforcement Middleware
Decorator-based quota checking for FastAPI routes

Usage:
    @router.post("/research")
    @enforce_quota(ActionType.RESEARCH)
    async def create_research(current_user: dict = Depends(get_current_user_with_role)):
        ...
"""
import logging
from functools import wraps
from typing import Callable, Optional
from fastapi import HTTPException, status

from rbac.models import Tier
from rbac.quotas import ActionType, QuotaService

logger = logging.getLogger(__name__)


class QuotaExceededError(HTTPException):
    """Exception raised when quota is exceeded."""
    def __init__(self, quota_result):
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "error": "quota_exceeded",
                "message": quota_result.reason or "Usage limit exceeded",
                "current": quota_result.current,
                "limit": quota_result.limit,
                "upgrade_prompt": quota_result.upgrade_prompt,
            }
        )


def enforce_quota(action_type: ActionType, amount: int = 1):
    """
    Decorator to enforce quota limits on a route.

    Usage:
        @enforce_quota(ActionType.RESEARCH)
        async def my_route(current_user: dict = Depends(get_current_user_with_role)):
            ...

    The decorator will:
    1. Check if user is within quota
    2. Increment usage counter
    3. Raise QuotaExceededError if over limit
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            current_user = kwargs.get("current_user")

            if not current_user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="User context not found"
                )

            clerk_user_id = current_user.get("clerk_user_id")
            tier_str = current_user.get("tier", "FREE")

            try:
                tier = Tier(tier_str)
            except ValueError:
                tier = Tier.FREE

            # Get matter_id from kwargs if available (for per-matter limits)
            matter_id = kwargs.get("matter_id") or kwargs.get("property_id")

            # Check and increment quota
            result = await QuotaService.increment_usage(
                clerk_user_id=clerk_user_id,
                action_type=action_type,
                tier=tier,
                amount=amount,
                matter_id=matter_id
            )

            if not result.allowed:
                logger.info(
                    f"Quota exceeded: user={clerk_user_id}, action={action_type.value}, "
                    f"current={result.current}, limit={result.limit}"
                )
                raise QuotaExceededError(result)

            # Add quota info to response headers (optional)
            # The route can access this via current_user if needed
            current_user["_quota_remaining"] = result.remaining
            current_user["_quota_limit"] = result.limit

            return await func(*args, **kwargs)

        return wrapper

    return decorator


def check_quota_only(action_type: ActionType):
    """
    Decorator to check quota without incrementing.
    Use this for routes that need to verify quota before processing.

    Usage:
        @check_quota_only(ActionType.RESEARCH)
        async def preview_research(current_user: dict = Depends(get_current_user_with_role)):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            current_user = kwargs.get("current_user")

            if not current_user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="User context not found"
                )

            clerk_user_id = current_user.get("clerk_user_id")
            tier_str = current_user.get("tier", "FREE")

            try:
                tier = Tier(tier_str)
            except ValueError:
                tier = Tier.FREE

            matter_id = kwargs.get("matter_id") or kwargs.get("property_id")

            result = await QuotaService.check_quota(
                clerk_user_id=clerk_user_id,
                action_type=action_type,
                tier=tier,
                matter_id=matter_id
            )

            if not result.allowed:
                raise QuotaExceededError(result)

            current_user["_quota_remaining"] = result.remaining
            current_user["_quota_limit"] = result.limit

            return await func(*args, **kwargs)

        return wrapper

    return decorator


async def get_user_quota_status(
    clerk_user_id: str,
    tier: Tier,
    action_types: Optional[list] = None
) -> dict:
    """
    Get quota status for a user across multiple action types.

    Returns:
        {
            "tier": "FREE",
            "period": "2026-01",
            "resets_at": "2026-02-01T00:00:00Z",
            "quotas": {
                "research": {"current": 5, "limit": 25, "remaining": 20},
                "case_discussion": {"current": 1, "limit": 2, "remaining": 1},
                ...
            }
        }
    """
    return await QuotaService.get_all_usage(clerk_user_id, tier)
