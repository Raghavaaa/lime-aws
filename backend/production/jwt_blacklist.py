"""
JWT Blacklist - Zero-Trust Token Revocation
============================================

Implements JTI (JWT ID) validation for token revocation.

Use cases:
1. Lawyer's laptop stolen → Revoke all their tokens
2. Password changed → Revoke previous tokens
3. Account compromised → Immediate lockout
4. Logout → Invalidate session token

Storage: Redis (fast lookup, TTL-based cleanup)

Key format: blacklist:jti:{jti}
TTL: Same as JWT expiry (automatic cleanup)
"""

import os
import logging
from datetime import datetime, timedelta
from typing import Optional, Set
import hashlib

logger = logging.getLogger(__name__)

# Redis key prefix for blacklisted tokens
BLACKLIST_PREFIX = "jwt:blacklist"

# Default TTL matches typical JWT expiry (24 hours)
DEFAULT_TTL_SECONDS = 86400


class JWTBlacklist:
    """
    Redis-backed JWT blacklist for token revocation.

    Supports:
    - Individual token revocation (by JTI)
    - User-wide revocation (all tokens for a user)
    - Tenant-wide revocation (all tokens for a tenant)
    """

    def __init__(self, redis_client):
        """
        Initialize JWT blacklist.

        Args:
            redis_client: Redis async client
        """
        self.redis = redis_client

    async def add_token(
        self,
        jti: str,
        expires_at: Optional[datetime] = None,
        reason: str = "revoked",
        user_id: Optional[str] = None,
    ) -> bool:
        """
        Add a token to the blacklist.

        Args:
            jti: JWT ID (unique token identifier)
            expires_at: When the token expires (for TTL calculation)
            reason: Reason for revocation
            user_id: Optional user ID for logging

        Returns:
            True if added successfully
        """
        try:
            key = f"{BLACKLIST_PREFIX}:jti:{jti}"

            # Calculate TTL
            if expires_at:
                ttl = int((expires_at - datetime.utcnow()).total_seconds())
                ttl = max(ttl, 60)  # Minimum 1 minute
            else:
                ttl = DEFAULT_TTL_SECONDS

            # Store revocation info
            value = f"{reason}:{datetime.utcnow().isoformat()}"
            await self.redis.setex(key, ttl, value)

            logger.info(
                f"JWT blacklisted: jti={jti[:16]}... reason={reason} "
                f"user={user_id} ttl={ttl}s"
            )

            return True

        except Exception as e:
            logger.error(f"Failed to blacklist JWT: {e}")
            return False

    async def is_blacklisted(self, jti: str) -> bool:
        """
        Check if a token is blacklisted.

        Args:
            jti: JWT ID to check

        Returns:
            True if token is blacklisted
        """
        try:
            key = f"{BLACKLIST_PREFIX}:jti:{jti}"
            result = await self.redis.exists(key)
            return result > 0

        except Exception as e:
            logger.error(f"Failed to check JWT blacklist: {e}")
            # Fail CLOSED - treat as blacklisted if check fails
            # This is the secure default
            return True

    async def revoke_user_tokens(
        self,
        user_id: str,
        reason: str = "user_revoked",
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
    ) -> bool:
        """
        Revoke all tokens for a user.

        This works by storing a "revoked_after" timestamp.
        All tokens issued before this timestamp are invalid.

        Args:
            user_id: Clerk user ID
            reason: Reason for revocation
            ttl_seconds: How long to keep the revocation

        Returns:
            True if revocation recorded
        """
        try:
            key = f"{BLACKLIST_PREFIX}:user:{user_id}"
            value = f"{datetime.utcnow().isoformat()}:{reason}"
            await self.redis.setex(key, ttl_seconds, value)

            logger.warning(
                f"All tokens revoked for user: user_id={user_id} reason={reason}"
            )

            return True

        except Exception as e:
            logger.error(f"Failed to revoke user tokens: {e}")
            return False

    async def is_user_revoked(
        self,
        user_id: str,
        token_issued_at: datetime,
    ) -> bool:
        """
        Check if user tokens issued at a certain time are revoked.

        Args:
            user_id: Clerk user ID
            token_issued_at: When the token was issued (iat claim)

        Returns:
            True if tokens issued at that time are revoked
        """
        try:
            key = f"{BLACKLIST_PREFIX}:user:{user_id}"
            value = await self.redis.get(key)

            if not value:
                return False

            # Parse revocation timestamp
            revoked_at_str = value.split(":")[0]
            revoked_at = datetime.fromisoformat(revoked_at_str)

            # Token is revoked if it was issued before the revocation
            return token_issued_at < revoked_at

        except Exception as e:
            logger.error(f"Failed to check user revocation: {e}")
            # Fail CLOSED
            return True

    async def revoke_tenant_tokens(
        self,
        tenant_id: str,
        reason: str = "tenant_revoked",
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
    ) -> bool:
        """
        Revoke all tokens for a tenant (law firm).

        Use cases:
        - Firm-wide security incident
        - Subscription cancellation
        - Data sovereignty kill-switch

        Args:
            tenant_id: Tenant ID
            reason: Reason for revocation
            ttl_seconds: How long to keep the revocation

        Returns:
            True if revocation recorded
        """
        try:
            key = f"{BLACKLIST_PREFIX}:tenant:{tenant_id}"
            value = f"{datetime.utcnow().isoformat()}:{reason}"
            await self.redis.setex(key, ttl_seconds, value)

            logger.critical(
                f"TENANT-WIDE TOKEN REVOCATION: tenant_id={tenant_id} reason={reason}"
            )

            return True

        except Exception as e:
            logger.error(f"Failed to revoke tenant tokens: {e}")
            return False

    async def get_blacklist_stats(self) -> dict:
        """Get blacklist statistics."""
        try:
            # Count blacklisted JTIs
            jti_pattern = f"{BLACKLIST_PREFIX}:jti:*"
            jti_count = 0
            async for _ in self.redis.scan_iter(match=jti_pattern):
                jti_count += 1

            # Count user revocations
            user_pattern = f"{BLACKLIST_PREFIX}:user:*"
            user_count = 0
            async for _ in self.redis.scan_iter(match=user_pattern):
                user_count += 1

            # Count tenant revocations
            tenant_pattern = f"{BLACKLIST_PREFIX}:tenant:*"
            tenant_count = 0
            async for _ in self.redis.scan_iter(match=tenant_pattern):
                tenant_count += 1

            return {
                "blacklisted_tokens": jti_count,
                "revoked_users": user_count,
                "revoked_tenants": tenant_count,
            }

        except Exception as e:
            logger.error(f"Failed to get blacklist stats: {e}")
            return {"error": str(e)}


# Singleton instance
_blacklist: Optional[JWTBlacklist] = None


def get_jwt_blacklist(redis_client=None) -> JWTBlacklist:
    """Get or create JWT blacklist instance."""
    global _blacklist

    if _blacklist is None and redis_client:
        _blacklist = JWTBlacklist(redis_client)

    if _blacklist is None:
        raise RuntimeError("JWT blacklist not initialized. Call with redis_client first.")

    return _blacklist


async def add_to_blacklist(
    jti: str,
    expires_at: Optional[datetime] = None,
    reason: str = "revoked",
    user_id: Optional[str] = None,
) -> bool:
    """Convenience function to add token to blacklist."""
    blacklist = get_jwt_blacklist()
    return await blacklist.add_token(jti, expires_at, reason, user_id)


async def is_blacklisted(jti: str) -> bool:
    """Convenience function to check if token is blacklisted."""
    blacklist = get_jwt_blacklist()
    return await blacklist.is_blacklisted(jti)
