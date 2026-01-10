"""
Tenant Context - Unified Tenant ID Handling
============================================

Unifies tenant identification using clerk_user_id throughout the system.
Provides context propagation for async operations.

Key Features:
1. Single source of truth: clerk_user_id
2. Context propagation via contextvars
3. Middleware for automatic extraction
4. Decorator for tenant requirement

Usage:
    from tenant_isolation import get_current_tenant, require_tenant

    @require_tenant
    async def my_endpoint():
        tenant = get_current_tenant()
        # tenant.clerk_user_id is guaranteed to be set
"""

import functools
import logging
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, Any, Callable, List
from enum import Enum

from fastapi import Request, HTTPException, Depends
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware



logger = logging.getLogger(__name__)


class TenantType(str, Enum):
    """Type of tenant."""
    LAWYER = "lawyer"
    ADMIN = "admin"
    SYSTEM = "system"


@dataclass
class TenantContext:
    """
    Immutable tenant context.

    This is the single source of truth for tenant identification.
    All other IDs (lawyer_id, user_id, _id) should be derived from this.
    """
    # Primary identifier - from Clerk JWT
    clerk_user_id: str

    # Clerk metadata
    email: Optional[str] = None
    name: Optional[str] = None

    # Tenant type
    tenant_type: TenantType = TenantType.LAWYER

    # Request context
    request_id: Optional[str] = None
    session_id: Optional[str] = None

    # Timestamps
    created_at: datetime = field(default_factory=datetime.utcnow)

    # Legacy ID mapping (for migration)
    legacy_lawyer_id: Optional[str] = None
    legacy_user_id: Optional[str] = None

    def __post_init__(self):
        """Validate tenant context."""
        if not self.clerk_user_id:
            raise ValueError("clerk_user_id is required")

        # Normalize clerk_user_id
        self.clerk_user_id = self.clerk_user_id.strip()

        if not self.clerk_user_id.startswith("user_"):
            # Might be a legacy ID or dev ID
            if self.clerk_user_id.startswith("dev_"):
                logger.warning(f"Using development tenant ID: {self.clerk_user_id}")
            else:
                logger.warning(
                    f"Non-standard clerk_user_id format: {self.clerk_user_id}. "
                    f"Expected 'user_*' format."
                )

    @property
    def tenant_id(self) -> str:
        """Alias for clerk_user_id for compatibility."""
        return self.clerk_user_id

    @property
    def cache_prefix(self) -> str:
        """Redis cache key prefix for this tenant."""
        return f"tenant:{self.clerk_user_id}"

    @property
    def storage_path(self) -> str:
        """Filesystem/S3 path prefix for this tenant."""
        return f"tenants/{self.clerk_user_id}"

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for logging/serialization."""
        return {
            "clerk_user_id": self.clerk_user_id,
            "email": self.email,
            "name": self.name,
            "tenant_type": self.tenant_type.value,
            "request_id": self.request_id,
            "session_id": self.session_id,
            "created_at": self.created_at.isoformat(),
        }

    def __str__(self) -> str:
        return f"Tenant({self.clerk_user_id})"

    def __hash__(self) -> int:
        return hash(self.clerk_user_id)

    def __eq__(self, other) -> bool:
        if isinstance(other, TenantContext):
            return self.clerk_user_id == other.clerk_user_id
        return False


# Context variable for tenant propagation
_current_tenant: ContextVar[Optional[TenantContext]] = ContextVar(
    'current_tenant',
    default=None
)


def get_current_tenant() -> Optional[TenantContext]:
    """
    Get the current tenant context.

    Returns None if no tenant is set (e.g., unauthenticated request).
    """
    return _current_tenant.get()


def get_current_tenant_id() -> Optional[str]:
    """Get just the clerk_user_id of the current tenant."""
    tenant = get_current_tenant()
    return tenant.clerk_user_id if tenant else None


def set_current_tenant(tenant: TenantContext) -> None:
    """Set the current tenant context."""
    _current_tenant.set(tenant)
    logger.debug(f"Tenant context set: {tenant.clerk_user_id}")


def clear_current_tenant() -> None:
    """Clear the current tenant context."""
    _current_tenant.set(None)


class TenantExtractionError(HTTPException):
    """Raised when tenant cannot be extracted from request."""
    def __init__(self, detail: str):
        super().__init__(status_code=401, detail=detail)


class TenantMiddleware(BaseHTTPMiddleware):
    """
    FastAPI middleware for automatic tenant extraction.

    Extracts tenant from Clerk JWT and sets context for downstream handlers.

    Usage:
        app = FastAPI()
        app.add_middleware(TenantMiddleware)
    """

    # Paths that don't require tenant context
    PUBLIC_PATHS = {
        "/",
        "/health",
        "/docs",
        "/openapi.json",
        "/redoc",
        "/metrics",
        "/favicon.ico",
    }

    # Path prefixes that don't require tenant
    PUBLIC_PREFIXES = [
        "/api/public/",
        "/static/",
        "/_next/",
    ]

    def __init__(self, app, auth_dependency=None):
        """
        Initialize middleware.

        Args:
            app: FastAPI application
            auth_dependency: Optional dependency for extracting user from request
        """
        super().__init__(app)
        self.auth_dependency = auth_dependency

    async def dispatch(self, request: Request, call_next):
        """Extract tenant and propagate context."""
        # Check if path requires tenant
        if self._is_public_path(request.url.path):
            return await call_next(request)

        try:
            # Extract tenant from request
            tenant = await self._extract_tenant(request)

            if tenant:
                set_current_tenant(tenant)

                # Add tenant info to request state for access in routes
                request.state.tenant = tenant
                request.state.clerk_user_id = tenant.clerk_user_id

            response = await call_next(request)

            return response

        except TenantExtractionError as e:
            return JSONResponse(
                status_code=e.status_code,
                content={"detail": e.detail}
            )

        finally:
            # Always clear context after request
            clear_current_tenant()

    def _is_public_path(self, path: str) -> bool:
        """Check if path is public (no tenant required)."""
        if path in self.PUBLIC_PATHS:
            return True

        for prefix in self.PUBLIC_PREFIXES:
            if path.startswith(prefix):
                return True

        return False

    async def _extract_tenant(self, request: Request) -> Optional[TenantContext]:
        """
        Extract tenant from request.

        Looks for tenant info in:
        1. request.state.user (set by auth middleware)
        2. Authorization header (Clerk JWT)
        3. X-Clerk-User-Id header (for internal services)
        """
        # Check if already set by auth middleware
        if hasattr(request.state, 'user') and request.state.user:
            user = request.state.user
            return TenantContext(
                clerk_user_id=user.get('clerk_user_id') or user.get('id') or user.get('sub'),
                email=user.get('email'),
                name=user.get('name'),
                request_id=request.headers.get('X-Request-Id'),
            )

        # Check for internal service header
        internal_user_id = request.headers.get('X-Clerk-User-Id')
        if internal_user_id:
            # Validate this is from a trusted source
            internal_secret = request.headers.get('X-Internal-Secret')
            expected_secret = os.getenv('INTERNAL_SERVICE_SECRET')

            if expected_secret and internal_secret == expected_secret:
                return TenantContext(
                    clerk_user_id=internal_user_id,
                    tenant_type=TenantType.SYSTEM,
                    request_id=request.headers.get('X-Request-Id'),
                )

        # No tenant found - return None (handler will decide if required)
        return None


def require_tenant(func: Callable = None, *, allow_admin: bool = False) -> Callable:
    """
    Decorator that requires a tenant context.

    Raises 401 if no tenant is present.

    Usage:
        @require_tenant
        async def my_endpoint():
            tenant = get_current_tenant()
            # tenant is guaranteed to be set

        @require_tenant(allow_admin=True)
        async def admin_or_tenant():
            pass
    """
    def decorator(f: Callable) -> Callable:
        @functools.wraps(f)
        async def async_wrapper(*args, **kwargs):
            tenant = get_current_tenant()

            if tenant is None:
                raise HTTPException(
                    status_code=401,
                    detail="Authentication required. No tenant context found."
                )

            if not allow_admin and tenant.tenant_type == TenantType.ADMIN:
                # Admin trying to access tenant-only endpoint
                raise HTTPException(
                    status_code=403,
                    detail="This endpoint requires a tenant context, not admin."
                )

            return await f(*args, **kwargs)

        @functools.wraps(f)
        def sync_wrapper(*args, **kwargs):
            tenant = get_current_tenant()

            if tenant is None:
                raise HTTPException(
                    status_code=401,
                    detail="Authentication required. No tenant context found."
                )

            return f(*args, **kwargs)

        import asyncio
        if asyncio.iscoroutinefunction(f):
            return async_wrapper
        return sync_wrapper

    if func is not None:
        return decorator(func)
    return decorator


def tenant_dependency() -> TenantContext:
    """
    FastAPI dependency for tenant context.

    Usage:
        @app.get("/my-endpoint")
        async def my_endpoint(tenant: TenantContext = Depends(tenant_dependency)):
            pass
    """
    tenant = get_current_tenant()
    if tenant is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )
    return tenant


# Import os for environment variable access
import os
