"""
RBAC Models - Simplified Role and Permission Definitions
LegalIndia.AI Admin Panel

Roles:
- CEO: Full access to all services, analytics, and system management
- ADMIN: Service management, user management, analytics view

Active Services:
1. case_discussion - Legal case discussion and analysis
2. factual_research - Factual legal research engine
3. property_opinion - Property title opinion generation
"""
from enum import Enum
from typing import Set, Dict, List, Optional
from pydantic import BaseModel
from datetime import datetime


class Role(str, Enum):
    """System roles - simplified hierarchy."""
    CEO = "CEO"          # Full system access
    ADMIN = "ADMIN"      # Administrative access


class Permission(str, Enum):
    """Granular permissions for RBAC."""
    # Service permissions - Case Discussion
    CASE_DISCUSSION_VIEW = "case_discussion:view"
    CASE_DISCUSSION_MANAGE = "case_discussion:manage"
    CASE_DISCUSSION_STATS = "case_discussion:stats"

    # Service permissions - Factual Research
    FACTUAL_RESEARCH_VIEW = "factual_research:view"
    FACTUAL_RESEARCH_MANAGE = "factual_research:manage"
    FACTUAL_RESEARCH_STATS = "factual_research:stats"

    # Service permissions - Property Opinion
    PROPERTY_OPINION_VIEW = "property_opinion:view"
    PROPERTY_OPINION_MANAGE = "property_opinion:manage"
    PROPERTY_OPINION_STATS = "property_opinion:stats"

    # Analytics permissions
    ANALYTICS_VIEW = "analytics:view"
    ANALYTICS_EXPORT = "analytics:export"

    # User management
    USERS_VIEW = "users:view"
    USERS_MANAGE = "users:manage"

    # System permissions
    SYSTEM_MONITOR = "system:monitor"
    SYSTEM_CONFIG = "system:config"
    AUDIT_VIEW = "audit:view"

    # Admin panel
    ADMIN_PANEL_ACCESS = "admin_panel:access"


# Role -> Permissions mapping
ROLE_PERMISSIONS: Dict[Role, Set[Permission]] = {
    Role.CEO: {
        # All service permissions
        Permission.CASE_DISCUSSION_VIEW,
        Permission.CASE_DISCUSSION_MANAGE,
        Permission.CASE_DISCUSSION_STATS,
        Permission.FACTUAL_RESEARCH_VIEW,
        Permission.FACTUAL_RESEARCH_MANAGE,
        Permission.FACTUAL_RESEARCH_STATS,
        Permission.PROPERTY_OPINION_VIEW,
        Permission.PROPERTY_OPINION_MANAGE,
        Permission.PROPERTY_OPINION_STATS,
        # Analytics
        Permission.ANALYTICS_VIEW,
        Permission.ANALYTICS_EXPORT,
        # User management
        Permission.USERS_VIEW,
        Permission.USERS_MANAGE,
        # System
        Permission.SYSTEM_MONITOR,
        Permission.SYSTEM_CONFIG,
        Permission.AUDIT_VIEW,
        # Admin panel
        Permission.ADMIN_PANEL_ACCESS,
    },

    Role.ADMIN: {
        # Service view and stats (no manage for CEO-level changes)
        Permission.CASE_DISCUSSION_VIEW,
        Permission.CASE_DISCUSSION_STATS,
        Permission.FACTUAL_RESEARCH_VIEW,
        Permission.FACTUAL_RESEARCH_STATS,
        Permission.PROPERTY_OPINION_VIEW,
        Permission.PROPERTY_OPINION_STATS,
        # Analytics view only
        Permission.ANALYTICS_VIEW,
        # User view only
        Permission.USERS_VIEW,
        # System monitor only
        Permission.SYSTEM_MONITOR,
        Permission.AUDIT_VIEW,
        # Admin panel
        Permission.ADMIN_PANEL_ACCESS,
    },
}


# Active services configuration
ACTIVE_SERVICES = [
    {
        "id": "case_discussion",
        "name": "Case Discussion",
        "description": "Legal case discussion and analysis module",
        "status": "active",
    },
    {
        "id": "factual_research",
        "name": "Factual Research",
        "description": "Factual legal research engine",
        "status": "active",
    },
    {
        "id": "property_opinion",
        "name": "Property Opinion",
        "description": "Property title opinion generation",
        "status": "active",
    },
]


def get_role_permissions(role: Role) -> Set[Permission]:
    """Get all permissions for a role."""
    return ROLE_PERMISSIONS.get(role, set())


def has_permission(role: Role, permission: Permission) -> bool:
    """Check if a role has a specific permission."""
    return permission in ROLE_PERMISSIONS.get(role, set())


def is_ceo(role: Role) -> bool:
    """Check if role is CEO."""
    return role == Role.CEO


def is_admin(role: Role) -> bool:
    """Check if role is ADMIN or CEO."""
    return role in {Role.CEO, Role.ADMIN}


def get_active_services() -> List[dict]:
    """Get list of active services."""
    return ACTIVE_SERVICES


class UserRoleInfo(BaseModel):
    """User role information returned from auth."""
    user_id: str
    email: str
    name: Optional[str] = None
    role: Role
    permissions: Set[str] = set()
    created_at: Optional[datetime] = None
    last_login: Optional[datetime] = None

    class Config:
        use_enum_values = True


class AuditEvent(BaseModel):
    """Audit log event model."""
    event_id: str
    timestamp: datetime
    event_type: str
    actor_id: str
    actor_email: Optional[str] = None
    actor_role: str
    action: str
    resource: str
    resource_id: Optional[str] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    metadata: Dict = {}

    class Config:
        json_schema_extra = {
            "example": {
                "event_id": "evt_abc123",
                "timestamp": "2026-01-11T10:00:00Z",
                "event_type": "service:access",
                "actor_id": "user_xyz",
                "actor_role": "ADMIN",
                "action": "view",
                "resource": "case_discussion",
                "ip_address": "192.168.1.1"
            }
        }


class ServiceStats(BaseModel):
    """Service usage statistics."""
    service_id: str
    service_name: str
    total_requests: int = 0
    total_pages_processed: int = 0
    total_size_bytes: int = 0
    active_users: int = 0
    avg_response_time_ms: float = 0.0
    error_rate: float = 0.0
    last_updated: datetime

    class Config:
        json_schema_extra = {
            "example": {
                "service_id": "case_discussion",
                "service_name": "Case Discussion",
                "total_requests": 1500,
                "total_pages_processed": 4500,
                "total_size_bytes": 157286400,
                "active_users": 25,
                "avg_response_time_ms": 245.5,
                "error_rate": 0.02,
                "last_updated": "2026-01-11T10:00:00Z"
            }
        }


class SystemOverview(BaseModel):
    """System overview for admin panel."""
    total_users: int = 0
    active_users_today: int = 0
    total_requests_today: int = 0
    total_pages_processed: int = 0
    total_storage_bytes: int = 0
    services: List[ServiceStats] = []
    system_health: str = "healthy"  # healthy, degraded, down
    uptime_percentage: float = 99.9
    last_updated: datetime
