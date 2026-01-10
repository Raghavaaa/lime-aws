"""
Admin Routes for HEAD and SYSTEM_ADMIN
Implements strict data isolation - admins cannot see individual user data

HEAD: Business intelligence, k-anonymized aggregates, pricing control
SYSTEM_ADMIN: Infrastructure monitoring, system metrics, no PII
"""
import logging
import os
from datetime import datetime, timedelta
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel

from rbac.models import Role, Tier
from rbac.decorators import (
    get_current_user_with_role,
    get_current_admin,
    require_role,
)
from rbac.audit import AuditLogger
from rbac.permissions import K_ANONYMITY_THRESHOLD

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/rbac", tags=["Admin RBAC"])


# Response models
class AggregateStatsResponse(BaseModel):
    dimension: str
    data: list
    k_anonymity_threshold: int
    generated_at: datetime


class SystemHealthResponse(BaseModel):
    status: str
    mongodb: dict
    redis: Optional[dict] = None
    uptime_seconds: int


class UserCountsResponse(BaseModel):
    total_users: int
    by_role: dict
    by_tier: dict
    k_anonymity_met: bool


# HEAD Admin Routes (Business Intelligence)
@router.get("/stats/users")
@require_role(Role.HEAD)
async def get_user_stats(
    current_user: dict = Depends(get_current_admin)
):
    """
    Get k-anonymized user statistics.
    Returns counts only, no individual user data.
    """
    from db import get_client

    client = get_client()
    db = client.legalindia
    collection = db.lawyers

    # Count by role
    role_pipeline = [
        {"$group": {"_id": "$role", "count": {"$sum": 1}}},
        {"$match": {"count": {"$gte": K_ANONYMITY_THRESHOLD}}},
    ]
    role_counts = await collection.aggregate(role_pipeline).to_list(length=10)

    # Count by tier
    tier_pipeline = [
        {"$group": {"_id": "$tier", "count": {"$sum": 1}}},
        {"$match": {"count": {"$gte": K_ANONYMITY_THRESHOLD}}},
    ]
    tier_counts = await collection.aggregate(tier_pipeline).to_list(length=10)

    # Total count
    total = await collection.count_documents({})

    return UserCountsResponse(
        total_users=total,
        by_role={r["_id"]: r["count"] for r in role_counts if r["_id"]},
        by_tier={t["_id"]: t["count"] for t in tier_counts if t["_id"]},
        k_anonymity_met=True
    )


@router.get("/stats/usage")
@require_role(Role.HEAD)
async def get_usage_stats(
    period: Optional[str] = Query(None, description="YYYY-MM format"),
    current_user: dict = Depends(get_current_admin)
):
    """
    Get k-anonymized usage statistics.
    Shows aggregate usage patterns, not individual user data.
    """
    from db import get_client
    from rbac.quotas import get_current_period

    client = get_client()
    db = client.legalindia
    collection = db.usage_metrics

    if not period:
        period = get_current_period()

    # Aggregate by action type
    pipeline = [
        {"$match": {"period": period}},
        {
            "$group": {
                "_id": "$action_type",
                "total_usage": {"$sum": "$count"},
                "user_count": {"$sum": 1},
                "avg_per_user": {"$avg": "$count"},
            }
        },
        {"$match": {"user_count": {"$gte": K_ANONYMITY_THRESHOLD}}},
    ]

    results = await collection.aggregate(pipeline).to_list(length=20)

    return AggregateStatsResponse(
        dimension="action_type",
        data=[
            {
                "action_type": r["_id"],
                "total_usage": r["total_usage"],
                "user_count": r["user_count"],
                "avg_per_user": round(r["avg_per_user"], 2)
            }
            for r in results
        ],
        k_anonymity_threshold=K_ANONYMITY_THRESHOLD,
        generated_at=datetime.utcnow()
    )


@router.get("/stats/activity")
@require_role(Role.HEAD)
async def get_activity_stats(
    group_by: str = Query("event_type", enum=["event_type", "day", "month"]),
    days: int = Query(30, le=90),
    current_user: dict = Depends(get_current_admin)
):
    """
    Get k-anonymized activity statistics from audit logs.
    """
    start_date = datetime.utcnow() - timedelta(days=days)

    role_str = current_user.get("role", "HEAD")
    try:
        role = Role(role_str)
    except ValueError:
        role = Role.HEAD

    stats = await AuditLogger.aggregate_stats(
        viewer_role=role,
        group_by=group_by,
        start_date=start_date
    )

    return AggregateStatsResponse(
        dimension=group_by,
        data=stats,
        k_anonymity_threshold=K_ANONYMITY_THRESHOLD,
        generated_at=datetime.utcnow()
    )


@router.get("/pricing")
@require_role(Role.HEAD)
async def get_pricing_info(
    current_user: dict = Depends(get_current_admin)
):
    """Get current pricing configuration."""
    from rbac.quotas import TIER_PRICING, QUOTA_MATRIX

    return {
        "pricing": {
            tier.value: {
                "price_per_month": TIER_PRICING.get(tier, 0),
                "quotas": {
                    action.value: quota
                    for action, quota in QUOTA_MATRIX.get(tier, {}).items()
                }
            }
            for tier in Tier
        },
        "currency": "INR",
        "billing_cycle": "monthly"
    }


# SYSTEM_ADMIN Routes (Infrastructure)
@router.get("/system/health")
@require_role(Role.SYSTEM_ADMIN, Role.HEAD)
async def get_system_health(
    current_user: dict = Depends(get_current_admin)
):
    """Get system health status."""
    from db import health_check as mongo_health_check
    import time

    start_time = os.environ.get("START_TIME", str(time.time()))

    try:
        uptime = int(time.time() - float(start_time))
    except:
        uptime = 0

    mongodb_status = await mongo_health_check()

    # Try Redis health check
    redis_status = None
    try:
        import redis
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
        r = redis.from_url(redis_url)
        r.ping()
        redis_status = {"status": "healthy"}
    except Exception as e:
        redis_status = {"status": "unhealthy", "error": str(e)}

    return SystemHealthResponse(
        status="healthy" if mongodb_status.get("status") == "healthy" else "degraded",
        mongodb=mongodb_status,
        redis=redis_status,
        uptime_seconds=uptime
    )


@router.get("/system/metrics")
@require_role(Role.SYSTEM_ADMIN)
async def get_system_metrics(
    current_user: dict = Depends(get_current_admin)
):
    """Get system metrics (anonymized)."""
    from db import get_client

    client = get_client()
    db = client.legalindia

    # Collection stats (no user data)
    collections = ["lawyers", "history", "uploads", "property_opinions", "research"]
    stats = {}

    for coll_name in collections:
        try:
            count = await db[coll_name].count_documents({})
            stats[coll_name] = {"document_count": count}
        except:
            stats[coll_name] = {"document_count": 0}

    return {
        "collections": stats,
        "generated_at": datetime.utcnow().isoformat()
    }


@router.get("/system/audit")
@require_role(Role.SYSTEM_ADMIN)
async def get_system_audit_logs(
    event_type: Optional[str] = Query(None),
    limit: int = Query(50, le=100),
    offset: int = Query(0),
    current_user: dict = Depends(get_current_admin)
):
    """
    Get system audit logs (anonymized).
    User IDs are shown as hashes, no PII visible.
    """
    clerk_user_id = current_user.get("clerk_user_id")

    logs = await AuditLogger.query(
        viewer_role=Role.SYSTEM_ADMIN,
        viewer_id=clerk_user_id,
        event_type=event_type,
        limit=limit,
        offset=offset
    )

    return {
        "logs": logs,
        "count": len(logs),
        "note": "User IDs are hashed for privacy. No PII is exposed."
    }


# Role management (HEAD only)
@router.post("/users/{clerk_user_id}/role")
@require_role(Role.HEAD)
async def update_user_role(
    clerk_user_id: str,
    new_role: str = Query(..., enum=["LAWYER_FREE", "LAWYER_PREMIUM", "SYSTEM_ADMIN"]),
    current_user: dict = Depends(get_current_admin)
):
    """
    Update a user's role.
    Note: HEAD cannot assign HEAD role to others.
    """
    from db import get_client

    # Validate role
    try:
        role = Role(new_role)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid role")

    # HEAD cannot assign HEAD role
    if role == Role.HEAD:
        raise HTTPException(
            status_code=403,
            detail="Cannot assign HEAD role through API"
        )

    client = get_client()
    db = client.legalindia
    collection = db.lawyers

    # Update role
    result = await collection.update_one(
        {"clerk_user_id": clerk_user_id},
        {
            "$set": {
                "role": new_role,
                "tier": "PREMIUM" if role == Role.LAWYER_PREMIUM else "FREE",
                "updated_at": datetime.utcnow()
            }
        }
    )

    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")

    # Log the role change
    await AuditLogger.log(
        event_type="admin:role_change",
        actor_id=current_user.get("clerk_user_id"),
        actor_email=current_user.get("email"),
        actor_role=current_user.get("role"),
        target_resource="user",
        target_id=clerk_user_id,
        metadata={"new_role": new_role}
    )

    return {
        "success": True,
        "user_id_hash": AuditLogger._apply_visibility(
            {"actor_id": clerk_user_id}, Role.HEAD, ""
        ),
        "new_role": new_role
    }
