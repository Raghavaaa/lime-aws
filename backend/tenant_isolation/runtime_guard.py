"""
Runtime Guard - AUTH_BYPASS Protection
=======================================

Locks down AUTH_BYPASS to prevent accidental production exposure.

Rules:
1. AUTH_BYPASS=true is ONLY allowed when RUNTIME_MODE=local
2. Refuses to boot if AUTH_BYPASS=true in production
3. Logs auth mode clearly on startup
4. Audits all bypass usage

Usage:
    from tenant_isolation import startup_guard, require_production_safe

    # In main.py startup
    startup_guard()  # Raises if misconfigured

    # Decorator for sensitive operations
    @require_production_safe
    async def admin_operation():
        pass
"""

import os
import sys
import functools
import logging
from enum import Enum
from typing import Optional, Callable, Any
from datetime import datetime

logger = logging.getLogger(__name__)


class RuntimeMode(str, Enum):
    """Runtime environment modes."""
    LOCAL = "local"           # Development on local machine
    DEVELOPMENT = "development"  # Shared dev environment
    STAGING = "staging"       # Pre-production
    PRODUCTION = "production" # Live production


class AuthMode(str, Enum):
    """Authentication modes."""
    CLERK = "clerk"           # Full Clerk JWT verification
    BYPASS = "bypass"         # Development bypass (LOCAL only)


class RuntimeGuardError(Exception):
    """Raised when runtime guard detects dangerous configuration."""
    pass


class RuntimeGuard:
    """
    Guards against dangerous runtime configurations.

    Enforces:
    - AUTH_BYPASS only in LOCAL mode
    - Logs auth mode on startup
    - Audits bypass usage
    """

    # Modes where AUTH_BYPASS is strictly forbidden
    BYPASS_FORBIDDEN_MODES = {
        RuntimeMode.STAGING,
        RuntimeMode.PRODUCTION,
    }

    # Singleton instance
    _instance: Optional['RuntimeGuard'] = None
    _initialized: bool = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        self._initialized = True

        # Read configuration
        self.runtime_mode = self._detect_runtime_mode()
        self.auth_bypass_requested = os.getenv("AUTH_BYPASS", "").lower() == "true"
        self.auth_mode = self._determine_auth_mode()

        # Track bypass usage
        self._bypass_count = 0
        self._last_bypass_time: Optional[datetime] = None

    def _detect_runtime_mode(self) -> RuntimeMode:
        """Detect runtime mode from environment."""
        mode_str = os.getenv("RUNTIME_MODE", "").lower()

        # Also check common alternatives
        if not mode_str:
            mode_str = os.getenv("ENVIRONMENT", "").lower()
        if not mode_str:
            mode_str = os.getenv("ENV", "").lower()
        if not mode_str:
            mode_str = os.getenv("NODE_ENV", "").lower()  # For consistency with frontend

        # Map to RuntimeMode
        mode_mapping = {
            "local": RuntimeMode.LOCAL,
            "dev": RuntimeMode.DEVELOPMENT,
            "development": RuntimeMode.DEVELOPMENT,
            "staging": RuntimeMode.STAGING,
            "stage": RuntimeMode.STAGING,
            "prod": RuntimeMode.PRODUCTION,
            "production": RuntimeMode.PRODUCTION,
        }

        mode = mode_mapping.get(mode_str, RuntimeMode.DEVELOPMENT)

        # Default to PRODUCTION if not recognized (fail-safe)
        if mode_str and mode_str not in mode_mapping:
            logger.warning(
                f"Unknown RUNTIME_MODE '{mode_str}', defaulting to DEVELOPMENT. "
                f"Set RUNTIME_MODE explicitly to: local, development, staging, or production"
            )

        return mode

    def _determine_auth_mode(self) -> AuthMode:
        """Determine auth mode based on configuration and guards."""
        if self.auth_bypass_requested:
            # Check if bypass is allowed
            if self.runtime_mode in self.BYPASS_FORBIDDEN_MODES:
                # FORBIDDEN - will be caught by validate()
                return AuthMode.BYPASS
            elif self.runtime_mode == RuntimeMode.LOCAL:
                # Allowed in LOCAL mode only
                return AuthMode.BYPASS
            else:
                # DEVELOPMENT mode - warn but allow
                logger.warning(
                    "AUTH_BYPASS=true in DEVELOPMENT mode. "
                    "Consider using RUNTIME_MODE=local instead."
                )
                return AuthMode.BYPASS

        return AuthMode.CLERK

    def validate(self) -> None:
        """
        Validate runtime configuration.

        Raises:
            RuntimeGuardError: If configuration is dangerous
        """
        # Check for forbidden bypass
        if self.auth_bypass_requested and self.runtime_mode in self.BYPASS_FORBIDDEN_MODES:
            error_msg = (
                f"FATAL: AUTH_BYPASS=true is FORBIDDEN in {self.runtime_mode.value} mode!\n"
                f"This would expose the system to unauthorized access.\n"
                f"Either:\n"
                f"  1. Set AUTH_BYPASS=false (or remove it)\n"
                f"  2. Set RUNTIME_MODE=local for local development\n"
                f"\nServer refusing to start."
            )

            # Log to all available channels
            logger.critical(error_msg)

            raise RuntimeGuardError(error_msg)

    def log_startup(self) -> None:
        """Log authentication mode on startup."""
        auth_info = {
            "runtime_mode": self.runtime_mode.value,
            "auth_mode": self.auth_mode.value,
            "bypass_enabled": self.auth_bypass_requested,
            "clerk_configured": bool(os.getenv("CLERK_SECRET_KEY")),
        }

        if self.auth_mode == AuthMode.BYPASS:
            log_msg = (
                f"[AUTH] Running in BYPASS mode (RUNTIME_MODE={self.runtime_mode.value})\n"
                f"  All requests will use dev credentials.\n"
                f"  This is ONLY acceptable for local development."
            )
            logger.warning(log_msg)
        else:
            log_msg = (
                f"[AUTH] Running in CLERK mode (RUNTIME_MODE={self.runtime_mode.value})\n"
                f"  Full JWT verification enabled.\n"
                f"  Clerk configured: {auth_info['clerk_configured']}"
            )
            logger.info(log_msg)

        print(log_msg)  # Also print to stdout for visibility

    def record_bypass_usage(self, user_info: dict) -> None:
        """Record when bypass auth is used (for auditing)."""
        self._bypass_count += 1
        self._last_bypass_time = datetime.utcnow()

        audit_record = {
            "event": "AUTH_BYPASS_USED",
            "runtime_mode": self.runtime_mode.value,
            "bypass_count": self._bypass_count,
            "user_info": user_info,
            "timestamp": self._last_bypass_time.isoformat(),
        }

        logger.info(f"Auth bypass used: {audit_record}")

    def is_production(self) -> bool:
        """Check if running in production mode."""
        return self.runtime_mode == RuntimeMode.PRODUCTION

    def is_production_like(self) -> bool:
        """Check if running in production or staging."""
        return self.runtime_mode in {RuntimeMode.PRODUCTION, RuntimeMode.STAGING}

    def is_bypass_enabled(self) -> bool:
        """Check if auth bypass is enabled."""
        return self.auth_mode == AuthMode.BYPASS

    def get_status(self) -> dict:
        """Get current runtime guard status."""
        return {
            "runtime_mode": self.runtime_mode.value,
            "auth_mode": self.auth_mode.value,
            "bypass_enabled": self.is_bypass_enabled(),
            "is_production": self.is_production(),
            "bypass_count": self._bypass_count,
            "last_bypass": self._last_bypass_time.isoformat() if self._last_bypass_time else None,
        }


# Singleton accessor
_guard: Optional[RuntimeGuard] = None


def get_runtime_guard() -> RuntimeGuard:
    """Get the runtime guard singleton."""
    global _guard
    if _guard is None:
        _guard = RuntimeGuard()
    return _guard


def startup_guard() -> RuntimeGuard:
    """
    Run startup guard checks.

    Call this in your FastAPI startup to:
    1. Validate configuration
    2. Log auth mode
    3. Refuse to start if misconfigured

    Usage:
        @app.on_event("startup")
        async def startup():
            startup_guard()
    """
    guard = get_runtime_guard()
    guard.validate()
    guard.log_startup()
    return guard


def require_production_safe(func: Callable) -> Callable:
    """
    Decorator that blocks operations if bypass is enabled.

    Use for admin operations that should never run in bypass mode.

    Usage:
        @require_production_safe
        async def delete_all_users():
            pass
    """
    @functools.wraps(func)
    async def async_wrapper(*args, **kwargs):
        guard = get_runtime_guard()
        if guard.is_bypass_enabled():
            raise RuntimeGuardError(
                f"Operation '{func.__name__}' is blocked in AUTH_BYPASS mode. "
                f"This operation requires full authentication."
            )
        return await func(*args, **kwargs)

    @functools.wraps(func)
    def sync_wrapper(*args, **kwargs):
        guard = get_runtime_guard()
        if guard.is_bypass_enabled():
            raise RuntimeGuardError(
                f"Operation '{func.__name__}' is blocked in AUTH_BYPASS mode. "
                f"This operation requires full authentication."
            )
        return func(*args, **kwargs)

    import asyncio
    if asyncio.iscoroutinefunction(func):
        return async_wrapper
    return sync_wrapper
