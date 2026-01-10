"""
Legal Idempotency Vault - Pattern I Implementation
==================================================

For permanent legal records. Total legal significance.

Properties:
- Purpose: Permanent legal proof
- Legal significance: TOTAL
- Deletion policy: Retention law ONLY (never TTL)
- Backup required: YES (dual storage)
- Court discoverable: YES (evidentiary records)
- Examples: Idempotency records, opinion generation history, audit trail
- If it dies: Business STOPS (unacceptable)

WORM = Write-Once-Read-Many
Records CANNOT be modified after creation.

MongoDB Implementation:
- Uses Motor async MongoDB driver
- WORM enforced at application level (no updates/deletes)
- Hash-chained records for integrity verification
- Optional S3 backup for disaster recovery
"""

import json
import hashlib
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Union
import os

from .storage_classification import StorageClassification, DataClassification, StorageType
from .exceptions import (
    IllegalStorageConfiguration,
    OperationForbidden,
    VaultIntegrityError
)
from .audit import audit, AuditEventType, AuditSeverity


class LegalIdempotencyVault:
    """
    MongoDB + S3 WORM backed storage for permanent legal records.

    IMPORTANT: This layer has TOTAL legal significance.
    Records CANNOT be modified or deleted.
    Dual storage required for disaster recovery.

    NEVER clear this storage (will raise OperationForbidden).

    MongoDB WORM Enforcement:
    - Application-level: update/delete methods raise OperationForbidden
    - insert_one only (no update_one, replace_one, delete_one)
    - Hash chain verification for tamper detection
    """

    # Minimum retention period (India legal requirement: 7 years)
    MIN_RETENTION_DAYS = 2555

    # MongoDB collection name
    COLLECTION_NAME = "legal_idempotency_vault"

    def __init__(
        self,
        mongo_db,
        s3_client=None,
        s3_bucket: Optional[str] = None,
        collection_name: Optional[str] = None,
        enable_dual_storage: bool = True
    ):
        """
        Initialize legal idempotency vault.

        Args:
            mongo_db: Motor AsyncIOMotorDatabase instance
            s3_client: boto3 S3 client (for WORM backup)
            s3_bucket: S3 bucket name with Object Lock enabled
            collection_name: MongoDB collection name (optional)
            enable_dual_storage: Whether to require S3 backup
        """
        self.db = mongo_db
        self.s3_client = s3_client
        self.s3_bucket = s3_bucket
        self.collection_name = collection_name or self.COLLECTION_NAME
        self._collection = mongo_db[self.collection_name]
        self.enable_dual_storage = enable_dual_storage
        self.classification = StorageClassification.VAULT

        # Verify this is actually vault storage
        self._verify_configuration()

    def _verify_configuration(self) -> None:
        """Verify this layer is configured for vault storage."""
        if not self.classification['legal_significance']:
            raise IllegalStorageConfiguration(
                "LegalIdempotencyVault MUST have legal significance. "
                "Configuration error detected."
            )

        if not self.classification['backup_required']:
            raise IllegalStorageConfiguration(
                "LegalIdempotencyVault MUST require backup. "
                "Configuration error detected."
            )

    async def initialize_schema(self) -> None:
        """
        Initialize MongoDB indexes for WORM vault.

        Creates indexes for efficient queries while maintaining
        the append-only nature of the vault.
        """
        try:
            # Create indexes for efficient queries
            indexes = [
                # Unique index on idempotency_key (primary key equivalent)
                ([("idempotency_key", 1)], {"unique": True}),
                # Tenant queries
                ([("tenant_id", 1)], {}),
                # Task type queries
                ([("task_type", 1)], {}),
                # Compound index for tenant + created_at (common query)
                ([("tenant_id", 1), ("created_at", -1)], {}),
                # Retention tracking
                ([("retention_until", 1)], {}),
                # Hash chain verification (sequence-based)
                ([("tenant_id", 1), ("sequence_number", 1)], {}),
            ]

            for keys, options in indexes:
                try:
                    await self._collection.create_index(keys, **options)
                except Exception:
                    # Index may already exist
                    pass

            audit.log_evidentiary(
                event=AuditEventType.CONFIG_CHANGE,
                message=f"Legal vault indexes initialized: {self.collection_name}",
                severity=AuditSeverity.INFO
            )

        except Exception as e:
            audit.log_critical(
                event="VAULT_SCHEMA_INIT_FAILED",
                message=f"Failed to initialize vault indexes: {e}",
                error=str(e)
            )
            raise

    async def write_once(
        self,
        idempotency_key: str,
        record: Dict[str, Any],
        tenant_id: str
    ) -> bool:
        """
        Write-once operation. Cannot be modified after creation.

        Args:
            idempotency_key: Unique idempotency key
            record: Record data containing:
                - task_type: Type of task
                - input_hash: Hash of inputs
                - result_hash: Hash of result
                - result_blob: Serialized result
                - executed_at: Execution timestamp
                - executor: Who/what executed
            tenant_id: Tenant identifier

        Returns:
            True if written successfully (or already exists)
        """
        # Validate required fields
        required_fields = ['task_type', 'input_hash', 'result_blob', 'executed_at', 'executor']
        for field in required_fields:
            if field not in record:
                raise ValueError(f"Missing required field: {field}")

        # Calculate result hash if not provided
        result_blob = record['result_blob']
        if isinstance(result_blob, str):
            result_blob = result_blob.encode('utf-8')
        elif isinstance(result_blob, dict):
            result_blob = json.dumps(result_blob, sort_keys=True).encode('utf-8')

        result_hash = record.get('result_hash') or hashlib.sha256(result_blob).hexdigest()

        # Calculate retention date
        retention_until = datetime.utcnow() + timedelta(days=self.MIN_RETENTION_DAYS)

        # Calculate record hash for integrity chain
        record_data = {
            'idempotency_key': idempotency_key,
            'task_type': record['task_type'],
            'tenant_id': tenant_id,
            'input_hash': record['input_hash'],
            'result_hash': result_hash,
            'executed_at': str(record['executed_at'])
        }
        record_hash = hashlib.sha256(
            json.dumps(record_data, sort_keys=True).encode()
        ).hexdigest()

        # Get previous record hash and sequence number for chain
        previous_hash, sequence_number = await self._get_last_record_info(tenant_id)

        try:
            # Check if record already exists (idempotency check)
            existing = await self._collection.find_one({"idempotency_key": idempotency_key})
            if existing:
                # Record already exists - idempotency hit
                audit.log_evidentiary(
                    event=AuditEventType.VAULT_WRITE,
                    message=f"Idempotency hit (record exists): {idempotency_key}",
                    context={
                        'idempotency_key': idempotency_key,
                        'task_type': record['task_type'],
                        'is_new': False,
                    },
                    severity=AuditSeverity.DEBUG,
                    tenant_id=tenant_id
                )
                return True

            # Primary storage: MongoDB (insert_one only - WORM)
            # Convert result_blob to base64 for MongoDB storage
            import base64
            result_blob_b64 = base64.b64encode(result_blob).decode('utf-8')

            document = {
                "idempotency_key": idempotency_key,
                "task_type": record['task_type'],
                "tenant_id": tenant_id,
                "input_hash": record['input_hash'],
                "result_hash": result_hash,
                "result_blob": result_blob_b64,
                "executed_at": record['executed_at'],
                "executor": record['executor'],
                "legal_classification": "EVIDENTIARY",
                "retention_until": retention_until,
                "created_at": datetime.utcnow(),
                "record_hash": record_hash,
                "previous_record_hash": previous_hash,
                "sequence_number": sequence_number,
            }

            # Insert document (WORM - no updates allowed)
            result = await self._collection.insert_one(document)
            is_new_record = result.inserted_id is not None

            # Backup storage: S3 with Object Lock (WORM)
            if self.enable_dual_storage and self.s3_client and is_new_record:
                await self._store_backup(
                    idempotency_key=idempotency_key,
                    tenant_id=tenant_id,
                    result_blob=result_blob,
                    record_data=record_data,
                    retention_until=retention_until
                )

            # Audit log (evidentiary)
            audit.log_evidentiary(
                event=AuditEventType.VAULT_WRITE,
                message=f"Legal record written: {idempotency_key}",
                context={
                    'idempotency_key': idempotency_key,
                    'task_type': record['task_type'],
                    'is_new': is_new_record,
                    'dual_stored': self.enable_dual_storage,
                    'sequence_number': sequence_number,
                },
                severity=AuditSeverity.INFO,
                tenant_id=tenant_id
            )

            return True

        except Exception as e:
            audit.log_critical(
                event="VAULT_WRITE_FAILED",
                message=f"Failed to write to legal vault: {e}",
                idempotency_key=idempotency_key,
                tenant_id=tenant_id,
                error=str(e)
            )
            raise

    async def _store_backup(
        self,
        idempotency_key: str,
        tenant_id: str,
        result_blob: bytes,
        record_data: Dict[str, Any],
        retention_until: datetime
    ) -> None:
        """Store backup in S3 with Object Lock (WORM)."""
        if not self.s3_client or not self.s3_bucket:
            return

        try:
            # Store result blob
            blob_key = f"vault/{tenant_id}/{idempotency_key}.blob"
            self.s3_client.put_object(
                Bucket=self.s3_bucket,
                Key=blob_key,
                Body=result_blob,
                ObjectLockMode='GOVERNANCE',  # WORM enforcement
                ObjectLockRetainUntilDate=retention_until
            )

            # Store metadata
            metadata_key = f"vault/{tenant_id}/{idempotency_key}.meta.json"
            self.s3_client.put_object(
                Bucket=self.s3_bucket,
                Key=metadata_key,
                Body=json.dumps(record_data).encode(),
                ObjectLockMode='GOVERNANCE',
                ObjectLockRetainUntilDate=retention_until
            )

        except Exception as e:
            # S3 backup failure is CRITICAL (but don't fail the primary write)
            audit.log_critical(
                event="VAULT_BACKUP_FAILED",
                message=f"S3 backup failed (CRITICAL): {e}",
                idempotency_key=idempotency_key,
                tenant_id=tenant_id,
                error=str(e)
            )

    async def _get_last_record_info(self, tenant_id: str) -> tuple:
        """
        Get the last record hash and sequence number for this tenant (for chain).

        Returns:
            Tuple of (previous_hash, next_sequence_number)
        """
        try:
            # Find the last record for this tenant, ordered by sequence
            last_doc = await self._collection.find_one(
                {"tenant_id": tenant_id},
                sort=[("sequence_number", -1)]
            )
            if last_doc:
                return last_doc['record_hash'], last_doc['sequence_number'] + 1
            else:
                # Genesis - first record for this tenant
                return None, 1
        except Exception:
            return None, 1

    async def read(self, idempotency_key: str) -> Optional[Dict[str, Any]]:
        """
        Read a record from the vault.

        Args:
            idempotency_key: The idempotency key

        Returns:
            Record dictionary or None if not found
        """
        try:
            result = await self._collection.find_one({"idempotency_key": idempotency_key})

            if result:
                # Decode result_blob from base64 back to bytes
                import base64
                if 'result_blob' in result and isinstance(result['result_blob'], str):
                    result['result_blob'] = base64.b64decode(result['result_blob'])

                audit.log_evidentiary(
                    event=AuditEventType.VAULT_READ,
                    message=f"Legal record read: {idempotency_key}",
                    context={'idempotency_key': idempotency_key},
                    severity=AuditSeverity.DEBUG,
                    tenant_id=result.get('tenant_id')
                )

                return dict(result)

            return None

        except Exception as e:
            audit.log_critical(
                event="VAULT_READ_FAILED",
                message=f"Failed to read from legal vault: {e}",
                idempotency_key=idempotency_key,
                error=str(e)
            )
            raise

    async def exists(self, idempotency_key: str) -> bool:
        """
        Check if a record exists in the vault.

        Args:
            idempotency_key: The idempotency key

        Returns:
            True if record exists
        """
        try:
            result = await self._collection.find_one(
                {"idempotency_key": idempotency_key},
                projection={"_id": 1}
            )
            return result is not None

        except Exception:
            return False

    async def find_by_tenant(
        self,
        tenant_id: str,
        task_type: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Find records by tenant.

        Args:
            tenant_id: Tenant identifier
            task_type: Optional task type filter
            limit: Maximum records to return
            offset: Pagination offset

        Returns:
            List of record dictionaries
        """
        try:
            query = {"tenant_id": tenant_id}
            if task_type:
                query["task_type"] = task_type

            cursor = self._collection.find(query).sort(
                "created_at", -1
            ).skip(offset).limit(limit)

            results = []
            import base64
            async for doc in cursor:
                # Decode result_blob from base64
                if 'result_blob' in doc and isinstance(doc['result_blob'], str):
                    doc['result_blob'] = base64.b64decode(doc['result_blob'])
                results.append(dict(doc))

            return results

        except Exception as e:
            audit.log_critical(
                event="VAULT_QUERY_FAILED",
                message=f"Failed to query legal vault: {e}",
                tenant_id=tenant_id,
                error=str(e)
            )
            raise

    async def verify_integrity(
        self,
        tenant_id: str,
        start_sequence: Optional[int] = None,
        end_sequence: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Verify hash chain integrity for a tenant's records.

        Args:
            tenant_id: Tenant identifier
            start_sequence: Starting sequence number
            end_sequence: Ending sequence number

        Returns:
            Integrity verification result
        """
        try:
            query = {"tenant_id": tenant_id}
            if start_sequence is not None or end_sequence is not None:
                query["sequence_number"] = {}
                if start_sequence is not None:
                    query["sequence_number"]["$gte"] = start_sequence
                if end_sequence is not None:
                    query["sequence_number"]["$lte"] = end_sequence

            cursor = self._collection.find(
                query,
                projection={
                    "idempotency_key": 1,
                    "record_hash": 1,
                    "previous_record_hash": 1,
                    "sequence_number": 1
                }
            ).sort("sequence_number", 1)

            records = []
            async for doc in cursor:
                records.append(doc)

            if not records:
                return {'valid': True, 'records_checked': 0}

            # Verify chain
            valid = True
            broken_at = None
            previous_hash = None

            for record in records:
                if previous_hash is not None:
                    if record.get('previous_record_hash') != previous_hash:
                        valid = False
                        broken_at = record.get('sequence_number')
                        break

                previous_hash = record.get('record_hash')

            result = {
                'valid': valid,
                'records_checked': len(records),
                'tenant_id': tenant_id
            }

            if not valid:
                result['broken_at_sequence'] = broken_at
                result['error'] = 'Hash chain integrity violation detected'

                audit.log_critical(
                    event="VAULT_INTEGRITY_VIOLATION",
                    message=f"Hash chain broken for tenant {tenant_id}",
                    broken_at_sequence=broken_at
                )

            return result

        except Exception as e:
            return {
                'valid': False,
                'error': str(e),
                'tenant_id': tenant_id
            }

    def clear_all(self) -> None:
        """
        FORBIDDEN: Would destroy legal evidence.

        This method ALWAYS raises OperationForbidden.
        Records can only be removed per retention law after expiry.
        """
        audit.log_critical(
            event="VAULT_CLEAR_ATTEMPTED",
            message="FORBIDDEN: Attempted to clear LegalIdempotencyVault"
        )

        raise OperationForbidden(
            "Cannot clear LegalIdempotencyVault. "
            "Records can only be removed per retention law after expiry. "
            "Attempted destruction of legal records is logged and will be investigated.",
            operation="clear_all",
            target="LegalIdempotencyVault"
        )

    async def update(self, *args, **kwargs) -> None:
        """
        FORBIDDEN: WORM storage does not allow updates.
        """
        audit.log_critical(
            event="VAULT_UPDATE_ATTEMPTED",
            message="FORBIDDEN: Attempted to update LegalIdempotencyVault record"
        )

        raise OperationForbidden(
            "Cannot update LegalIdempotencyVault records. "
            "This is WORM (Write-Once-Read-Many) storage.",
            operation="update",
            target="LegalIdempotencyVault"
        )

    async def delete(self, *args, **kwargs) -> None:
        """
        FORBIDDEN: WORM storage does not allow deletions.
        """
        audit.log_critical(
            event="VAULT_DELETE_ATTEMPTED",
            message="FORBIDDEN: Attempted to delete LegalIdempotencyVault record"
        )

        raise OperationForbidden(
            "Cannot delete LegalIdempotencyVault records. "
            "Records can only be removed per retention law after expiry.",
            operation="delete",
            target="LegalIdempotencyVault"
        )

    async def health_check(self) -> Dict[str, Any]:
        """
        Check health of legal vault storage.

        Returns:
            Health status dictionary
        """
        try:
            # Check MongoDB connection via ping
            await self.db.command('ping')

            # Count records in collection
            count = await self._collection.count_documents({})

            result = {
                'healthy': True,
                'backend': 'mongodb',
                'collection': self.collection_name,
                'record_count': count,
                'classification': 'VAULT',
                'legal_significance': True,
                'dual_storage_enabled': self.enable_dual_storage
            }

            # Check S3 if enabled
            if self.enable_dual_storage and self.s3_client:
                try:
                    self.s3_client.head_bucket(Bucket=self.s3_bucket)
                    result['s3_backup_healthy'] = True
                except Exception as e:
                    result['s3_backup_healthy'] = False
                    result['s3_error'] = str(e)

            return result

        except Exception as e:
            return {
                'healthy': False,
                'error': str(e),
                'classification': 'VAULT',
                'legal_significance': True,
                'note': 'CRITICAL: Vault storage failure - system must halt'
            }
