"""
RBAC Decorators for FastAPI
Provides @require_role, @require_permission decorators

Roles:
- CEO: Full system access
- ADMIN: Administrative access (view/monitor only)

Usage:
    @router.get("/admin/stats")
    @require_role(Role.CEO, Role.ADMIN)
    async def get_stats(current_user: dict = Depends(get_current_user_with_role)):
        ...

    @router.post("/config")
    @require_permission(Permission.SYSTEM_CONFIG)
    async def update_config(current_user: dict = Depends(get_current_user_with_role)):
        ...
"""
import os
import logging
from functools import wraps
from typing import Union, List, Callable, Any
from fastapi import HTTPException, status, Depends, Request

from rbac.models import Role, Permission, ROLE_PERMISSIONS

logger = logging.getLogger(__name__)


class RBACError(HTTPException):
    """Custom exception for RBAC violations."""
    def __init__(self, detail: str, required: str = None):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": "access_denied",
                "message": detail,
                "required": required
            }
        )


async def get_user_role_from_db(user_id: str) -> dict:
    """
    Fetch user role from database.
    Returns dict with role and permissions.
    """
    from db import get_client

    client = get_client()
    db = client.legalindia
    collection = db.admin_users

    user = await collection.find_one({"user_id": user_id})

    if not user:
        # Deny access for unknown users
        raise RBACError("User not found in admin system", required="valid admin user")

    role_str = user.get("role", Role.ADMIN.value)

    try:
        role = Role(role_str)
    except ValueError:
        role = Role.ADMIN

    permissions = list(p.value for p in ROLE_PERMISSIONS.get(role, set()))

    return {
        "role": role.value,
        "permissions": permissions
    }


async def get_current_user_with_role(
    request: Request,
) -> dict:
    """
    Get current user with role and permissions.
    This is the main dependency for RBAC-protected routes.
    """
    from auth.clerk import verify_clerk_token
    from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

    # Get credentials from header
    security = HTTPBearer(auto_error=False)
    credentials = await security(request)

    # Verify token
    current_user = await verify_clerk_token(credentials, request)

    # Get role from database
    user_id = current_user.get("clerk_user_id") or current_user.get("user_id")
    role_info = await get_user_role_from_db(user_id)

    # Merge user info with role info
    return {
        **current_user,
        "role": role_info["role"],
        "permissions": role_info["permissions"]
    }


def require_role(*allowed_roles: Role):
    """
    Decorator to require specific roles for a route.

    Usage:
        @require_role(Role.CEO, Role.ADMIN)
        async def admin_route(current_user: dict = Depends(get_current_user_with_role)):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Get current_user from kwargs (injected by Depends)
            current_user = kwargs.get("current_user")

            if not current_user:
                raise RBACError("User context not found", required="authentication")

            user_role_str = current_user.get("role", Role.ADMIN.value)

            try:
                user_role = Role(user_role_str)
            except ValueError:
                user_role = Role.ADMIN

            if user_role not in allowed_roles:
                allowed_str = ", ".join(r.value for r in allowed_roles)
                logger.warning(
                    f"Role check failed: user={current_user.get('user_id')}, "
                    f"role={user_role.value}, required={allowed_str}"
                )
                raise RBACError(
                    f"This action requires one of these roles: {allowed_str}",
                    required=allowed_str
                )

            return await func(*args, **kwargs)

        return wrapper

    return decorator


def require_permission(*required_permissions: Permission):
    """
    Decorator to require specific permissions for a route.

    Usage:
        @require_permission(Permission.SYSTEM_CONFIG)
        async def update_config(current_user: dict = Depends(get_current_user_with_role)):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            current_user = kwargs.get("current_user")

            if not current_user:
                raise RBACError("User context not found", required="authentication")

            user_permissions = set(current_user.get("permissions", []))
            required_set = set(p.value for p in required_permissions)

            if not required_set.issubset(user_permissions):
                missing = required_set - user_permissions
                logger.warning(
                    f"Permission check failed: user={current_user.get('user_id')}, "
                    f"missing={missing}"
                )
                raise RBACError(
                    f"Missing required permissions: {', '.join(missing)}",
                    required=", ".join(missing)
                )

            return await func(*args, **kwargs)

        return wrapper

    return decorator


def require_ceo_only():
    """
    Decorator to require CEO role only.

    Usage:
        @require_ceo_only()
        async def ceo_action(current_user: dict = Depends(get_current_user_with_role)):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            current_user = kwargs.get("current_user")

            if not current_user:
                raise RBACError("User context not found", required="authentication")

            user_role_str = current_user.get("role")

            if user_role_str != Role.CEO.value:
                logger.warning(
                    f"CEO-only action attempted by non-CEO: user={current_user.get('user_id')}, "
                    f"role={user_role_str}"
                )
                raise RBACError(
                    "This action requires CEO role",
                    required="CEO"
                )

            return await func(*args, **kwargs)

        return wrapper

    return decorator


# Dependency for injecting admin user
async def get_current_admin(
    current_user: dict = Depends(get_current_user_with_role)
) -> dict:
    """
    Get current admin user (CEO or ADMIN).
    Use this for admin panel endpoints.
    """
    user_role_str = current_user.get("role")

    try:
        user_role = Role(user_role_str)
    except ValueError:
        raise RBACError(
            "Invalid role",
            required="CEO or ADMIN"
        )

    if user_role not in {Role.CEO, Role.ADMIN}:
        raise RBACError(
            "This endpoint is for admins only",
            required="CEO or ADMIN"
        )

    return current_user


async def get_current_ceo(
    current_user: dict = Depends(get_current_user_with_role)
) -> dict:
    """
    Get current CEO user.
    Use this for CEO-only endpoints.
    """
    user_role_str = current_user.get("role")

    if user_role_str != Role.CEO.value:
        raise RBACError(
            "This endpoint is for CEO only",
            required="CEO"
        )

    return current_user
