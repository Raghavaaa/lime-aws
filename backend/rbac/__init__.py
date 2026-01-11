"""
RBAC Module - Role-Based Access Control
LegalIndia.AI Admin Panel

Roles:
- CEO: Full system access, all permissions
- ADMIN: Administrative access, view/monitor only

Active Services:
1. case_discussion
2. factual_research
3. property_opinion
"""

from rbac.models import (
    Role,
    Permission,
    ROLE_PERMISSIONS,
    ACTIVE_SERVICES,
    get_role_permissions,
    has_permission,
    is_ceo,
    is_admin,
    get_active_services,
    UserRoleInfo,
    AuditEvent,
    ServiceStats,
    SystemOverview,
)

from rbac.decorators import (
    RBACError,
    require_role,
    require_permission,
    require_ceo_only,
    get_current_user_with_role,
    get_current_admin,
    get_current_ceo,
)

__all__ = [
    # Models
    "Role",
    "Permission",
    "ROLE_PERMISSIONS",
    "ACTIVE_SERVICES",
    "get_role_permissions",
    "has_permission",
    "is_ceo",
    "is_admin",
    "get_active_services",
    "UserRoleInfo",
    "AuditEvent",
    "ServiceStats",
    "SystemOverview",
    # Decorators
    "RBACError",
    "require_role",
    "require_permission",
    "require_ceo_only",
    "get_current_user_with_role",
    "get_current_admin",
    "get_current_ceo",
]
