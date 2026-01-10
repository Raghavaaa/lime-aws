"""
Data Sovereignty Kill Switch
=============================

Instantly purges ALL tenant data on regulatory demand.
Completes within 5 seconds with full audit trail.

Targets:
- Redis (cache, sessions, rate limits)
- MongoDB (documents, usage, audit)
- MinIO/S3 (files, documents)
- Filesystem (local storage)

Usage:
    from tenant_isolation import DataSovereigntyKillSwitch

    kill_switch = DataSovereigntyKillSwitch(tenant)
    result = await kill_switch.execute_purge(
        reason="GDPR_DELETION_REQUEST",
        requested_by="admin@company.com"
    )
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from enum import Enum
import time

from .tenant_context import TenantContext, get_current_tenant
from .tenant_redis import TenantRedis, get_tenant_redis
from .tenant_storage import TenantStorage, get_tenant_storage

# Try to import motor for MongoDB
try:
    from motor.motor_asyncio import AsyncIOMotorDatabase
    MOTOR_AVAILABLE = True
except ImportError:
    MOTOR_AVAILABLE = False

logger = logging.getLogger(__name__)


class PurgeReason(str, Enum):
    """Reasons for data purge."""
    GDPR_DELETION_REQUEST = "gdpr_deletion_request"
    DPDP_COMPLIANCE = "dpdp_compliance"
    ACCOUNT_CLOSURE = "account_closure"
    REGULATORY_DEMAND = "regulatory_demand"
    SECURITY_INCIDENT = "security_incident"
    COURT_ORDER = "court_order"
    USER_REQUEST = "user_request"


@dataclass
class PurgeResult:
    """Result of a data purge operation."""
    tenant_id: str
    success: bool
    reason: str
    requested_by: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    duration_seconds: float = 0.0

    # Deletion counts
    redis_keys_deleted: int = 0
    mongodb_documents_deleted: int = 0
    files_deleted: int = 0
    minio_objects_deleted: int = 0

    # Errors
    errors: List[str] = field(default_factory=list)

    # Audit
    audit_record_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "tenant_id": self.tenant_id,
            "success": self.success,
            "reason": self.reason,
            "requested_by": self.requested_by,
            "started_at": self.started_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "duration_seconds": self.duration_seconds,
            "redis_keys_deleted": self.redis_keys_deleted,
            "mongodb_documents_deleted": self.mongodb_documents_deleted,
            "files_deleted": self.files_deleted,
            "minio_objects_deleted": self.minio_objects_deleted,
            "errors": self.errors,
            "audit_record_id": self.audit_record_id,
        }


class DataSovereigntyKillSwitch:
    """
    Emergency data purge for regulatory compliance.

    Deletes ALL tenant data from ALL systems within 5 seconds.
    """

    # Maximum time allowed for purge (5 seconds)
    MAX_PURGE_TIME_SECONDS = 5.0

    # MongoDB collections to purge
    MONGODB_COLLECTIONS = [
        "clients",
        "matters",
        "documents",
        "opinions",
        "research_sessions",
        "consultations",
        "llm_usage",
        "audit_logs",
        "uploads",
        "pipelines",
    ]

    def __init__(
        self,
        tenant: TenantContext,
        db: Optional['AsyncIOMotorDatabase'] = None
    ):
        """
        Initialize kill switch.

        Args:
            tenant: Tenant context
            db: MongoDB database instance
        """
        self.tenant = tenant
        self.db = db

    async def execute_purge(
        self,
        reason: PurgeReason,
        requested_by: str,
        dry_run: bool = False
    ) -> PurgeResult:
        """
        Execute complete data purge.

        This deletes ALL data for the tenant from ALL systems.
        Operation must complete within 5 seconds.

        Args:
            reason: Reason for purge
            requested_by: Who requested the purge
            dry_run: If True, simulate without deleting

        Returns:
            PurgeResult with statistics
        """
        start_time = time.time()
        started_at = datetime.utcnow()

        result = PurgeResult(
            tenant_id=self.tenant.clerk_user_id,
            success=False,
            reason=reason.value,
            requested_by=requested_by,
            started_at=started_at,
        )

        # Log purge initiation
        logger.warning(
            f"DATA SOVEREIGNTY PURGE INITIATED | "
            f"tenant={self.tenant.clerk_user_id} reason={reason.value} "
            f"requested_by={requested_by} dry_run={dry_run}"
        )

        try:
            # Run all deletions in parallel with timeout
            redis_task = asyncio.create_task(self._purge_redis(dry_run))
            mongo_task = asyncio.create_task(self._purge_mongodb(dry_run))
            storage_task = asyncio.create_task(self._purge_storage(dry_run))

            # Wait with timeout
            done, pending = await asyncio.wait(
                [redis_task, mongo_task, storage_task],
                timeout=self.MAX_PURGE_TIME_SECONDS
            )

            # Cancel any pending tasks
            for task in pending:
                task.cancel()
                result.errors.append(f"Task timed out: {task.get_name()}")

            # Collect results
            for task in done:
                try:
                    task_result = task.result()
                    if task == redis_task:
                        result.redis_keys_deleted = task_result.get("deleted", 0)
                    elif task == mongo_task:
                        result.mongodb_documents_deleted = task_result.get("deleted", 0)
                    elif task == storage_task:
                        result.files_deleted = task_result.get("files_deleted", 0)
                        result.minio_objects_deleted = task_result.get("minio_deleted", 0)

                    if task_result.get("error"):
                        result.errors.append(task_result["error"])

                except Exception as e:
                    result.errors.append(str(e))

            # Mark success if no critical errors
            result.success = len(result.errors) == 0

        except Exception as e:
            result.errors.append(f"Purge failed: {str(e)}")
            logger.error(f"Data purge failed: {e}")

        # Calculate duration
        result.completed_at = datetime.utcnow()
        result.duration_seconds = time.time() - start_time

        # Create audit record
        result.audit_record_id = await self._create_audit_record(result, dry_run)

        # Final log
        log_msg = (
            f"DATA SOVEREIGNTY PURGE {'COMPLETED' if result.success else 'FAILED'}\n"
            f"  Tenant: {self.tenant.clerk_user_id}\n"
            f"  Duration: {result.duration_seconds:.2f}s\n"
            f"  Redis keys: {result.redis_keys_deleted}\n"
            f"  MongoDB docs: {result.mongodb_documents_deleted}\n"
            f"  Files: {result.files_deleted}\n"
            f"  MinIO objects: {result.minio_objects_deleted}\n"
            f"  Errors: {len(result.errors)}"
        )

        if result.success:
            logger.warning(log_msg)
        else:
            logger.error(log_msg)

        return result

    async def _purge_redis(self, dry_run: bool) -> Dict[str, Any]:
        """Purge all Redis data for tenant."""
        try:
            redis = await get_tenant_redis(self.tenant)

            if dry_run:
                stats = await redis.get_tenant_stats()
                return {"deleted": stats["total_keys"], "dry_run": True}

            deleted = await redis.delete_all_tenant_data()
            return {"deleted": deleted}

        except Exception as e:
            return {"deleted": 0, "error": f"Redis purge failed: {e}"}

    async def _purge_mongodb(self, dry_run: bool) -> Dict[str, Any]:
        """Purge all MongoDB data for tenant."""
        if not self.db:
            return {"deleted": 0, "error": "MongoDB not configured"}

        try:
            total_deleted = 0

            for collection_name in self.MONGODB_COLLECTIONS:
                collection = self.db[collection_name]

                if dry_run:
                    count = await collection.count_documents({
                        "tenant_id": self.tenant.clerk_user_id
                    })
                    total_deleted += count
                else:
                    # Also check for clerk_user_id, user_id, lawyer_id (legacy)
                    result = await collection.delete_many({
                        "$or": [
                            {"tenant_id": self.tenant.clerk_user_id},
                            {"clerk_user_id": self.tenant.clerk_user_id},
                            {"user_id": self.tenant.clerk_user_id},
                            {"lawyer_id": self.tenant.clerk_user_id},
                        ]
                    })
                    total_deleted += result.deleted_count

            return {"deleted": total_deleted, "dry_run": dry_run}

        except Exception as e:
            return {"deleted": 0, "error": f"MongoDB purge failed: {e}"}

    async def _purge_storage(self, dry_run: bool) -> Dict[str, Any]:
        """Purge all storage data for tenant."""
        try:
            storage = await get_tenant_storage(self.tenant)

            if dry_run:
                stats = await storage.get_storage_stats()
                return {
                    "files_deleted": stats["total_files"],
                    "minio_deleted": 0,
                    "dry_run": True
                }

            result = await storage.delete_all_tenant_data()
            return {
                "files_deleted": result["local"]["deleted_files"],
                "minio_deleted": result["minio"]["deleted_objects"]
            }

        except Exception as e:
            return {"files_deleted": 0, "minio_deleted": 0, "error": f"Storage purge failed: {e}"}

    async def _create_audit_record(
        self,
        result: PurgeResult,
        dry_run: bool
    ) -> Optional[str]:
        """Create audit record for purge operation."""
        if not self.db:
            return None

        try:
            audit_collection = self.db["purge_audit"]

            audit_record = {
                "tenant_id": self.tenant.clerk_user_id,
                "operation": "DATA_SOVEREIGNTY_PURGE",
                "dry_run": dry_run,
                "result": result.to_dict(),
                "timestamp": datetime.utcnow(),
            }

            insert_result = await audit_collection.insert_one(audit_record)
            return str(insert_result.inserted_id)

        except Exception as e:
            logger.error(f"Failed to create audit record: {e}")
            return None

    async def verify_purge(self) -> Dict[str, Any]:
        """
        Verify that all tenant data has been purged.

        Returns:
            Verification result with any remaining data
        """
        remaining = {
            "redis": 0,
            "mongodb": 0,
            "storage": 0,
            "verified": True
        }

        try:
            # Check Redis
            redis = await get_tenant_redis(self.tenant)
            stats = await redis.get_tenant_stats()
            remaining["redis"] = stats["total_keys"]

            # Check MongoDB
            if self.db:
                for collection_name in self.MONGODB_COLLECTIONS:
                    collection = self.db[collection_name]
                    count = await collection.count_documents({
                        "$or": [
                            {"tenant_id": self.tenant.clerk_user_id},
                            {"clerk_user_id": self.tenant.clerk_user_id},
                        ]
                    })
                    remaining["mongodb"] += count

            # Check storage
            storage = await get_tenant_storage(self.tenant)
            stats = await storage.get_storage_stats()
            remaining["storage"] = stats["total_files"]

            # Verify
            remaining["verified"] = (
                remaining["redis"] == 0 and
                remaining["mongodb"] == 0 and
                remaining["storage"] == 0
            )

        except Exception as e:
            remaining["error"] = str(e)
            remaining["verified"] = False

        return remaining


async def execute_kill_switch(
    tenant_id: str,
    reason: PurgeReason,
    requested_by: str,
    dry_run: bool = False,
    db: Optional['AsyncIOMotorDatabase'] = None
) -> PurgeResult:
    """
    Execute kill switch for a tenant.

    Convenience function for admin API.

    Args:
        tenant_id: Clerk user ID
        reason: Purge reason
        requested_by: Requester email
        dry_run: If True, simulate only
        db: MongoDB database

    Returns:
        PurgeResult
    """
    from .tenant_context import TenantContext, TenantType

    tenant = TenantContext(
        clerk_user_id=tenant_id,
        tenant_type=TenantType.SYSTEM
    )

    kill_switch = DataSovereigntyKillSwitch(tenant, db)
    return await kill_switch.execute_purge(reason, requested_by, dry_run)
