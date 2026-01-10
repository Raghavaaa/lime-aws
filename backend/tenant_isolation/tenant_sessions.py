"""
Tenant Sessions - Centralized Redis Session Management
=======================================================

Replaces in-memory session stores in:
- security_compliance.py
- research_v2.py
- research_3.py
- research_gen.py

Key Features:
1. TTL-based session expiration
2. Automatic tenant scoping
3. Session revocation support
4. Audit logging

Usage:
    from tenant_isolation import get_session_manager

    session_mgr = await get_session_manager()
    session = await session_mgr.create_session("research_v2", {"phase": "Q1"})
    data = await session_mgr.get_session(session.session_id)
    await session_mgr.revoke_session(session.session_id)
"""

import uuid
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from typing import Any, Dict, Optional, List
from enum import Enum

from .tenant_context import get_current_tenant, TenantContext
from .tenant_redis import TenantRedis, get_tenant_redis, KeyType



logger = logging.getLogger(__name__)


class SessionType(str, Enum):
    """Types of sessions with different TTLs."""
    AUTH = "auth"                    # Auth session: 24 hours
    RESEARCH_V2 = "research_v2"      # Research v2 consultation: 4 hours
    RESEARCH_V3 = "research_v3"      # TCRE session: 4 hours
    RESEARCH_GEN = "research_gen"    # Research gen session: 4 hours
    CONSULTATION = "consultation"    # Consultation session: 2 hours
    UPLOAD = "upload"                # Upload session: 1 hour


# TTLs in seconds
SESSION_TTLS = {
    SessionType.AUTH: 86400,         # 24 hours
    SessionType.RESEARCH_V2: 14400,  # 4 hours
    SessionType.RESEARCH_V3: 14400,  # 4 hours
    SessionType.RESEARCH_GEN: 14400, # 4 hours
    SessionType.CONSULTATION: 7200,  # 2 hours
    SessionType.UPLOAD: 3600,        # 1 hour
}


@dataclass
class TenantSession:
    """
    A tenant session with metadata.
    """
    session_id: str
    session_type: SessionType
    tenant_id: str
    data: Dict[str, Any]
    created_at: datetime = field(default_factory=datetime.utcnow)
    last_accessed: datetime = field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None
    revoked: bool = False

    def __post_init__(self):
        if self.expires_at is None:
            ttl = SESSION_TTLS.get(self.session_type, 3600)
            self.expires_at = self.created_at + timedelta(seconds=ttl)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for Redis storage."""
        return {
            "session_id": self.session_id,
            "session_type": self.session_type.value,
            "tenant_id": self.tenant_id,
            "data": self.data,
            "created_at": self.created_at.isoformat(),
            "last_accessed": self.last_accessed.isoformat(),
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "revoked": self.revoked,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TenantSession':
        """Create from dictionary."""
        return cls(
            session_id=data["session_id"],
            session_type=SessionType(data["session_type"]),
            tenant_id=data["tenant_id"],
            data=data.get("data", {}),
            created_at=datetime.fromisoformat(data["created_at"]),
            last_accessed=datetime.fromisoformat(data["last_accessed"]),
            expires_at=datetime.fromisoformat(data["expires_at"]) if data.get("expires_at") else None,
            revoked=data.get("revoked", False),
        )

    def is_valid(self) -> bool:
        """Check if session is still valid."""
        if self.revoked:
            return False
        if self.expires_at and datetime.utcnow() > self.expires_at:
            return False
        return True


class TenantSessionManager:
    """
    Centralized session management with Redis backend.

    Replaces all in-memory session stores.
    """

    # Redis key prefix for revoked sessions
    REVOKED_KEY = "revoked_sessions"

    def __init__(self, tenant: TenantContext, redis: TenantRedis):
        """
        Initialize session manager.

        Args:
            tenant: Tenant context
            redis: Tenant Redis client
        """
        self.tenant = tenant
        self.redis = redis

    def _generate_session_id(self, session_type: SessionType) -> str:
        """Generate unique session ID."""
        timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        unique = uuid.uuid4().hex[:8]
        return f"{session_type.value}_{timestamp}_{unique}"

    def _session_key(self, session_id: str) -> str:
        """Generate Redis key for session."""
        return f"session:{session_id}"

    async def create_session(
        self,
        session_type: SessionType,
        data: Dict[str, Any],
        ttl: Optional[int] = None,
        session_id: Optional[str] = None
    ) -> TenantSession:
        """
        Create a new session.

        Args:
            session_type: Type of session
            data: Session data
            ttl: Optional custom TTL in seconds
            session_id: Optional custom session ID

        Returns:
            Created session
        """
        if session_id is None:
            session_id = self._generate_session_id(session_type)

        if ttl is None:
            ttl = SESSION_TTLS.get(session_type, 3600)

        session = TenantSession(
            session_id=session_id,
            session_type=session_type,
            tenant_id=self.tenant.clerk_user_id,
            data=data,
            expires_at=datetime.utcnow() + timedelta(seconds=ttl),
        )

        # Store in Redis
        await self.redis.session_set(
            session_id=session_id,
            data=session.to_dict(),
            ttl=ttl
        )

        logger.debug(
            f"Session created: tenant={self.tenant.clerk_user_id} "
            f"session_id={session_id} type={session_type.value}"
        )

        return session

    async def get_session(
        self,
        session_id: str,
        update_access_time: bool = True
    ) -> Optional[TenantSession]:
        """
        Get a session by ID.

        Validates tenant ownership and expiration.

        Args:
            session_id: Session identifier
            update_access_time: Whether to update last_accessed

        Returns:
            Session if valid, None otherwise
        """
        data = await self.redis.session_get(session_id)

        if data is None:
            return None

        try:
            session = TenantSession.from_dict(data)
        except (KeyError, ValueError) as e:
            logger.warning(f"Invalid session data for {session_id}: {e}")
            return None

        # Validate tenant ownership
        if session.tenant_id != self.tenant.clerk_user_id:
            logger.warning(
                f"Session tenant mismatch: {session.tenant_id} != {self.tenant.clerk_user_id}"
            )

            return None

        # Check if valid
        if not session.is_valid():
            return None

        # Update access time
        if update_access_time:
            session.last_accessed = datetime.utcnow()
            await self.redis.session_set(
                session_id=session_id,
                data=session.to_dict(),
                ttl=SESSION_TTLS.get(session.session_type, 3600)
            )

        return session

    async def update_session(
        self,
        session_id: str,
        data: Dict[str, Any],
        merge: bool = True
    ) -> Optional[TenantSession]:
        """
        Update session data.

        Args:
            session_id: Session identifier
            data: New data
            merge: If True, merge with existing data; if False, replace

        Returns:
            Updated session or None if not found
        """
        session = await self.get_session(session_id, update_access_time=False)

        if session is None:
            return None

        if merge:
            session.data.update(data)
        else:
            session.data = data

        session.last_accessed = datetime.utcnow()

        ttl = SESSION_TTLS.get(session.session_type, 3600)
        await self.redis.session_set(
            session_id=session_id,
            data=session.to_dict(),
            ttl=ttl
        )

        return session

    async def revoke_session(self, session_id: str) -> bool:
        """
        Revoke a session.

        Marks session as revoked and deletes from Redis.
        Keeps record in revoked set for audit.

        Args:
            session_id: Session to revoke

        Returns:
            True if revoked successfully
        """
        session = await self.get_session(session_id, update_access_time=False)

        if session is None:
            return False

        # Mark as revoked in audit log
        session.revoked = True

        # Delete from Redis
        await self.redis.session_delete(session_id)

        # Add to revoked set (with TTL for cleanup)
        revoked_key = f"revoked:{session_id}"
        await self.redis.cache_set(
            key=revoked_key,
            value={
                "session_id": session_id,
                "revoked_at": datetime.utcnow().isoformat(),
                "tenant_id": self.tenant.clerk_user_id,
            },
            ttl=86400 * 7  # Keep revocation record for 7 days
        )

        logger.info(f"Session revoked: tenant={self.tenant.clerk_user_id} session_id={session_id}")

        return True

    async def is_revoked(self, session_id: str) -> bool:
        """Check if a session has been revoked."""
        revoked_key = f"revoked:{session_id}"
        data = await self.redis.cache_get(revoked_key)
        return data is not None

    async def list_sessions(
        self,
        session_type: Optional[SessionType] = None
    ) -> List[TenantSession]:
        """
        List all sessions for this tenant.

        Args:
            session_type: Optional filter by type

        Returns:
            List of sessions
        """
        session_ids = await self.redis.session_list()
        sessions = []

        for session_id in session_ids:
            session = await self.get_session(session_id, update_access_time=False)

            if session is None:
                continue

            if session_type and session.session_type != session_type:
                continue

            sessions.append(session)

        return sessions

    async def revoke_all_sessions(
        self,
        session_type: Optional[SessionType] = None
    ) -> int:
        """
        Revoke all sessions for this tenant.

        Args:
            session_type: Optional filter by type

        Returns:
            Number of sessions revoked
        """
        sessions = await self.list_sessions(session_type)
        count = 0

        for session in sessions:
            if await self.revoke_session(session.session_id):
                count += 1

        logger.warning(
            f"All sessions revoked: tenant={self.tenant.clerk_user_id} "
            f"type={session_type.value if session_type else 'all'} count={count}"
        )

        return count

    async def get_session_stats(self) -> Dict[str, Any]:
        """Get session statistics for this tenant."""
        sessions = await self.list_sessions()

        stats = {
            "total": len(sessions),
            "by_type": {},
            "active": 0,
            "revoked": 0,
        }

        for session in sessions:
            type_name = session.session_type.value
            stats["by_type"][type_name] = stats["by_type"].get(type_name, 0) + 1

            if session.is_valid():
                stats["active"] += 1
            else:
                stats["revoked"] += 1

        return stats


# Singleton cache
_session_managers: Dict[str, TenantSessionManager] = {}


async def get_session_manager(
    tenant: Optional[TenantContext] = None
) -> TenantSessionManager:
    """
    Get a TenantSessionManager instance.

    Args:
        tenant: Optional tenant context (uses current if not provided)

    Returns:
        TenantSessionManager instance
    """
    if tenant is None:
        tenant = get_current_tenant()

    if tenant is None:
        raise ValueError("No tenant context available")

    cache_key = tenant.clerk_user_id

    if cache_key not in _session_managers:
        redis = await get_tenant_redis(tenant)
        _session_managers[cache_key] = TenantSessionManager(tenant, redis)

    return _session_managers[cache_key]


# ============================================================================
# Research Session Adapters
# ============================================================================

class ResearchV2Session:
    """
    Adapter for research_v2.py ConsultationSession.

    Replaces in-memory storage with Redis-backed sessions.
    """

    def __init__(self, session: TenantSession):
        self._session = session

    @property
    def session_id(self) -> str:
        return self._session.session_id

    @property
    def lawyer_id(self) -> str:
        return self._session.tenant_id

    @property
    def phase(self) -> str:
        return self._session.data.get("phase", "Q1")

    @phase.setter
    def phase(self, value: str):
        self._session.data["phase"] = value

    @property
    def qa_history(self) -> List[tuple]:
        return self._session.data.get("qa_history", [])

    @qa_history.setter
    def qa_history(self, value: List[tuple]):
        self._session.data["qa_history"] = value

    @property
    def created(self) -> datetime:
        return self._session.created_at


class TCRESession:
    """
    Adapter for research_3.py TCRESession.

    Replaces in-memory storage with Redis-backed sessions.
    """

    def __init__(self, session: TenantSession):
        self._session = session

    @property
    def session_id(self) -> str:
        return self._session.session_id

    @property
    def lawyer_id(self) -> str:
        return self._session.tenant_id

    @property
    def domain(self) -> str:
        return self._session.data.get("domain", "general")

    @property
    def last_intent(self) -> Optional[Dict]:
        return self._session.data.get("last_intent")

    @last_intent.setter
    def last_intent(self, value: Optional[Dict]):
        self._session.data["last_intent"] = value

    @property
    def conversation_history(self) -> List[Dict[str, str]]:
        return self._session.data.get("conversation_history", [])

    @conversation_history.setter
    def conversation_history(self, value: List[Dict[str, str]]):
        self._session.data["conversation_history"] = value

    @property
    def created(self) -> datetime:
        return self._session.created_at


class ResearchGenSession:
    """
    Adapter for research_gen.py ResearchGenSessionWrapper.

    Replaces in-memory storage with Redis-backed sessions.
    """

    def __init__(self, session: TenantSession):
        self._session = session

    @property
    def session_id(self) -> str:
        return self._session.session_id

    @property
    def lawyer_id(self) -> str:
        return self._session.tenant_id

    @property
    def domain(self) -> str:
        return self._session.data.get("domain", "general")

    @property
    def conversation_history(self) -> List[Dict[str, str]]:
        return self._session.data.get("conversation_history", [])

    @conversation_history.setter
    def conversation_history(self, value: List[Dict[str, str]]):
        self._session.data["conversation_history"] = value

    @property
    def engine_state(self) -> Optional[Dict]:
        return self._session.data.get("engine_state")

    @engine_state.setter
    def engine_state(self, value: Optional[Dict]):
        self._session.data["engine_state"] = value

    @property
    def created(self) -> datetime:
        return self._session.created_at
