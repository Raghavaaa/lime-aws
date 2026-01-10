"""
RBAC Decorators for FastAPI
Provides @require_role, @require_permission, @require_tier decorators

Usage:
    @router.get("/admin/stats")
    @require_role(Role.HEAD, Role.SYSTEM_ADMIN)
    async def get_stats(current_user: dict = Depends(get_current_user_with_role)):
        ...

    @router.post("/research")
    @require_permission(Permission.RESEARCH_CREATE)
    async def create_research(current_user: dict = Depends(get_current_user_with_role)):
        ...

    @router.post("/tcre")
    @require_tier(Tier.PREMIUM)
    async def use_tcre(current_user: dict = Depends(get_current_user_with_role)):
        ...
"""
import os
import logging
from functools import wraps
from typing import Union, List, Callable, Any
from fastapi import HTTPException, status, Depends, Request

from rbac.models import Role, Tier, Permission, ROLE_PERMISSIONS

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


async def get_user_role_from_db(clerk_user_id: str) -> dict:
    """
    Fetch user role and tier from database.
    Returns dict with role, tier, and permissions.
    """
    from db import get_client

    client = get_client()
    db = client.legalindia
    collection = db.lawyers

    lawyer = await collection.find_one({"clerk_user_id": clerk_user_id})

    if not lawyer:
        # New user - default to LAWYER_FREE
        return {
            "role": Role.LAWYER_FREE.value,
            "tier": Tier.FREE.value,
            "permissions": list(p.value for p in ROLE_PERMISSIONS.get(Role.LAWYER_FREE, set()))
        }

    role_str = lawyer.get("role", Role.LAWYER_FREE.value)
    tier_str = lawyer.get("tier", Tier.FREE.value)

    try:
        role = Role(role_str)
    except ValueError:
        role = Role.LAWYER_FREE

    try:
        tier = Tier(tier_str)
    except ValueError:
        tier = Tier.FREE

    permissions = list(p.value for p in ROLE_PERMISSIONS.get(role, set()))

    return {
        "role": role.value,
        "tier": tier.value,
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
    clerk_user_id = current_user.get("clerk_user_id")
    role_info = await get_user_role_from_db(clerk_user_id)

    # Merge user info with role info
    return {
        **current_user,
        "role": role_info["role"],
        "tier": role_info["tier"],
        "permissions": role_info["permissions"]
    }


def require_role(*allowed_roles: Role):
    """
    Decorator to require specific roles for a route.

    Usage:
        @require_role(Role.HEAD, Role.SYSTEM_ADMIN)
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

            user_role_str = current_user.get("role", Role.LAWYER_FREE.value)

            try:
                user_role = Role(user_role_str)
            except ValueError:
                user_role = Role.LAWYER_FREE

            if user_role not in allowed_roles:
                allowed_str = ", ".join(r.value for r in allowed_roles)
                logger.warning(
                    f"Role check failed: user={current_user.get('clerk_user_id')}, "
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
        @require_permission(Permission.RESEARCH_CREATE)
        async def create_research(current_user: dict = Depends(get_current_user_with_role)):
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
                    f"Permission check failed: user={current_user.get('clerk_user_id')}, "
                    f"missing={missing}"
                )
                raise RBACError(
                    f"Missing required permissions: {', '.join(missing)}",
                    required=", ".join(missing)
                )

            return await func(*args, **kwargs)

        return wrapper

    return decorator


def require_tier(required_tier: Tier):
    """
    Decorator to require a specific tier or higher.

    Usage:
        @require_tier(Tier.PREMIUM)
        async def premium_feature(current_user: dict = Depends(get_current_user_with_role)):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            current_user = kwargs.get("current_user")

            if not current_user:
                raise RBACError("User context not found", required="authentication")

            user_tier_str = current_user.get("tier", Tier.FREE.value)

            try:
                user_tier = Tier(user_tier_str)
            except ValueError:
                user_tier = Tier.FREE

            # Tier hierarchy: PREMIUM > FREE
            tier_level = {Tier.FREE: 0, Tier.PREMIUM: 1}
            required_level = tier_level.get(required_tier, 0)
            user_level = tier_level.get(user_tier, 0)

            if user_level < required_level:
                logger.info(
                    f"Tier check failed: user={current_user.get('clerk_user_id')}, "
                    f"tier={user_tier.value}, required={required_tier.value}"
                )
                raise HTTPException(
                    status_code=status.HTTP_402_PAYMENT_REQUIRED,
                    detail={
                        "error": "upgrade_required",
                        "message": f"This feature requires {required_tier.value} tier",
                        "required_tier": required_tier.value,
                        "current_tier": user_tier.value,
                        "upgrade_url": "/pricing"
                    }
                )

            return await func(*args, **kwargs)

        return wrapper

    return decorator


def require_own_data(resource_id_param: str = "resource_id"):
    """
    Decorator to ensure user can only access their own data.

    Usage:
        @require_own_data(resource_id_param="lawyer_id")
        async def get_my_data(lawyer_id: str, current_user: dict = Depends(...)):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            current_user = kwargs.get("current_user")

            if not current_user:
                raise RBACError("User context not found", required="authentication")

            # Get the resource ID from kwargs
            resource_owner_id = kwargs.get(resource_id_param)
            clerk_user_id = current_user.get("clerk_user_id")

            # Admins cannot access individual user data
            user_role_str = current_user.get("role", Role.LAWYER_FREE.value)
            try:
                user_role = Role(user_role_str)
            except ValueError:
                user_role = Role.LAWYER_FREE

            if user_role in {Role.HEAD, Role.SYSTEM_ADMIN}:
                raise RBACError(
                    "Admin roles cannot access individual user data",
                    required="lawyer role"
                )

            # For lawyers, verify ownership
            if resource_owner_id and resource_owner_id != clerk_user_id:
                logger.warning(
                    f"Cross-tenant access attempt: user={clerk_user_id}, "
                    f"resource_owner={resource_owner_id}"
                )
                raise RBACError(
                    "You can only access your own data",
                    required="resource ownership"
                )

            return await func(*args, **kwargs)

        return wrapper

    return decorator


# Dependency for injecting user with role
async def get_current_lawyer(
    current_user: dict = Depends(get_current_user_with_role)
) -> dict:
    """
    Get current lawyer user. Blocks admin roles.
    Use this for lawyer-only endpoints.
    """
    user_role_str = current_user.get("role", Role.LAWYER_FREE.value)

    try:
        user_role = Role(user_role_str)
    except ValueError:
        user_role = Role.LAWYER_FREE

    if user_role in {Role.HEAD, Role.SYSTEM_ADMIN}:
        raise RBACError(
            "This endpoint is for lawyers only",
            required="LAWYER_FREE or LAWYER_PREMIUM"
        )

    return current_user


async def get_current_admin(
    current_user: dict = Depends(get_current_user_with_role)
) -> dict:
    """
    Get current admin user. Blocks lawyer roles.
    Use this for admin-only endpoints.
    """
    user_role_str = current_user.get("role", Role.LAWYER_FREE.value)

    try:
        user_role = Role(user_role_str)
    except ValueError:
        user_role = Role.LAWYER_FREE

    if user_role not in {Role.HEAD, Role.SYSTEM_ADMIN}:
        raise RBACError(
            "This endpoint is for admins only",
            required="HEAD or SYSTEM_ADMIN"
        )

    return current_user
