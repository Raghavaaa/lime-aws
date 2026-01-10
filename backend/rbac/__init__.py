"""
LegalIndia.AI RBAC Module
Role-Based Access Control with Data Isolation
"""
from rbac.models import Role, Tier, Permission
from rbac.decorators import require_role, require_permission, require_tier
from rbac.quotas import QuotaService, get_quota_for_tier
from rbac.audit import AuditLogger

__all__ = [
    "Role",
    "Tier",
    "Permission",
    "require_role",
    "require_permission",
    "require_tier",
    "QuotaService",
    "get_quota_for_tier",
    "AuditLogger",
]
