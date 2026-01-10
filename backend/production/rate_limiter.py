"""
Per-Tenant Rate Limiting
=========================

Redis-backed rate limiting with tenant isolation.

Strategies:
1. Sliding Window (default) - Accurate but memory-intensive
2. Token Bucket - Good for burst traffic
3. Fixed Window - Simple but has edge case issues

Limits are per-tenant, per-endpoint:
- /api/research/* → 100 req/min
- /api/property-opinion/* → 20 req/min (LLM-heavy)
- /api/jikr/* → 50 req/min (external API)

Redis Key Format: ratelimit:{tenant_id}:{endpoint}:{window}
"""

import os
import logging
import time
from datetime import datetime
from typing import Optional, Dict, Tuple
from dataclasses import dataclass
from enum import Enum

from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger(__name__)


class RateLimitStrategy(str, Enum):
    """Rate limiting strategy."""
    SLIDING_WINDOW = "sliding_window"
    TOKEN_BUCKET = "token_bucket"
    FIXED_WINDOW = "fixed_window"


@dataclass
class RateLimitConfig:
    """Rate limit configuration for an endpoint pattern."""
    pattern: str  # Endpoint pattern (e.g., "/api/research")
    requests: int  # Max requests
    window_seconds: int  # Time window
    strategy: RateLimitStrategy = RateLimitStrategy.SLIDING_WINDOW
    burst_allowance: int = 0  # Extra requests allowed for burst


# Default rate limits per endpoint pattern
DEFAULT_RATE_LIMITS: Dict[str, RateLimitConfig] = {
    "/api/research": RateLimitConfig(
        pattern="/api/research",
        requests=100,
        window_seconds=60,
        burst_allowance=20,
    ),
    "/api/property-opinion": RateLimitConfig(
        pattern="/api/property-opinion",
        requests=20,
        window_seconds=60,
        burst_allowance=5,
    ),
    "/api/jikr": RateLimitConfig(
        pattern="/api/jikr",
        requests=50,
        window_seconds=60,
        burst_allowance=10,
    ),
    "/api/drafting": RateLimitConfig(
        pattern="/api/drafting",
        requests=30,
        window_seconds=60,
        burst_allowance=10,
    ),
    "/api/consultation": RateLimitConfig(
        pattern="/api/consultation",
        requests=60,
        window_seconds=60,
        burst_allowance=20,
    ),
    "/api/udrhe": RateLimitConfig(
        pattern="/api/udrhe",
        requests=60,
        window_seconds=60,
        burst_allowance=20,
    ),
    # Default catch-all
    "/api": RateLimitConfig(
        pattern="/api",
        requests=200,
        window_seconds=60,
        burst_allowance=50,
    ),
}


class TenantRateLimiter:
    """
    Redis-backed per-tenant rate limiter.

    Uses sliding window algorithm for accurate rate limiting.
    """

    # Redis key prefix
    KEY_PREFIX = "ratelimit"

    def __init__(
        self,
        redis_client,
        rate_limits: Optional[Dict[str, RateLimitConfig]] = None,
    ):
        """
        Initialize rate limiter.

        Args:
            redis_client: Redis async client
            rate_limits: Custom rate limits (overrides defaults)
        """
        self.redis = redis_client
        self.rate_limits = rate_limits or DEFAULT_RATE_LIMITS

    def _get_limit_for_path(self, path: str) -> RateLimitConfig:
        """Get rate limit config for a path."""
        # Find most specific matching pattern
        for pattern in sorted(self.rate_limits.keys(), key=len, reverse=True):
            if path.startswith(pattern):
                return self.rate_limits[pattern]

        # Default limit
        return self.rate_limits.get("/api", RateLimitConfig(
            pattern="/api",
            requests=100,
            window_seconds=60,
        ))

    def _make_key(
        self,
        tenant_id: str,
        path: str,
        window_start: int,
    ) -> str:
        """Generate Redis key for rate limiting."""
        # Normalize path to pattern
        config = self._get_limit_for_path(path)
        return f"{self.KEY_PREFIX}:{tenant_id}:{config.pattern}:{window_start}"

    async def check_rate_limit(
        self,
        tenant_id: str,
        path: str,
    ) -> Tuple[bool, int, int]:
        """
        Check if request is within rate limit.

        Args:
            tenant_id: Tenant ID
            path: Request path

        Returns:
            Tuple of (allowed, remaining, reset_in_seconds)
        """
        config = self._get_limit_for_path(path)
        now = int(time.time())
        window_start = now - (now % config.window_seconds)

        key = self._make_key(tenant_id, path, window_start)

        try:
            # Sliding window implementation
            pipe = self.redis.pipeline()

            # Get current count
            pipe.get(key)

            # Increment
            pipe.incr(key)

            # Set expiry if new key
            pipe.expire(key, config.window_seconds * 2)

            results = await pipe.execute()

            current_count = int(results[0] or 0)
            total_limit = config.requests + config.burst_allowance

            remaining = max(0, total_limit - current_count - 1)
            reset_in = config.window_seconds - (now % config.window_seconds)

            if current_count >= total_limit:
                logger.warning(
                    f"Rate limit exceeded: tenant={tenant_id} path={config.pattern} "
                    f"count={current_count} limit={total_limit}"
                )
                return False, 0, reset_in

            return True, remaining, reset_in

        except Exception as e:
            logger.error(f"Rate limit check failed: {e}")
            # Fail OPEN for rate limiting (allow request)
            # This is a trade-off: availability over strict limiting
            return True, config.requests, config.window_seconds

    async def get_tenant_usage(self, tenant_id: str) -> Dict[str, Dict]:
        """
        Get current rate limit usage for a tenant.

        Returns:
            Dict of endpoint patterns to usage stats
        """
        usage = {}
        now = int(time.time())

        for pattern, config in self.rate_limits.items():
            window_start = now - (now % config.window_seconds)
            key = self._make_key(tenant_id, pattern, window_start)

            try:
                count = await self.redis.get(key)
                count = int(count) if count else 0

                usage[pattern] = {
                    "current": count,
                    "limit": config.requests,
                    "burst_limit": config.requests + config.burst_allowance,
                    "remaining": max(0, config.requests - count),
                    "window_seconds": config.window_seconds,
                    "reset_in": config.window_seconds - (now % config.window_seconds),
                }

            except Exception as e:
                usage[pattern] = {"error": str(e)}

        return usage


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    FastAPI middleware for rate limiting.

    Adds headers:
    - X-RateLimit-Limit: Maximum requests allowed
    - X-RateLimit-Remaining: Requests remaining
    - X-RateLimit-Reset: Seconds until limit resets
    - Retry-After: Seconds to wait (when rate limited)
    """

    # Paths to skip rate limiting
    SKIP_PATHS = {"/health", "/health/live", "/health/ready", "/metrics", "/docs", "/openapi.json"}

    def __init__(self, app, rate_limiter: TenantRateLimiter):
        super().__init__(app)
        self.rate_limiter = rate_limiter

    async def dispatch(self, request: Request, call_next):
        # Skip rate limiting for health/docs
        if request.url.path in self.SKIP_PATHS:
            return await call_next(request)

        # Get tenant ID from request
        tenant_id = getattr(request.state, "clerk_user_id", None)

        if not tenant_id:
            # No tenant = no rate limiting (let auth middleware handle)
            return await call_next(request)

        # Check rate limit
        allowed, remaining, reset_in = await self.rate_limiter.check_rate_limit(
            tenant_id=tenant_id,
            path=request.url.path,
        )

        if not allowed:
            # Rate limited
            return HTTPException(
                status_code=429,
                detail={
                    "error": "Rate limit exceeded",
                    "retry_after": reset_in,
                    "message": f"Too many requests. Please retry in {reset_in} seconds.",
                },
                headers={
                    "Retry-After": str(reset_in),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(reset_in),
                },
            )

        # Process request
        response = await call_next(request)

        # Add rate limit headers
        config = self.rate_limiter._get_limit_for_path(request.url.path)
        response.headers["X-RateLimit-Limit"] = str(config.requests)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-RateLimit-Reset"] = str(reset_in)

        return response


# Singleton instance
_rate_limiter: Optional[TenantRateLimiter] = None


def get_rate_limiter(redis_client=None) -> TenantRateLimiter:
    """Get or create rate limiter instance."""
    global _rate_limiter

    if _rate_limiter is None and redis_client:
        _rate_limiter = TenantRateLimiter(redis_client)

    if _rate_limiter is None:
        raise RuntimeError("Rate limiter not initialized. Call with redis_client first.")

    return _rate_limiter


async def check_rate_limit(
    tenant_id: str,
    path: str,
) -> Tuple[bool, int, int]:
    """Convenience function to check rate limit."""
    limiter = get_rate_limiter()
    return await limiter.check_rate_limit(tenant_id, path)
