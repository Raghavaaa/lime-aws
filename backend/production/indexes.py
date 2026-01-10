"""
Production MongoDB Indexes
===========================

Pre-build indexes BEFORE production boot.
These indexes are CRITICAL for:
1. Tenant isolation (every query MUST be scoped by tenant_id)
2. Query performance at scale (50K+ users)
3. Data sharding (shard key = tenant_id)

Index Strategy:
- Every collection gets (tenant_id, created_at) compound index
- High-cardinality fields get additional indexes
- TTL indexes for ephemeral data

RUN BEFORE PRODUCTION:
    python -m production.indexes --create
"""

import os
import logging
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class IndexSpec:
    """MongoDB index specification."""
    collection: str
    keys: List[tuple]  # [(field, direction), ...]
    options: Dict[str, Any]


# =============================================================================
# PRODUCTION INDEXES - Non-negotiable
# =============================================================================

PRODUCTION_INDEXES: List[IndexSpec] = [
    # =========================================================================
    # CORE COLLECTIONS - Tenant Scoped
    # =========================================================================

    # lawyers collection (primary tenant data)
    IndexSpec(
        collection="lawyers",
        keys=[("clerk_user_id", 1)],
        options={"unique": True, "name": "idx_lawyers_clerk_user_id"},
    ),
    IndexSpec(
        collection="lawyers",
        keys=[("email", 1)],
        options={"unique": True, "sparse": True, "name": "idx_lawyers_email"},
    ),
    IndexSpec(
        collection="lawyers",
        keys=[("created_at", -1)],
        options={"name": "idx_lawyers_created_at"},
    ),

    # research_history - tenant scoped research queries
    IndexSpec(
        collection="research_history",
        keys=[("tenant_id", 1), ("created_at", -1)],
        options={"name": "idx_research_tenant_created"},
    ),
    IndexSpec(
        collection="research_history",
        keys=[("tenant_id", 1), ("query_hash", 1)],
        options={"name": "idx_research_tenant_query"},
    ),

    # property_opinions - tenant scoped opinions
    IndexSpec(
        collection="property_opinions",
        keys=[("tenant_id", 1), ("created_at", -1)],
        options={"name": "idx_opinions_tenant_created"},
    ),
    IndexSpec(
        collection="property_opinions",
        keys=[("tenant_id", 1), ("status", 1)],
        options={"name": "idx_opinions_tenant_status"},
    ),
    IndexSpec(
        collection="property_opinions",
        keys=[("file_id", 1)],
        options={"name": "idx_opinions_file_id"},
    ),

    # documents - tenant scoped files
    IndexSpec(
        collection="documents",
        keys=[("tenant_id", 1), ("created_at", -1)],
        options={"name": "idx_documents_tenant_created"},
    ),
    IndexSpec(
        collection="documents",
        keys=[("tenant_id", 1), ("document_type", 1)],
        options={"name": "idx_documents_tenant_type"},
    ),

    # =========================================================================
    # LEGAL VAULT - Append-only, WORM
    # =========================================================================

    IndexSpec(
        collection="legal_idempotency_vault",
        keys=[("idempotency_key", 1)],
        options={"unique": True, "name": "idx_vault_idempotency_key"},
    ),
    IndexSpec(
        collection="legal_idempotency_vault",
        keys=[("tenant_id", 1), ("created_at", -1)],
        options={"name": "idx_vault_tenant_created"},
    ),
    IndexSpec(
        collection="legal_idempotency_vault",
        keys=[("tenant_id", 1), ("sequence_number", 1)],
        options={"name": "idx_vault_tenant_sequence"},
    ),
    IndexSpec(
        collection="legal_idempotency_vault",
        keys=[("retention_until", 1)],
        options={"name": "idx_vault_retention"},
    ),

    # =========================================================================
    # AUDIT LOGS - Append-only
    # =========================================================================

    IndexSpec(
        collection="audit_logs",
        keys=[("tenant_id", 1), ("timestamp", -1)],
        options={"name": "idx_audit_tenant_timestamp"},
    ),
    IndexSpec(
        collection="audit_logs",
        keys=[("event_type", 1), ("timestamp", -1)],
        options={"name": "idx_audit_event_timestamp"},
    ),
    IndexSpec(
        collection="audit_logs",
        keys=[("request_id", 1)],
        options={"name": "idx_audit_request_id"},
    ),

    # =========================================================================
    # SESSIONS & CACHE
    # =========================================================================

    IndexSpec(
        collection="sessions",
        keys=[("session_id", 1)],
        options={"unique": True, "name": "idx_sessions_id"},
    ),
    IndexSpec(
        collection="sessions",
        keys=[("tenant_id", 1), ("created_at", -1)],
        options={"name": "idx_sessions_tenant_created"},
    ),
    IndexSpec(
        collection="sessions",
        keys=[("expires_at", 1)],
        options={"name": "idx_sessions_expires", "expireAfterSeconds": 0},
    ),

    # =========================================================================
    # BACKGROUND JOBS
    # =========================================================================

    IndexSpec(
        collection="jobs",
        keys=[("tenant_id", 1), ("status", 1), ("created_at", -1)],
        options={"name": "idx_jobs_tenant_status_created"},
    ),
    IndexSpec(
        collection="jobs",
        keys=[("job_id", 1)],
        options={"unique": True, "name": "idx_jobs_id"},
    ),
    IndexSpec(
        collection="jobs",
        keys=[("status", 1), ("scheduled_at", 1)],
        options={"name": "idx_jobs_status_scheduled"},
    ),

    # =========================================================================
    # CONSULTATION THREADS
    # =========================================================================

    IndexSpec(
        collection="consultation_threads",
        keys=[("tenant_id", 1), ("created_at", -1)],
        options={"name": "idx_threads_tenant_created"},
    ),
    IndexSpec(
        collection="consultation_threads",
        keys=[("thread_id", 1)],
        options={"unique": True, "name": "idx_threads_id"},
    ),

    # =========================================================================
    # JIKR SEARCHES
    # =========================================================================

    IndexSpec(
        collection="jikr_searches",
        keys=[("tenant_id", 1), ("created_at", -1)],
        options={"name": "idx_jikr_tenant_created"},
    ),
    IndexSpec(
        collection="jikr_searches",
        keys=[("session_id", 1)],
        options={"name": "idx_jikr_session"},
    ),
]


async def create_production_indexes(
    db,
    dry_run: bool = False,
    collections: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Create all production indexes.

    Args:
        db: Motor AsyncIOMotorDatabase
        dry_run: If True, only report what would be created
        collections: Optional list to filter which collections to index

    Returns:
        Dict with created/skipped/failed indexes
    """
    results = {
        "created": [],
        "skipped": [],
        "failed": [],
    }

    for spec in PRODUCTION_INDEXES:
        if collections and spec.collection not in collections:
            continue

        index_name = spec.options.get("name", str(spec.keys))

        try:
            if dry_run:
                logger.info(f"[DRY RUN] Would create: {spec.collection}.{index_name}")
                results["skipped"].append(f"{spec.collection}.{index_name}")
                continue

            collection = db[spec.collection]

            # Check if index already exists
            existing = await collection.index_information()
            if index_name in existing:
                logger.info(f"Index exists: {spec.collection}.{index_name}")
                results["skipped"].append(f"{spec.collection}.{index_name}")
                continue

            # Create index
            await collection.create_index(spec.keys, **spec.options)
            logger.info(f"Created: {spec.collection}.{index_name}")
            results["created"].append(f"{spec.collection}.{index_name}")

        except Exception as e:
            logger.error(f"Failed to create {spec.collection}.{index_name}: {e}")
            results["failed"].append({
                "index": f"{spec.collection}.{index_name}",
                "error": str(e),
            })

    return results


async def verify_indexes(db) -> Dict[str, Any]:
    """
    Verify all production indexes exist.

    Returns:
        Dict with verification results
    """
    results = {
        "verified": [],
        "missing": [],
        "collections_checked": 0,
    }

    collections_to_check = set(spec.collection for spec in PRODUCTION_INDEXES)

    for collection_name in collections_to_check:
        results["collections_checked"] += 1

        try:
            collection = db[collection_name]
            existing = await collection.index_information()

            # Find indexes for this collection
            required = [
                spec for spec in PRODUCTION_INDEXES
                if spec.collection == collection_name
            ]

            for spec in required:
                index_name = spec.options.get("name", str(spec.keys))

                if index_name in existing:
                    results["verified"].append(f"{collection_name}.{index_name}")
                else:
                    results["missing"].append(f"{collection_name}.{index_name}")

        except Exception as e:
            logger.error(f"Failed to verify indexes for {collection_name}: {e}")
            results["missing"].append(f"{collection_name}.*")

    results["all_present"] = len(results["missing"]) == 0

    return results


# CLI entry point
if __name__ == "__main__":
    import asyncio
    import argparse

    parser = argparse.ArgumentParser(description="MongoDB Production Indexes")
    parser.add_argument("--create", action="store_true", help="Create indexes")
    parser.add_argument("--verify", action="store_true", help="Verify indexes exist")
    parser.add_argument("--dry-run", action="store_true", help="Dry run (no changes)")

    args = parser.parse_args()

    async def main():
        from motor.motor_asyncio import AsyncIOMotorClient

        mongo_url = os.getenv("MONGODB_URL", "mongodb://localhost:27017")
        db_name = os.getenv("MONGODB_DB_NAME", "legalindia")

        client = AsyncIOMotorClient(mongo_url)
        db = client[db_name]

        if args.verify:
            results = await verify_indexes(db)
            print(f"\n=== Index Verification ===")
            print(f"Verified: {len(results['verified'])}")
            print(f"Missing: {len(results['missing'])}")
            if results['missing']:
                print(f"\nMissing indexes:")
                for idx in results['missing']:
                    print(f"  - {idx}")

        if args.create:
            results = await create_production_indexes(db, dry_run=args.dry_run)
            print(f"\n=== Index Creation ===")
            print(f"Created: {len(results['created'])}")
            print(f"Skipped: {len(results['skipped'])}")
            print(f"Failed: {len(results['failed'])}")
            if results['failed']:
                print(f"\nFailed indexes:")
                for idx in results['failed']:
                    print(f"  - {idx}")

        client.close()

    asyncio.run(main())
