"""
Volatile Performance Layer - Pattern I Implementation
=====================================================

For speed optimization ONLY. Zero legal significance.

Properties:
- Purpose: Speed optimization ONLY
- Legal significance: ZERO
- Deletion policy: TTL-based, can be cleared
- Backup required: NO
- Court discoverable: NO
- Examples: Session state, API response cache, temporary computations
- If it dies: User waits 200ms longer (acceptable)

This is NOT called "cache" because that term implies disposability
for ALL data, which is dangerous for legal systems.
"""

import json
import hashlib
from datetime import datetime
from typing import Any, Dict, Optional, Union
import os

from .storage_classification import StorageClassification, DataClassification, StorageType
from .exceptions import IllegalStorageConfiguration
from .audit import audit, AuditEventType, AuditSeverity


class VolatilePerformanceLayer:
    """
    Redis-backed volatile storage for performance optimization.

    IMPORTANT: This layer has ZERO legal significance.
    Legal records MUST NOT be stored here.

    Safe to clear at any time without legal consequence.
    """

    def __init__(
        self,
        backend,
        max_ttl: int = 86400,
        default_ttl: int = 3600,
        key_prefix: str = "volatile:"
    ):
        """
        Initialize volatile performance layer.

        Args:
            backend: Redis client instance
            max_ttl: Maximum TTL in seconds (default 24 hours)
            default_ttl: Default TTL in seconds (default 1 hour)
            key_prefix: Prefix for all keys (default "volatile:")
        """
        self.backend = backend
        self.max_ttl = max_ttl
        self.default_ttl = default_ttl
        self.key_prefix = key_prefix
        self.classification = StorageClassification.VOLATILE

        # Verify this is actually volatile storage
        self._verify_configuration()

    def _verify_configuration(self) -> None:
        """Verify this layer is configured for volatile storage."""
        if self.classification['legal_significance']:
            raise IllegalStorageConfiguration(
                "VolatilePerformanceLayer cannot have legal significance. "
                "Configuration error detected."
            )

    def _make_key(self, key: str) -> str:
        """Create prefixed key to clearly identify volatile data."""
        return f"{self.key_prefix}{key}"

    def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None,
        data_classification: DataClassification = DataClassification.PERFORMANCE
    ) -> bool:
        """
        Store value with TTL. Can be cleared without legal consequence.

        Args:
            key: Storage key
            value: Value to store (will be JSON serialized)
            ttl: Time-to-live in seconds (default: default_ttl)
            data_classification: Classification of the data

        Returns:
            True if stored successfully

        Raises:
            IllegalStorageConfiguration: If attempting to store legal data
            ValueError: If TTL exceeds maximum
        """
        # CRITICAL: Validate storage choice
        StorageClassification.validate_storage_choice(
            data_classification=data_classification,
            storage_type=StorageType.VOLATILE
        )

        # Enforce TTL limits
        ttl = ttl or self.default_ttl
        if ttl > self.max_ttl:
            raise ValueError(
                f"Volatile storage TTL cannot exceed {self.max_ttl}s. "
                f"Requested: {ttl}s. If you need longer retention, "
                f"this data may belong in LegalIdempotencyVault."
            )

        # Serialize value
        if not isinstance(value, (str, bytes)):
            value = json.dumps(value, default=str)

        # Store with prefix and TTL
        full_key = self._make_key(key)

        try:
            result = self.backend.set(full_key, value, ex=ttl)

            # Audit log (not evidentiary - this is volatile)
            audit.log_evidentiary(
                event=AuditEventType.VOLATILE_WRITE,
                message=f"Volatile write: {key}",
                context={
                    'key': key,
                    'ttl': ttl,
                    'classification': data_classification.value
                },
                severity=AuditSeverity.DEBUG
            )

            return bool(result)

        except Exception as e:
            # Volatile storage failures are acceptable
            # Log and return False
            audit.log_evidentiary(
                event=AuditEventType.VOLATILE_WRITE,
                message=f"Volatile write failed (acceptable): {key}",
                context={
                    'key': key,
                    'error': str(e)
                },
                severity=AuditSeverity.WARNING
            )
            return False

    def get(
        self,
        key: str,
        default: Any = None
    ) -> Any:
        """
        Retrieve value from volatile storage.

        Args:
            key: Storage key
            default: Default value if not found

        Returns:
            Stored value or default
        """
        full_key = self._make_key(key)

        try:
            value = self.backend.get(full_key)

            if value is None:
                return default

            # Try to deserialize JSON
            if isinstance(value, bytes):
                value = value.decode('utf-8')

            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return value

        except Exception:
            # Volatile storage failures are acceptable
            return default

    def delete(self, key: str) -> bool:
        """
        Delete value from volatile storage.

        Always allowed - no legal significance.

        Args:
            key: Storage key

        Returns:
            True if deleted
        """
        full_key = self._make_key(key)

        try:
            return bool(self.backend.delete(full_key))
        except Exception:
            return False

    def exists(self, key: str) -> bool:
        """
        Check if key exists in volatile storage.

        Args:
            key: Storage key

        Returns:
            True if exists
        """
        full_key = self._make_key(key)

        try:
            return bool(self.backend.exists(full_key))
        except Exception:
            return False

    def clear_all(self) -> bool:
        """
        Clear all volatile storage.

        ALLOWED: No legal significance.

        This is safe to call during:
        - Memory pressure incidents
        - Deployment
        - Testing
        - Any time really - it's just performance cache

        Returns:
            True if cleared
        """
        audit.log_evidentiary(
            event=AuditEventType.VOLATILE_CLEAR,
            message="Volatile storage cleared (acceptable operation)",
            context={'key_prefix': self.key_prefix},
            severity=AuditSeverity.INFO
        )

        try:
            # Clear only keys with our prefix
            cursor = 0
            pattern = f"{self.key_prefix}*"

            while True:
                cursor, keys = self.backend.scan(
                    cursor=cursor,
                    match=pattern,
                    count=1000
                )

                if keys:
                    self.backend.delete(*keys)

                if cursor == 0:
                    break

            return True

        except Exception as e:
            audit.log_evidentiary(
                event=AuditEventType.VOLATILE_CLEAR,
                message=f"Volatile clear failed (acceptable): {e}",
                severity=AuditSeverity.WARNING
            )
            return False

    def set_with_lock(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None,
        lock_ttl: int = 30
    ) -> bool:
        """
        Store value with distributed lock (for race condition prevention).

        Args:
            key: Storage key
            value: Value to store
            ttl: Value TTL
            lock_ttl: Lock TTL

        Returns:
            True if stored with lock
        """
        lock_key = f"lock:{key}"
        full_lock_key = self._make_key(lock_key)

        try:
            # Try to acquire lock
            acquired = self.backend.set(
                full_lock_key,
                "locked",
                ex=lock_ttl,
                nx=True  # Only set if not exists
            )

            if not acquired:
                return False

            try:
                # Store value
                return self.set(key, value, ttl)
            finally:
                # Release lock
                self.backend.delete(full_lock_key)

        except Exception:
            return False

    def increment(
        self,
        key: str,
        amount: int = 1,
        ttl: Optional[int] = None
    ) -> int:
        """
        Increment a counter in volatile storage.

        Useful for rate limiting.

        Args:
            key: Counter key
            amount: Increment amount
            ttl: TTL for the counter

        Returns:
            New counter value
        """
        full_key = self._make_key(key)

        try:
            # Use pipeline for atomic increment + expire
            pipe = self.backend.pipeline()
            pipe.incrby(full_key, amount)

            if ttl:
                pipe.expire(full_key, ttl)

            results = pipe.execute()
            return results[0]

        except Exception:
            return 0

    def get_ttl(self, key: str) -> int:
        """
        Get remaining TTL for a key.

        Args:
            key: Storage key

        Returns:
            TTL in seconds, -1 if no TTL, -2 if not exists
        """
        full_key = self._make_key(key)

        try:
            return self.backend.ttl(full_key)
        except Exception:
            return -2

    def health_check(self) -> Dict[str, Any]:
        """
        Check health of volatile storage backend.

        Returns:
            Health status dictionary
        """
        try:
            # Ping backend
            self.backend.ping()

            # Get info
            info = self.backend.info(section='memory')

            return {
                'healthy': True,
                'backend': 'redis',
                'memory_used': info.get('used_memory_human', 'unknown'),
                'classification': 'VOLATILE',
                'legal_significance': False
            }

        except Exception as e:
            return {
                'healthy': False,
                'error': str(e),
                'classification': 'VOLATILE',
                'legal_significance': False,
                'note': 'Volatile storage failure is acceptable - system continues'
            }
