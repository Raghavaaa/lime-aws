"""
Authentication module - Clerk JWT verification + Admin roles
"""

from .clerk import (
    verify_clerk_token,
    get_current_user,
    get_clerk_user_details,
)
from .admin_verification import (
    Role,
    Permission,
    AdminVerifier,
    require_role,
    require_permission,
    get_current_admin,
    get_admin_verifier,
)

__all__ = [
    # JWT verification
    "verify_clerk_token",
    "get_current_user",
    "get_clerk_user_details",
    # Admin roles
    "Role",
    "Permission",
    "AdminVerifier",
    "require_role",
    "require_permission",
    "get_current_admin",
    "get_admin_verifier",
]
