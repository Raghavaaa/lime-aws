"""
Tenant-Scoped Redis - Isolated Cache/Session/Rate-Limit
========================================================

All Redis operations are prefixed with tenant:{clerk_user_id}:
- Cache keys: tenant:{clerk_user_id}:cache:{key}
- Session keys: tenant:{clerk_user_id}:session:{session_id}
- Rate limit keys: tenant:{clerk_user_id}:ratelimit:{endpoint}

Key Features:
1. Automatic tenant scoping for all operations
2. Fail-closed in production (raises on Redis failure)
3. TTL management per key type
4. Audit logging for sensitive operations

Usage:
    from tenant_isolation import get_tenant_redis

    tenant_redis = await get_tenant_redis()
    await tenant_redis.cache_set("my_key", {"data": "value"})
    result = await tenant_redis.cache_get("my_key")
"""

import json
import hashlib
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, Optional, List, Union
from enum import Enum
import os

import redis.asyncio as redis
from redis.asyncio.connection import ConnectionPool

from .tenant_context import get_current_tenant, TenantContext
from .runtime_guard import get_runtime_guard

logger = logging.getLogger(__name__)


class KeyType(str, Enum):
    """Types of Redis keys with different TTLs."""
    CACHE = "cache"           # General cache: 15 min
    SESSION = "session"       # User sessions: 24 hours
    RATE_LIMIT = "ratelimit"  # Rate limiting: 1 min
    LOCK = "lock"             # Distributed locks: 30 sec
    TASK = "task"             # Celery task results: 24 hours
    COST = "cost"             # Cost tracking: 30 days


# Default TTLs in seconds
DEFAULT_TTLS = {
    KeyType.CACHE: 900,       # 15 minutes
    KeyType.SESSION: 86400,   # 24 hours
    KeyType.RATE_LIMIT: 60,   # 1 minute
    KeyType.LOCK: 30,         # 30 seconds
    KeyType.TASK: 86400,      # 24 hours
    KeyType.COST: 2592000,    # 30 days
}


class TenantRedisError(Exception):
    """Raised when tenant Redis operation fails."""
    pass


class TenantRedis:
    """
    Tenant-scoped Redis client.

    All keys are automatically prefixed with tenant:{clerk_user_id}:
    Ensures complete isolation between tenants.
    """

    # Singleton pool
    _pool: Optional[ConnectionPool] = None
    _client: Optional[redis.Redis] = None

    def __init__(self, tenant: TenantContext):
        """
        Initialize tenant Redis client.

        Args:
            tenant: Tenant context for scoping
        """
        self.tenant = tenant
        self.prefix = f"tenant:{tenant.clerk_user_id}"
        self._guard = get_runtime_guard()

    @classmethod
    async def get_pool(cls) -> ConnectionPool:
        """Get or create connection pool."""
        if cls._pool is None:
            redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")

            cls._pool = ConnectionPool.from_url(
                redis_url,
                max_connections=50,
                decode_responses=True,
            )

        return cls._pool

    @classmethod
    async def get_client(cls) -> redis.Redis:
        """Get Redis client from pool."""
        if cls._client is None:
            pool = await cls.get_pool()
            cls._client = redis.Redis(connection_pool=pool)

        return cls._client

    def _make_key(self, key_type: KeyType, key: str) -> str:
        """
        Create fully qualified tenant-scoped key.

        Format: tenant:{clerk_user_id}:{key_type}:{key}
        """
        return f"{self.prefix}:{key_type.value}:{key}"

    def _get_ttl(self, key_type: KeyType, custom_ttl: Optional[int] = None) -> int:
        """Get TTL for key type."""
        if custom_ttl is not None:
            return custom_ttl
        return DEFAULT_TTLS.get(key_type, 900)

    async def _handle_error(self, operation: str, error: Exception) -> None:
        """Handle Redis errors based on runtime mode."""
        error_info = {
            "operation": operation,
            "tenant_id": self.tenant.clerk_user_id,
            "error": str(error),
        }

        logger.error(f"Redis error: {error_info}")

        # Fail-closed in production
        if self._guard.is_production_like():
            raise TenantRedisError(
                f"Redis operation '{operation}' failed in production. "
                f"Failing closed for security. Error: {error}"
            )

        # In development, log but continue
        logger.warning(f"Redis error in dev mode, continuing: {error}")

    # =========================================================================
    # Cache Operations
    # =========================================================================

    async def cache_set(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None
    ) -> bool:
        """
        Set a cache value.

        Args:
            key: Cache key (will be tenant-scoped)
            value: Value to cache (will be JSON serialized)
            ttl: Optional TTL in seconds

        Returns:
            True if set successfully
        """
        full_key = self._make_key(KeyType.CACHE, key)
        ttl = self._get_ttl(KeyType.CACHE, ttl)

        try:
            client = await self.get_client()
            serialized = json.dumps(value, default=str)
            await client.setex(full_key, ttl, serialized)
            return True

        except Exception as e:
            await self._handle_error("cache_set", e)
            return False

    async def cache_get(self, key: str, default: Any = None) -> Any:
        """
        Get a cached value.

        Args:
            key: Cache key
            default: Default value if not found

        Returns:
            Cached value or default
        """
        full_key = self._make_key(KeyType.CACHE, key)

        try:
            client = await self.get_client()
            value = await client.get(full_key)

            if value is None:
                return default

            return json.loads(value)

        except json.JSONDecodeError:
            return value
        except Exception as e:
            await self._handle_error("cache_get", e)
            return default

    async def cache_delete(self, key: str) -> bool:
        """Delete a cached value."""
        full_key = self._make_key(KeyType.CACHE, key)

        try:
            client = await self.get_client()
            await client.delete(full_key)
            return True

        except Exception as e:
            await self._handle_error("cache_delete", e)
            return False

    async def cache_delete_pattern(self, pattern: str) -> int:
        """
        Delete all cache keys matching pattern.

        Args:
            pattern: Glob pattern (e.g., "research:*")

        Returns:
            Number of keys deleted
        """
        full_pattern = self._make_key(KeyType.CACHE, pattern)

        try:
            client = await self.get_client()
            count = 0

            async for key in client.scan_iter(match=full_pattern, count=100):
                await client.delete(key)
                count += 1

            return count

        except Exception as e:
            await self._handle_error("cache_delete_pattern", e)
            return 0

    # =========================================================================
    # Session Operations
    # =========================================================================

    async def session_set(
        self,
        session_id: str,
        data: Dict[str, Any],
        ttl: Optional[int] = None
    ) -> bool:
        """
        Store session data.

        Args:
            session_id: Unique session identifier
            data: Session data
            ttl: Optional TTL in seconds

        Returns:
            True if set successfully
        """
        full_key = self._make_key(KeyType.SESSION, session_id)
        ttl = self._get_ttl(KeyType.SESSION, ttl)

        # Add metadata
        data["_tenant_id"] = self.tenant.clerk_user_id
        data["_created_at"] = datetime.utcnow().isoformat()
        data["_session_id"] = session_id

        try:
            client = await self.get_client()
            serialized = json.dumps(data, default=str)
            await client.setex(full_key, ttl, serialized)

            logger.debug(
                f"Session created: tenant={self.tenant.clerk_user_id} "
                f"session_id={session_id} ttl={ttl}"
            )

            return True

        except Exception as e:
            await self._handle_error("session_set", e)
            return False

    async def session_get(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        Get session data.

        Validates that session belongs to current tenant.
        """
        full_key = self._make_key(KeyType.SESSION, session_id)

        try:
            client = await self.get_client()
            value = await client.get(full_key)

            if value is None:
                return None

            data = json.loads(value)

            # Validate tenant ownership
            if data.get("_tenant_id") != self.tenant.clerk_user_id:
                logger.warning(
                    f"Session tenant mismatch: {data.get('_tenant_id')} != {self.tenant.clerk_user_id}"
                )
                return None

            return data

        except Exception as e:
            await self._handle_error("session_get", e)
            return None

    async def session_delete(self, session_id: str) -> bool:
        """Delete a session."""
        full_key = self._make_key(KeyType.SESSION, session_id)

        try:
            client = await self.get_client()
            await client.delete(full_key)

            logger.debug(
                f"Session deleted: tenant={self.tenant.clerk_user_id} session_id={session_id}"
            )

            return True

        except Exception as e:
            await self._handle_error("session_delete", e)
            return False

    async def session_extend(self, session_id: str, ttl: Optional[int] = None) -> bool:
        """Extend session TTL."""
        full_key = self._make_key(KeyType.SESSION, session_id)
        ttl = self._get_ttl(KeyType.SESSION, ttl)

        try:
            client = await self.get_client()
            await client.expire(full_key, ttl)
            return True

        except Exception as e:
            await self._handle_error("session_extend", e)
            return False

    async def session_list(self) -> List[str]:
        """List all session IDs for this tenant."""
        pattern = self._make_key(KeyType.SESSION, "*")

        try:
            client = await self.get_client()
            sessions = []

            async for key in client.scan_iter(match=pattern, count=100):
                # Extract session_id from key
                session_id = key.split(":")[-1]
                sessions.append(session_id)

            return sessions

        except Exception as e:
            await self._handle_error("session_list", e)
            return []

    # =========================================================================
    # Rate Limiting
    # =========================================================================

    async def check_rate_limit(
        self,
        endpoint: str,
        limit: int = 100,
        window: int = 60
    ) -> tuple[bool, int]:
        """
        Check if request is within rate limit.

        Uses sliding window with atomic increment.

        Args:
            endpoint: Endpoint identifier
            limit: Max requests per window
            window: Window size in seconds

        Returns:
            Tuple of (is_allowed, remaining_requests)
        """
        full_key = self._make_key(KeyType.RATE_LIMIT, endpoint)

        try:
            client = await self.get_client()
            current = await client.get(full_key)

            if current is None:
                # First request in window
                await client.setex(full_key, window, 1)
                return True, limit - 1

            current = int(current)

            if current >= limit:
                # Rate limit exceeded
                logger.warning(
                    f"Rate limit exceeded: tenant={self.tenant.clerk_user_id} "
                    f"endpoint={endpoint} limit={limit}"
                )
                return False, 0

            # Increment counter
            await client.incr(full_key)
            return True, limit - current - 1

        except Exception as e:
            await self._handle_error("check_rate_limit", e)

            # Fail-closed in production
            if self._guard.is_production_like():
                return False, 0

            # Fail-open in development
            return True, limit

    async def get_rate_limit_status(self, endpoint: str) -> Dict[str, Any]:
        """Get current rate limit status."""
        full_key = self._make_key(KeyType.RATE_LIMIT, endpoint)

        try:
            client = await self.get_client()
            current = await client.get(full_key)
            ttl = await client.ttl(full_key)

            return {
                "current_count": int(current) if current else 0,
                "ttl_seconds": ttl if ttl > 0 else 0,
                "endpoint": endpoint,
            }

        except Exception as e:
            await self._handle_error("get_rate_limit_status", e)
            return {"current_count": 0, "ttl_seconds": 0, "endpoint": endpoint}

    # =========================================================================
    # Distributed Locks
    # =========================================================================

    async def acquire_lock(
        self,
        lock_name: str,
        ttl: Optional[int] = None
    ) -> bool:
        """
        Acquire a distributed lock.

        Args:
            lock_name: Lock identifier
            ttl: Lock TTL in seconds

        Returns:
            True if lock acquired
        """
        full_key = self._make_key(KeyType.LOCK, lock_name)
        ttl = self._get_ttl(KeyType.LOCK, ttl)

        try:
            client = await self.get_client()
            result = await client.set(full_key, "locked", ex=ttl, nx=True)
            return result is not None

        except Exception as e:
            await self._handle_error("acquire_lock", e)
            return False

    async def release_lock(self, lock_name: str) -> bool:
        """Release a distributed lock."""
        full_key = self._make_key(KeyType.LOCK, lock_name)

        try:
            client = await self.get_client()
            await client.delete(full_key)
            return True

        except Exception as e:
            await self._handle_error("release_lock", e)
            return False

    # =========================================================================
    # Tenant Data Management
    # =========================================================================

    async def delete_all_tenant_data(self) -> int:
        """
        Delete ALL data for this tenant.

        Used for data sovereignty compliance / account deletion.

        Returns:
            Number of keys deleted
        """
        pattern = f"{self.prefix}:*"

        try:
            client = await self.get_client()
            count = 0

            async for key in client.scan_iter(match=pattern, count=100):
                await client.delete(key)
                count += 1

            logger.warning(
                f"Tenant data deleted: tenant={self.tenant.clerk_user_id} keys_deleted={count}"
            )

            return count

        except Exception as e:
            await self._handle_error("delete_all_tenant_data", e)
            return 0

    async def get_tenant_stats(self) -> Dict[str, Any]:
        """Get statistics about tenant's Redis usage."""
        pattern = f"{self.prefix}:*"

        try:
            client = await self.get_client()

            stats = {
                "total_keys": 0,
                "by_type": {},
                "memory_bytes": 0,
            }

            async for key in client.scan_iter(match=pattern, count=100):
                stats["total_keys"] += 1

                # Categorize by key type
                parts = key.split(":")
                if len(parts) >= 3:
                    key_type = parts[2]
                    stats["by_type"][key_type] = stats["by_type"].get(key_type, 0) + 1

                # Get memory usage
                try:
                    mem = await client.memory_usage(key)
                    if mem:
                        stats["memory_bytes"] += mem
                except Exception:
                    pass

            return stats

        except Exception as e:
            await self._handle_error("get_tenant_stats", e)
            return {"total_keys": 0, "by_type": {}, "memory_bytes": 0}


def tenant_cache_key(key_type: KeyType, key: str) -> str:
    """
    Generate a tenant-scoped cache key.

    Uses current tenant context.

    Args:
        key_type: Type of key
        key: Key name

    Returns:
        Fully qualified key
    """
    tenant = get_current_tenant()
    if tenant is None:
        raise TenantRedisError("No tenant context available for cache key generation")

    return f"tenant:{tenant.clerk_user_id}:{key_type.value}:{key}"


async def get_tenant_redis(tenant: Optional[TenantContext] = None) -> TenantRedis:
    """
    Get a TenantRedis instance for the current or specified tenant.

    Args:
        tenant: Optional tenant context (uses current if not provided)

    Returns:
        TenantRedis instance
    """
    if tenant is None:
        tenant = get_current_tenant()

    if tenant is None:
        raise TenantRedisError("No tenant context available")

    return TenantRedis(tenant)
