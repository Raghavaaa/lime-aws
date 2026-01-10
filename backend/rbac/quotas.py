"""
Usage Quota System
Enforces tier-based usage limits with isolated counters

Quota Definitions:
FREE:    25 research/mo, 2 case_discussion/mo, 2 opinions/mo, 50 pages/matter
PREMIUM: 500 research/mo, 10 case_discussion/mo, unlimited opinions, 200 pages/matter

Price: FREE = 0, PREMIUM = 2000/month
"""
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, Optional
from enum import Enum
from pydantic import BaseModel

from rbac.models import Tier

logger = logging.getLogger(__name__)


class ActionType(str, Enum):
    """Types of actions that are quota-limited."""
    RESEARCH = "research"
    CASE_DISCUSSION = "case_discussion"
    OPINION_GENERATION = "opinion_generation"
    DOCUMENT_UPLOAD_PAGES = "document_upload_pages"


# Quota limits by tier
QUOTA_MATRIX: Dict[Tier, Dict[ActionType, Dict[str, Any]]] = {
    Tier.FREE: {
        ActionType.RESEARCH: {"limit": 25, "period": "monthly"},
        ActionType.CASE_DISCUSSION: {"limit": 2, "period": "monthly"},
        ActionType.OPINION_GENERATION: {"limit": 2, "period": "monthly"},
        ActionType.DOCUMENT_UPLOAD_PAGES: {"limit": 50, "period": "per_matter"},
    },
    Tier.PREMIUM: {
        ActionType.RESEARCH: {"limit": 500, "period": "monthly"},
        ActionType.CASE_DISCUSSION: {"limit": 10, "period": "monthly"},
        ActionType.OPINION_GENERATION: {"limit": -1, "period": "monthly"},  # -1 = unlimited
        ActionType.DOCUMENT_UPLOAD_PAGES: {"limit": 200, "period": "per_matter"},
    },
}

# Pricing
TIER_PRICING = {
    Tier.FREE: 0,
    Tier.PREMIUM: 2000,  # in month
}


class QuotaResult(BaseModel):
    """Result of a quota check/enforcement."""
    allowed: bool
    current: int
    limit: int
    remaining: int
    reason: Optional[str] = None
    upgrade_prompt: Optional[Dict[str, Any]] = None


def get_quota_for_tier(tier: Tier, action_type: ActionType) -> Dict[str, Any]:
    """Get quota definition for a tier and action type."""
    tier_quotas = QUOTA_MATRIX.get(tier, QUOTA_MATRIX[Tier.FREE])
    return tier_quotas.get(action_type, {"limit": 0, "period": "monthly"})


def get_current_period() -> str:
    """Get current billing period in YYYY-MM format."""
    return datetime.utcnow().strftime("%Y-%m")


def get_period_end() -> datetime:
    """Get end of current billing period."""
    now = datetime.utcnow()
    # First day of next month
    if now.month == 12:
        next_month = datetime(now.year + 1, 1, 1)
    else:
        next_month = datetime(now.year, now.month + 1, 1)
    return next_month


class QuotaService:
    """Service for managing usage quotas."""

    @staticmethod
    async def get_usage(
        clerk_user_id: str,
        action_type: ActionType,
        period: Optional[str] = None,
        matter_id: Optional[str] = None
    ) -> int:
        """Get current usage count for a user and action type."""
        from db import get_client

        client = get_client()
        db = client.legalindia
        collection = db.usage_metrics

        if period is None:
            period = get_current_period()

        query = {
            "clerk_user_id": clerk_user_id,
            "action_type": action_type.value,
            "period": period,
        }

        if matter_id:
            query["matter_id"] = matter_id

        doc = await collection.find_one(query)
        return doc.get("count", 0) if doc else 0

    @staticmethod
    async def check_quota(
        clerk_user_id: str,
        action_type: ActionType,
        tier: Tier,
        matter_id: Optional[str] = None
    ) -> QuotaResult:
        """Check if action is within quota limits."""
        quota = get_quota_for_tier(tier, action_type)
        limit = quota["limit"]

        # Unlimited
        if limit == -1:
            return QuotaResult(
                allowed=True,
                current=0,
                limit=-1,
                remaining=-1
            )

        # Get current usage
        period = get_current_period() if quota["period"] == "monthly" else matter_id
        current = await QuotaService.get_usage(
            clerk_user_id, action_type, period, matter_id
        )

        if current >= limit:
            return QuotaResult(
                allowed=False,
                current=current,
                limit=limit,
                remaining=0,
                reason="quota_exceeded",
                upgrade_prompt={
                    "message": f"You've reached your {action_type.value} limit for this {quota['period']} period",
                    "current_tier": tier.value,
                    "upgrade_tier": Tier.PREMIUM.value,
                    "upgrade_price": TIER_PRICING[Tier.PREMIUM],
                    "upgrade_url": "/pricing"
                }
            )

        return QuotaResult(
            allowed=True,
            current=current,
            limit=limit,
            remaining=limit - current
        )

    @staticmethod
    async def increment_usage(
        clerk_user_id: str,
        action_type: ActionType,
        tier: Tier,
        amount: int = 1,
        matter_id: Optional[str] = None
    ) -> QuotaResult:
        """
        Atomically increment usage counter.
        Returns updated quota status.
        """
        from db import get_client

        # First check quota
        check_result = await QuotaService.check_quota(
            clerk_user_id, action_type, tier, matter_id
        )

        if not check_result.allowed:
            return check_result

        quota = get_quota_for_tier(tier, action_type)
        period = get_current_period() if quota["period"] == "monthly" else matter_id

        client = get_client()
        db = client.legalindia
        collection = db.usage_metrics

        # Atomic increment with upsert
        query = {
            "clerk_user_id": clerk_user_id,
            "action_type": action_type.value,
            "period": period,
        }
        if matter_id:
            query["matter_id"] = matter_id

        result = await collection.find_one_and_update(
            query,
            {
                "$inc": {"count": amount},
                "$set": {
                    "last_updated": datetime.utcnow(),
                    "limit": quota["limit"],
                    "tier": tier.value,
                },
                "$setOnInsert": {
                    "created_at": datetime.utcnow(),
                    "expires_at": get_period_end() if quota["period"] == "monthly" else None,
                }
            },
            upsert=True,
            return_document=True
        )

        new_count = result.get("count", amount) if result else amount
        limit = quota["limit"]

        return QuotaResult(
            allowed=True,
            current=new_count,
            limit=limit,
            remaining=limit - new_count if limit != -1 else -1
        )

    @staticmethod
    async def get_all_usage(clerk_user_id: str, tier: Tier) -> Dict[str, Any]:
        """Get all usage metrics for a user."""
        period = get_current_period()
        usage = {}

        for action_type in ActionType:
            quota = get_quota_for_tier(tier, action_type)
            current = await QuotaService.get_usage(clerk_user_id, action_type, period)

            usage[action_type.value] = {
                "current": current,
                "limit": quota["limit"],
                "remaining": quota["limit"] - current if quota["limit"] != -1 else -1,
                "period": quota["period"],
                "unlimited": quota["limit"] == -1,
            }

        return {
            "period": period,
            "tier": tier.value,
            "usage": usage,
            "resets_at": get_period_end().isoformat(),
        }

    @staticmethod
    async def reset_usage(clerk_user_id: str, action_type: Optional[ActionType] = None):
        """Reset usage counters (admin only)."""
        from db import get_client

        client = get_client()
        db = client.legalindia
        collection = db.usage_metrics

        period = get_current_period()

        query = {"clerk_user_id": clerk_user_id, "period": period}
        if action_type:
            query["action_type"] = action_type.value

        await collection.update_many(query, {"$set": {"count": 0}})

        logger.info(f"Reset usage for user {clerk_user_id}, action={action_type}")
