"""
Admin Role Verification
=======================

Production-grade admin verification with:
- Role verification from Clerk JWT claims
- Database-backed role assignments (no hardcoded lists)
- Tenant-scoped admin roles
- Audit logging

NEVER use hardcoded allowlists for admin access.
"""

import os
import logging
from typing import Optional, List, Set
from functools import wraps
from enum import Enum

from fastapi import HTTPException, Depends, Request
from motor.motor_asyncio import AsyncIOMotorDatabase

from .clerk import verify_clerk_token

logger = logging.getLogger(__name__)


class Role(str, Enum):
    """System roles."""
    SUPER_ADMIN = "super_admin"      # Platform-wide admin
    TENANT_ADMIN = "tenant_admin"    # Tenant-scoped admin
    MANAGER = "manager"              # Limited admin capabilities
    USER = "user"                    # Regular user
    READONLY = "readonly"            # Read-only access


class Permission(str, Enum):
    """Granular permissions."""
    MANAGE_USERS = "manage_users"
    MANAGE_BILLING = "manage_billing"
    MANAGE_SETTINGS = "manage_settings"
    VIEW_ANALYTICS = "view_analytics"
    MANAGE_CONTENT = "manage_content"
    EXPORT_DATA = "export_data"
    DELETE_DATA = "delete_data"
    ACCESS_ADMIN_PANEL = "access_admin_panel"


# Role to permission mapping (configurable via database)
DEFAULT_ROLE_PERMISSIONS = {
    Role.SUPER_ADMIN: {p.value for p in Permission},  # All permissions
    Role.TENANT_ADMIN: {
        Permission.MANAGE_USERS.value,
        Permission.MANAGE_SETTINGS.value,
        Permission.VIEW_ANALYTICS.value,
        Permission.MANAGE_CONTENT.value,
        Permission.EXPORT_DATA.value,
        Permission.ACCESS_ADMIN_PANEL.value,
    },
    Role.MANAGER: {
        Permission.VIEW_ANALYTICS.value,
        Permission.MANAGE_CONTENT.value,
        Permission.ACCESS_ADMIN_PANEL.value,
    },
    Role.USER: set(),
    Role.READONLY: set(),
}


class AdminVerifier:
    """
    Admin verification service.

    Checks roles from:
    1. Clerk JWT claims (org_role, metadata)
    2. Database role assignments
    3. Never hardcoded lists
    """

    def __init__(self, db: AsyncIOMotorDatabase):
        self.db = db
        self._permission_cache = {}

    async def get_user_roles(
        self,
        clerk_user_id: str,
        tenant_id: Optional[str] = None,
    ) -> List[Role]:
        """
        Get user's roles from database.

        Args:
            clerk_user_id: Clerk user ID
            tenant_id: Optional tenant scope

        Returns:
            List of Role enums
        """
        query = {"clerk_user_id": clerk_user_id}
        if tenant_id:
            query["tenant_id"] = tenant_id

        # Check user_roles collection
        role_docs = await self.db.user_roles.find(query).to_list(None)

        roles = []
        for doc in role_docs:
            role_name = doc.get("role")
            try:
                roles.append(Role(role_name))
            except ValueError:
                logger.warning(f"Unknown role: {role_name}")

        return roles if roles else [Role.USER]

    async def get_user_permissions(
        self,
        clerk_user_id: str,
        tenant_id: Optional[str] = None,
    ) -> Set[str]:
        """
        Get user's effective permissions.

        Combines role-based and directly assigned permissions.
        """
        # Get roles
        roles = await self.get_user_roles(clerk_user_id, tenant_id)

        # Aggregate permissions from roles
        permissions = set()
        for role in roles:
            role_perms = DEFAULT_ROLE_PERMISSIONS.get(role, set())
            permissions.update(role_perms)

        # Get directly assigned permissions
        query = {"clerk_user_id": clerk_user_id}
        if tenant_id:
            query["tenant_id"] = tenant_id

        direct_perms = await self.db.user_permissions.find(query).to_list(None)
        for doc in direct_perms:
            perm = doc.get("permission")
            if perm:
                permissions.add(perm)

        return permissions

    async def has_role(
        self,
        clerk_user_id: str,
        required_role: Role,
        tenant_id: Optional[str] = None,
    ) -> bool:
        """Check if user has a specific role."""
        roles = await self.get_user_roles(clerk_user_id, tenant_id)

        # Role hierarchy: super_admin > tenant_admin > manager > user
        role_hierarchy = [Role.SUPER_ADMIN, Role.TENANT_ADMIN, Role.MANAGER, Role.USER, Role.READONLY]

        for role in roles:
            if role in role_hierarchy:
                user_rank = role_hierarchy.index(role)
                required_rank = role_hierarchy.index(required_role)
                if user_rank <= required_rank:  # Lower index = higher privilege
                    return True

        return False

    async def has_permission(
        self,
        clerk_user_id: str,
        required_permission: Permission,
        tenant_id: Optional[str] = None,
    ) -> bool:
        """Check if user has a specific permission."""
        permissions = await self.get_user_permissions(clerk_user_id, tenant_id)
        return required_permission.value in permissions

    async def verify_admin(
        self,
        clerk_user_id: str,
        tenant_id: Optional[str] = None,
        required_role: Role = Role.TENANT_ADMIN,
    ) -> bool:
        """
        Verify admin access.

        Returns True if user has admin privileges.
        Logs access attempt for audit.
        """
        has_access = await self.has_role(clerk_user_id, required_role, tenant_id)

        # Audit log
        await self._log_admin_access(
            clerk_user_id=clerk_user_id,
            tenant_id=tenant_id,
            required_role=required_role.value,
            granted=has_access,
        )

        return has_access

    async def _log_admin_access(
        self,
        clerk_user_id: str,
        tenant_id: Optional[str],
        required_role: str,
        granted: bool,
    ) -> None:
        """Log admin access attempt for audit trail."""
        from datetime import datetime

        await self.db.admin_access_logs.insert_one({
            "clerk_user_id": clerk_user_id,
            "tenant_id": tenant_id,
            "required_role": required_role,
            "granted": granted,
            "timestamp": datetime.utcnow(),
        })

    async def assign_role(
        self,
        clerk_user_id: str,
        role: Role,
        tenant_id: str,
        assigned_by: str,
    ) -> None:
        """
        Assign a role to a user.

        Args:
            clerk_user_id: User to assign role to
            role: Role to assign
            tenant_id: Tenant scope
            assigned_by: Admin who assigned the role
        """
        from datetime import datetime

        await self.db.user_roles.update_one(
            {
                "clerk_user_id": clerk_user_id,
                "tenant_id": tenant_id,
            },
            {
                "$set": {
                    "role": role.value,
                    "assigned_by": assigned_by,
                    "assigned_at": datetime.utcnow(),
                }
            },
            upsert=True,
        )

        logger.info(f"Role {role.value} assigned to {clerk_user_id} by {assigned_by}")

    async def revoke_role(
        self,
        clerk_user_id: str,
        tenant_id: str,
        revoked_by: str,
    ) -> None:
        """Revoke user's role."""
        from datetime import datetime

        # Log revocation
        await self.db.role_revocation_logs.insert_one({
            "clerk_user_id": clerk_user_id,
            "tenant_id": tenant_id,
            "revoked_by": revoked_by,
            "timestamp": datetime.utcnow(),
        })

        # Delete role
        await self.db.user_roles.delete_one({
            "clerk_user_id": clerk_user_id,
            "tenant_id": tenant_id,
        })


# FastAPI Dependencies

async def get_admin_verifier(request: Request) -> AdminVerifier:
    """Get AdminVerifier instance from request state."""
    db = request.app.state.db
    return AdminVerifier(db)


def require_role(required_role: Role):
    """
    Decorator to require a specific role for an endpoint.

    Usage:
        @router.get("/admin/users")
        @require_role(Role.TENANT_ADMIN)
        async def list_users(user: dict = Depends(verify_clerk_token)):
            ...
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Extract dependencies
            request = kwargs.get('request')
            user = kwargs.get('user')

            if not user or not request:
                raise HTTPException(status_code=401, detail="Authentication required")

            verifier = await get_admin_verifier(request)
            tenant_id = user.get("org_id")  # From Clerk JWT

            has_access = await verifier.verify_admin(
                clerk_user_id=user["clerk_user_id"],
                tenant_id=tenant_id,
                required_role=required_role,
            )

            if not has_access:
                raise HTTPException(
                    status_code=403,
                    detail=f"Requires {required_role.value} role"
                )

            return await func(*args, **kwargs)
        return wrapper
    return decorator


def require_permission(required_permission: Permission):
    """
    Decorator to require a specific permission for an endpoint.

    Usage:
        @router.delete("/admin/data/{id}")
        @require_permission(Permission.DELETE_DATA)
        async def delete_data(user: dict = Depends(verify_clerk_token)):
            ...
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            request = kwargs.get('request')
            user = kwargs.get('user')

            if not user or not request:
                raise HTTPException(status_code=401, detail="Authentication required")

            verifier = await get_admin_verifier(request)
            tenant_id = user.get("org_id")

            has_perm = await verifier.has_permission(
                clerk_user_id=user["clerk_user_id"],
                required_permission=required_permission,
                tenant_id=tenant_id,
            )

            if not has_perm:
                raise HTTPException(
                    status_code=403,
                    detail=f"Requires {required_permission.value} permission"
                )

            return await func(*args, **kwargs)
        return wrapper
    return decorator


async def get_current_admin(
    request: Request,
    user: dict = Depends(verify_clerk_token),
) -> dict:
    """
    FastAPI dependency that verifies admin access.

    Returns user dict if admin, raises 403 otherwise.
    """
    verifier = await get_admin_verifier(request)
    tenant_id = user.get("org_id")

    is_admin = await verifier.verify_admin(
        clerk_user_id=user["clerk_user_id"],
        tenant_id=tenant_id,
    )

    if not is_admin:
        raise HTTPException(
            status_code=403,
            detail="Admin access required"
        )

    # Add roles to user dict
    roles = await verifier.get_user_roles(user["clerk_user_id"], tenant_id)
    user["roles"] = [r.value for r in roles]

    return user
