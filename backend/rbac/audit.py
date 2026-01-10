"""
Audit Trail System
Immutable append-only audit log with role-specific visibility

Visibility Layers:
- OWNER: Full details of their own resources
- SYSTEM_ADMIN: Anonymized technical details (user IDs hashed)
- HEAD: k-anonymized aggregates only (k >= 5)
"""
import logging
import hashlib
import uuid
from datetime import datetime
from typing import Dict, Any, Optional, List
from pydantic import BaseModel

from rbac.models import Role, AuditEvent
from rbac.permissions import K_ANONYMITY_THRESHOLD, PII_FIELDS

logger = logging.getLogger(__name__)


class AuditEventType:
    """Standard audit event types."""
    # User actions
    LOGIN = "user:login"
    LOGOUT = "user:logout"
    PROFILE_UPDATE = "user:profile_update"

    # Research actions
    RESEARCH_CREATE = "research:create"
    RESEARCH_VIEW = "research:view"

    # Case discussion actions
    CASE_DISCUSSION_CREATE = "case_discussion:create"
    CASE_DISCUSSION_VIEW = "case_discussion:view"

    # Opinion actions
    OPINION_CREATE = "opinion:create"
    OPINION_VIEW = "opinion:view"
    OPINION_EXPORT = "opinion:export"

    # Document actions
    DOCUMENT_UPLOAD = "document:upload"
    DOCUMENT_DELETE = "document:delete"
    DOCUMENT_OCR = "document:ocr"

    # Admin actions
    ROLE_CHANGE = "admin:role_change"
    TIER_CHANGE = "admin:tier_change"
    QUOTA_RESET = "admin:quota_reset"
    SYSTEM_CONFIG = "admin:system_config"


def hash_user_id(user_id: str) -> str:
    """Generate one-way hash of user ID for admin views."""
    return hashlib.sha256(user_id.encode()).hexdigest()[:16]


class AuditLogger:
    """Service for creating and querying audit logs."""

    @staticmethod
    async def log(
        event_type: str,
        actor_id: str,
        actor_email: Optional[str] = None,
        actor_role: str = "LAWYER_FREE",
        target_resource: str = "",
        target_id: Optional[str] = None,
        target_owner_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Create an immutable audit log entry.

        Returns:
            event_id of the created log entry
        """
        from db import get_client

        event_id = f"evt_{uuid.uuid4().hex[:12]}"

        record = {
            "event_id": event_id,
            "timestamp": datetime.utcnow(),
            "event_type": event_type,
            "actor_id": actor_id,
            "actor_id_hash": hash_user_id(actor_id),
            "actor_email": actor_email,
            "actor_role": actor_role,
            "target_resource": target_resource,
            "target_id": target_id,
            "target_owner_id": target_owner_id or actor_id,
            "ip_address": ip_address,
            "metadata": metadata or {},
        }

        try:
            client = get_client()
            db = client.legalindia
            collection = db.audit_logs

            await collection.insert_one(record)
            logger.debug(f"Audit log created: {event_id} - {event_type}")

        except Exception as e:
            logger.error(f"Failed to create audit log: {e}")

        return event_id

    @staticmethod
    def _apply_visibility(
        record: Dict[str, Any],
        viewer_role: Role,
        viewer_id: str
    ) -> Optional[Dict[str, Any]]:
        """Apply visibility rules to an audit record based on viewer role."""

        # Convert MongoDB _id to string if present
        if "_id" in record:
            record["_id"] = str(record["_id"])

        target_owner_id = record.get("target_owner_id")

        # OWNER visibility: Full access to their own records
        if viewer_role in {Role.LAWYER_FREE, Role.LAWYER_PREMIUM}:
            if target_owner_id == viewer_id:
                return record
            else:
                return None  # Cannot see other users' audit logs

        # SYSTEM_ADMIN visibility: Anonymized technical details
        if viewer_role == Role.SYSTEM_ADMIN:
            return {
                "event_id": record.get("event_id"),
                "timestamp": record.get("timestamp"),
                "event_type": record.get("event_type"),
                "actor_id_hash": record.get("actor_id_hash"),
                "target_resource": record.get("target_resource"),
                "ip_address": record.get("ip_address"),
                "metadata": {
                    k: v for k, v in record.get("metadata", {}).items()
                    if k not in PII_FIELDS
                }
            }

        # HEAD visibility: Only aggregates (handled by aggregate queries)
        if viewer_role == Role.HEAD:
            return None  # HEAD should use aggregate endpoints

        return None

    @staticmethod
    async def query(
        viewer_role: Role,
        viewer_id: str,
        event_type: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Query audit logs with role-based visibility.

        - Lawyers: Only their own logs
        - SYSTEM_ADMIN: All logs, anonymized
        - HEAD: Should use aggregate_stats instead
        """
        from db import get_client

        client = get_client()
        db = client.legalindia
        collection = db.audit_logs

        # Build query based on role
        query = {}

        if viewer_role in {Role.LAWYER_FREE, Role.LAWYER_PREMIUM}:
            # Lawyers can only see their own logs
            query["target_owner_id"] = viewer_id

        if event_type:
            query["event_type"] = event_type

        if start_date:
            query.setdefault("timestamp", {})["$gte"] = start_date

        if end_date:
            query.setdefault("timestamp", {})["$lte"] = end_date

        cursor = collection.find(query).sort("timestamp", -1).skip(offset).limit(limit)
        records = await cursor.to_list(length=limit)

        # Apply visibility filter
        visible_records = []
        for record in records:
            visible = AuditLogger._apply_visibility(record, viewer_role, viewer_id)
            if visible:
                visible_records.append(visible)

        return visible_records

    @staticmethod
    async def aggregate_stats(
        viewer_role: Role,
        group_by: str = "event_type",
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        """
        Get k-anonymized aggregate statistics.
        Only available for HEAD role.

        Returns aggregates where group size >= K_ANONYMITY_THRESHOLD.
        """
        if viewer_role != Role.HEAD:
            return []  # Only HEAD can see aggregates

        from db import get_client

        client = get_client()
        db = client.legalindia
        collection = db.audit_logs

        # Build match stage
        match_stage = {}
        if start_date:
            match_stage.setdefault("timestamp", {})["$gte"] = start_date
        if end_date:
            match_stage.setdefault("timestamp", {})["$lte"] = end_date

        # Allowed group dimensions for HEAD
        allowed_dimensions = {
            "event_type", "target_resource", "actor_role",
            "day", "month", "year"
        }

        if group_by not in allowed_dimensions:
            group_by = "event_type"

        # Build group key
        if group_by in {"day", "month", "year"}:
            group_key = {
                "day": {"$dateToString": {"format": "%Y-%m-%d", "date": "$timestamp"}},
                "month": {"$dateToString": {"format": "%Y-%m", "date": "$timestamp"}},
                "year": {"$dateToString": {"format": "%Y", "date": "$timestamp"}},
            }[group_by]
        else:
            group_key = f"${group_by}"

        pipeline = [
            {"$match": match_stage} if match_stage else {"$match": {}},
            {
                "$group": {
                    "_id": group_key,
                    "count": {"$sum": 1},
                }
            },
            # k-anonymity filter
            {"$match": {"count": {"$gte": K_ANONYMITY_THRESHOLD}}},
            {"$sort": {"count": -1}},
        ]

        cursor = collection.aggregate(pipeline)
        results = await cursor.to_list(length=100)

        return [
            {group_by: r["_id"], "count": r["count"]}
            for r in results
        ]

    @staticmethod
    async def get_user_activity_summary(
        user_id: str,
        viewer_role: Role,
        viewer_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get activity summary for a specific user.
        Only available for the user themselves.
        """
        # Only allow users to see their own activity
        if viewer_role in {Role.LAWYER_FREE, Role.LAWYER_PREMIUM}:
            if user_id != viewer_id:
                return None
        else:
            return None  # Admins cannot see individual user activity

        from db import get_client

        client = get_client()
        db = client.legalindia
        collection = db.audit_logs

        # Get counts by event type
        pipeline = [
            {"$match": {"target_owner_id": user_id}},
            {
                "$group": {
                    "_id": "$event_type",
                    "count": {"$sum": 1},
                    "last_at": {"$max": "$timestamp"}
                }
            },
            {"$sort": {"count": -1}}
        ]

        cursor = collection.aggregate(pipeline)
        results = await cursor.to_list(length=100)

        return {
            "user_id": user_id,
            "activity_by_type": {
                r["_id"]: {"count": r["count"], "last_at": r["last_at"]}
                for r in results
            },
            "total_events": sum(r["count"] for r in results)
        }
