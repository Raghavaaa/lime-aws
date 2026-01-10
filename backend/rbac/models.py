"""
RBAC Models - Role, Tier, and Permission Definitions
Based on LegalIndia.AI Data Isolation & RBAC Meta-Architecture

Role Hierarchy:
- HEAD: Business intelligence, k-anonymized aggregates only, pricing control
- SYSTEM_ADMIN: Infrastructure monitoring, system metrics, no user PII
- LAWYER_FREE: End user with basic tier limits
- LAWYER_PREMIUM: End user with premium tier limits
"""
from enum import Enum
from typing import Set, Dict, List, Optional
from pydantic import BaseModel
from datetime import datetime


class Role(str, Enum):
    """System roles with strict separation of concerns."""
    HEAD = "HEAD"                    # Business intelligence (no raw PII)
    SYSTEM_ADMIN = "SYSTEM_ADMIN"    # Infrastructure (no raw PII)
    LAWYER_FREE = "LAWYER_FREE"      # Free tier lawyer
    LAWYER_PREMIUM = "LAWYER_PREMIUM"  # Premium tier lawyer


class Tier(str, Enum):
    """Usage tiers for lawyers."""
    FREE = "FREE"
    PREMIUM = "PREMIUM"


class Permission(str, Enum):
    """Granular permissions for RBAC."""
    # Lawyer permissions
    RESEARCH_CREATE = "research:create"
    RESEARCH_READ = "research:read"
    CASE_DISCUSSION_CREATE = "case_discussion:create"
    CASE_DISCUSSION_READ = "case_discussion:read"
    OPINION_CREATE = "opinion:create"
    OPINION_READ = "opinion:read"
    DOCUMENT_UPLOAD = "document:upload"
    DOCUMENT_READ = "document:read"
    HISTORY_READ = "history:read"
    PROFILE_UPDATE = "profile:update"

    # Premium-only permissions
    TCRE_ALGORITHM = "tcre:use"           # Truth Convergence Research Engine
    BULK_EXPORT = "export:bulk"
    PRIVATE_TEMPLATES = "templates:private"
    PRIORITY_PROCESSING = "processing:priority"

    # Admin permissions (k-anonymized data only)
    ANALYTICS_VIEW = "analytics:view"      # k-anonymized aggregates
    PRICING_MANAGE = "pricing:manage"      # Tier pricing control

    # System admin permissions (no PII)
    SYSTEM_MONITOR = "system:monitor"      # Infrastructure metrics
    SYSTEM_CONFIG = "system:config"        # System configuration
    AUDIT_VIEW_SYSTEM = "audit:view_system"  # Anonymized system logs


# Role -> Permissions mapping
ROLE_PERMISSIONS: Dict[Role, Set[Permission]] = {
    Role.HEAD: {
        Permission.ANALYTICS_VIEW,
        Permission.PRICING_MANAGE,
        Permission.SYSTEM_MONITOR,  # Can see system health
    },

    Role.SYSTEM_ADMIN: {
        Permission.SYSTEM_MONITOR,
        Permission.SYSTEM_CONFIG,
        Permission.AUDIT_VIEW_SYSTEM,
    },

    Role.LAWYER_FREE: {
        Permission.RESEARCH_CREATE,
        Permission.RESEARCH_READ,
        Permission.CASE_DISCUSSION_CREATE,
        Permission.CASE_DISCUSSION_READ,
        Permission.OPINION_CREATE,
        Permission.OPINION_READ,
        Permission.DOCUMENT_UPLOAD,
        Permission.DOCUMENT_READ,
        Permission.HISTORY_READ,
        Permission.PROFILE_UPDATE,
    },

    Role.LAWYER_PREMIUM: {
        # All free tier permissions
        Permission.RESEARCH_CREATE,
        Permission.RESEARCH_READ,
        Permission.CASE_DISCUSSION_CREATE,
        Permission.CASE_DISCUSSION_READ,
        Permission.OPINION_CREATE,
        Permission.OPINION_READ,
        Permission.DOCUMENT_UPLOAD,
        Permission.DOCUMENT_READ,
        Permission.HISTORY_READ,
        Permission.PROFILE_UPDATE,
        # Premium-only permissions
        Permission.TCRE_ALGORITHM,
        Permission.BULK_EXPORT,
        Permission.PRIVATE_TEMPLATES,
        Permission.PRIORITY_PROCESSING,
    },
}


def get_role_permissions(role: Role) -> Set[Permission]:
    """Get all permissions for a role."""
    return ROLE_PERMISSIONS.get(role, set())


def has_permission(role: Role, permission: Permission) -> bool:
    """Check if a role has a specific permission."""
    return permission in ROLE_PERMISSIONS.get(role, set())


def is_admin_role(role: Role) -> bool:
    """Check if role is an admin role (HEAD or SYSTEM_ADMIN)."""
    return role in {Role.HEAD, Role.SYSTEM_ADMIN}


def is_lawyer_role(role: Role) -> bool:
    """Check if role is a lawyer role."""
    return role in {Role.LAWYER_FREE, Role.LAWYER_PREMIUM}


def get_tier_from_role(role: Role) -> Optional[Tier]:
    """Get tier for lawyer roles."""
    if role == Role.LAWYER_FREE:
        return Tier.FREE
    elif role == Role.LAWYER_PREMIUM:
        return Tier.PREMIUM
    return None


class UserRoleInfo(BaseModel):
    """User role information returned from auth."""
    clerk_user_id: str
    email: str
    role: Role
    tier: Optional[Tier] = None
    permissions: Set[str] = set()

    class Config:
        use_enum_values = True


class AuditEvent(BaseModel):
    """Audit log event model."""
    event_id: str
    timestamp: datetime
    event_type: str
    actor_id: str
    actor_id_hash: str  # SHA256 hash for admin views
    actor_email: Optional[str] = None
    actor_role: str
    target_resource: str
    target_id: Optional[str] = None
    target_owner_id: Optional[str] = None
    ip_address: Optional[str] = None
    metadata: Dict = {}

    class Config:
        json_schema_extra = {
            "example": {
                "event_id": "evt_abc123",
                "timestamp": "2026-01-02T10:00:00Z",
                "event_type": "research:create",
                "actor_id": "user_xyz",
                "actor_id_hash": "a1b2c3...",
                "actor_role": "LAWYER_FREE",
                "target_resource": "research",
                "ip_address": "192.168.1.1"
            }
        }


class UsageMetric(BaseModel):
    """Usage tracking for quota enforcement."""
    clerk_user_id: str
    action_type: str  # research, case_discussion, opinion_generation
    period: str       # "2026-01" format
    count: int = 0
    limit: int
    last_updated: datetime

    class Config:
        json_schema_extra = {
            "example": {
                "clerk_user_id": "user_xyz",
                "action_type": "research",
                "period": "2026-01",
                "count": 15,
                "limit": 25,
                "last_updated": "2026-01-02T10:00:00Z"
            }
        }
