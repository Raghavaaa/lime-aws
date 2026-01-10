"""
Redis Cache Layer - Optimized for 10K+ users
=============================================

SOVEREIGN LEGAL INFRASTRUCTURE: Pattern I - Volatile Performance Layer
----------------------------------------------------------------------
This module implements the VOLATILE PERFORMANCE LAYER.

Properties:
- Purpose: Performance optimization ONLY
- Legal significance: ZERO
- Deletion policy: Safe to clear (TTL-based)
- Backup required: NO
- Court discoverable: NO (not evidentiary)
- Examples: Session cache, rate limits, API response cache
- If it dies: Performance degrades but business continues

NEVER store legally significant data here.
Use LegalIdempotencyVault for permanent legal records.
"""
import os
import json
import logging
import hashlib
from typing import Optional, Any, Union
from functools import wraps
import redis.asyncio as redis

logger = logging.getLogger(__name__)

_redis_client: Optional[redis.Redis] = None

# Cache TTL settings (in seconds)
# All data here is ephemeral - no legal significance
CACHE_TTL = {
    "lawyer_profile": 3600,      # 1 hour
    "templates": 14400,          # 4 hours
    "research_result": 1800,     # 30 minutes
    "file_metadata": 7200,       # 2 hours
    "session": 86400,            # 24 hours
    "rate_limit": 60,            # 1 minute
    "default": 900,              # 15 minutes
}


def get_redis_url() -> str:
    """Get Redis connection URL."""
    return os.getenv("REDIS_URL", "redis://localhost:6379/0")


def get_redis_client() -> Optional[redis.Redis]:
    """
    Get Redis client (synchronous getter for initialization).

    Use this when you need the client reference for VolatilePerformanceLayer
    initialization during app startup.

    Returns:
        Redis client instance or None if not initialized
    """
    global _redis_client
    if _redis_client is None:
        try:
            _redis_client = redis.from_url(
                get_redis_url(),
                encoding="utf-8",
                decode_responses=True,
                max_connections=50,
            )
            logger.info("Redis client initialized (VolatilePerformanceLayer)")
        except Exception as e:
            logger.warning(f"Failed to initialize Redis client: {e}")
            return None
    return _redis_client


async def get_redis() -> redis.Redis:
    """Get Redis client (singleton)."""
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(
            get_redis_url(),
            encoding="utf-8",
            decode_responses=True,
            max_connections=50,
        )
        logger.info("Redis client initialized")
    return _redis_client


async def close_redis():
    """Close Redis connection."""
    global _redis_client
    if _redis_client:
        await _redis_client.close()
        _redis_client = None
        logger.info("Redis client closed")


async def health_check() -> dict:
    """Check Redis connection health."""
    try:
        client = await get_redis()
        await client.ping()
        info = await client.info("clients")
        return {
            "status": "healthy",
            "connected_clients": info.get("connected_clients", 0)
        }
    except Exception as e:
        logger.error(f"Redis health check failed: {e}")
        return {"status": "unhealthy", "error": str(e)}


def cache_key(*args, prefix: str = "cache") -> str:
    """Generate a cache key from arguments."""
    key_data = ":".join(str(arg) for arg in args)
    key_hash = hashlib.md5(key_data.encode()).hexdigest()[:16]
    return f"{prefix}:{key_hash}"


async def get_cached(key: str) -> Optional[Any]:
    """Get value from cache."""
    try:
        client = await get_redis()
        value = await client.get(key)
        if value:
            return json.loads(value)
        return None
    except Exception as e:
        logger.warning(f"Cache get failed for {key}: {e}")
        return None


async def set_cached(key: str, value: Any, ttl: Optional[int] = None) -> bool:
    """Set value in cache."""
    try:
        client = await get_redis()
        ttl = ttl or CACHE_TTL["default"]
        await client.setex(key, ttl, json.dumps(value, default=str))
        return True
    except Exception as e:
        logger.warning(f"Cache set failed for {key}: {e}")
        return False


async def delete_cached(key: str) -> bool:
    """Delete value from cache."""
    try:
        client = await get_redis()
        await client.delete(key)
        return True
    except Exception as e:
        logger.warning(f"Cache delete failed for {key}: {e}")
        return False


async def delete_pattern(pattern: str) -> int:
    """Delete all keys matching pattern."""
    try:
        client = await get_redis()
        keys = []
        async for key in client.scan_iter(match=pattern):
            keys.append(key)
        if keys:
            await client.delete(*keys)
        return len(keys)
    except Exception as e:
        logger.warning(f"Cache delete pattern failed for {pattern}: {e}")
        return 0


# Decorator for caching function results
def cached(prefix: str, ttl: Optional[int] = None):
    """Decorator to cache function results."""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Generate cache key from function name and arguments
            key = cache_key(func.__name__, *args, *kwargs.values(), prefix=prefix)

            # Try to get from cache
            result = await get_cached(key)
            if result is not None:
                logger.debug(f"Cache hit for {key}")
                return result

            # Execute function and cache result
            result = await func(*args, **kwargs)
            if result is not None:
                await set_cached(key, result, ttl or CACHE_TTL.get(prefix, CACHE_TTL["default"]))
                logger.debug(f"Cache miss, stored {key}")

            return result
        return wrapper
    return decorator


# Rate limiting utilities
async def check_rate_limit(identifier: str, limit: int = 100, window: int = 60) -> tuple[bool, int]:
    """
    Check if request is within rate limit.
    Returns (is_allowed, remaining_requests)
    """
    try:
        client = await get_redis()
        key = f"rate_limit:{identifier}"

        current = await client.get(key)
        if current is None:
            await client.setex(key, window, 1)
            return True, limit - 1

        current = int(current)
        if current >= limit:
            return False, 0

        await client.incr(key)
        return True, limit - current - 1
    except Exception as e:
        logger.warning(f"Rate limit check failed: {e}")
        return True, limit  # Fail open


async def get_rate_limit_info(identifier: str) -> dict:
    """Get rate limit info for identifier."""
    try:
        client = await get_redis()
        key = f"rate_limit:{identifier}"
        current = await client.get(key)
        ttl = await client.ttl(key)
        return {
            "used": int(current) if current else 0,
            "reset_in": max(0, ttl),
        }
    except Exception as e:
        logger.warning(f"Rate limit info failed: {e}")
        return {"used": 0, "reset_in": 60}


# Session management
async def set_session(session_id: str, data: dict, ttl: int = 86400) -> bool:
    """Store session data."""
    key = f"session:{session_id}"
    return await set_cached(key, data, ttl)


async def get_session(session_id: str) -> Optional[dict]:
    """Get session data."""
    key = f"session:{session_id}"
    return await get_cached(key)


async def delete_session(session_id: str) -> bool:
    """Delete session."""
    key = f"session:{session_id}"
    return await delete_cached(key)


# Lawyer profile caching
async def cache_lawyer_profile(lawyer_id: str, profile: dict) -> bool:
    """Cache lawyer profile."""
    key = f"lawyer:{lawyer_id}"
    return await set_cached(key, profile, CACHE_TTL["lawyer_profile"])


async def get_cached_lawyer_profile(lawyer_id: str) -> Optional[dict]:
    """Get cached lawyer profile."""
    key = f"lawyer:{lawyer_id}"
    return await get_cached(key)


async def invalidate_lawyer_profile(lawyer_id: str) -> bool:
    """Invalidate lawyer profile cache."""
    key = f"lawyer:{lawyer_id}"
    return await delete_cached(key)
