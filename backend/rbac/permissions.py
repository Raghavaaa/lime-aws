"""
Permission Matrix & Visibility Rules
Implements the Role Permission Matrix from the RBAC Meta-Architecture

Key Security Guarantees:
1. HEAD sees only k-anonymized aggregates (k >= 5)
2. SYSTEM_ADMIN sees only infrastructure metrics (no PII)
3. Lawyers see only their own data
4. No cross-tenant data access possible
"""
from typing import Dict, List, Set, Optional, Any
from rbac.models import Role, Permission, Tier
import hashlib


# Visibility levels for data access
class VisibilityLevel:
    OWN_DATA_ONLY = "own_data_only"       # Lawyer: only their data
    AGGREGATE_ONLY = "aggregate_only"      # HEAD: k-anonymized stats
    SYSTEM_METRICS_ONLY = "system_metrics_only"  # SYSTEM_ADMIN: no PII
    NO_DATA_ACCESS = "no_data_access"      # Blocked


# Role -> Visibility Level mapping
ROLE_VISIBILITY: Dict[Role, str] = {
    Role.HEAD: VisibilityLevel.AGGREGATE_ONLY,
    Role.SYSTEM_ADMIN: VisibilityLevel.SYSTEM_METRICS_ONLY,
    Role.LAWYER_FREE: VisibilityLevel.OWN_DATA_ONLY,
    Role.LAWYER_PREMIUM: VisibilityLevel.OWN_DATA_ONLY,
}


# K-anonymity threshold (minimum group size for aggregates)
K_ANONYMITY_THRESHOLD = 5


# PII fields that must be excluded from admin views
PII_FIELDS = {
    "email",
    "full_name",
    "phone",
    "bar_council_number",
    "clerk_user_id",
    "ip_address",
    "address",
    "client_name",
    "client_details",
}


def get_visibility_level(role: Role) -> str:
    """Get the visibility level for a role."""
    return ROLE_VISIBILITY.get(role, VisibilityLevel.NO_DATA_ACCESS)


def hash_user_id(user_id: str) -> str:
    """Generate one-way hash of user ID for admin views."""
    return hashlib.sha256(user_id.encode()).hexdigest()[:16]


def anonymize_record(record: Dict[str, Any], role: Role) -> Dict[str, Any]:
    """
    Anonymize a record based on the viewer's role.

    - For HEAD: Hash user IDs, exclude PII
    - For SYSTEM_ADMIN: Hash user IDs, exclude PII
    - For Lawyers: Return full record (only their own data)
    """
    if role in {Role.LAWYER_FREE, Role.LAWYER_PREMIUM}:
        return record  # Lawyers see their own data fully

    anonymized = {}
    for key, value in record.items():
        if key in PII_FIELDS:
            continue  # Exclude PII entirely
        elif key in {"clerk_user_id", "user_id", "lawyer_id", "actor_id"}:
            anonymized[f"{key}_hash"] = hash_user_id(str(value))
        else:
            anonymized[key] = value

    return anonymized


def filter_aggregate_results(
    results: List[Dict[str, Any]],
    group_key: str,
    role: Role
) -> List[Dict[str, Any]]:
    """
    Apply k-anonymity filter to aggregate results.
    Only returns groups with >= K_ANONYMITY_THRESHOLD members.
    """
    if role not in {Role.HEAD, Role.SYSTEM_ADMIN}:
        return results  # No k-anonymity needed for lawyers (own data)

    filtered = []
    for result in results:
        count = result.get("count", result.get("_count", 0))
        if count >= K_ANONYMITY_THRESHOLD:
            # Anonymize the result
            filtered.append(anonymize_record(result, role))

    return filtered


def can_access_resource(
    role: Role,
    resource_type: str,
    resource_owner_id: Optional[str],
    requester_id: str
) -> bool:
    """
    Check if a role can access a specific resource.

    Rules:
    - Lawyers can only access their own resources
    - HEAD/SYSTEM_ADMIN cannot access individual resources
    """
    if role in {Role.LAWYER_FREE, Role.LAWYER_PREMIUM}:
        # Lawyers can only access their own resources
        return resource_owner_id == requester_id

    # Admins cannot access individual user resources
    return False


def get_allowed_aggregate_dimensions(role: Role) -> Set[str]:
    """
    Get the dimensions that can be used for aggregation by role.
    """
    if role == Role.HEAD:
        return {
            "jurisdiction",
            "practice_area",
            "document_type",
            "tier",
            "month",
            "year",
            "state",
        }
    elif role == Role.SYSTEM_ADMIN:
        return {
            "endpoint",
            "status_code",
            "processing_time_bucket",
            "error_type",
            "hour",
            "day",
        }

    return set()


class PermissionChecker:
    """Utility class for checking permissions."""

    @staticmethod
    def check(role: Role, required_permission: Permission) -> bool:
        """Check if role has the required permission."""
        from rbac.models import ROLE_PERMISSIONS
        return required_permission in ROLE_PERMISSIONS.get(role, set())

    @staticmethod
    def check_any(role: Role, permissions: Set[Permission]) -> bool:
        """Check if role has any of the required permissions."""
        from rbac.models import ROLE_PERMISSIONS
        role_perms = ROLE_PERMISSIONS.get(role, set())
        return bool(role_perms.intersection(permissions))

    @staticmethod
    def check_all(role: Role, permissions: Set[Permission]) -> bool:
        """Check if role has all of the required permissions."""
        from rbac.models import ROLE_PERMISSIONS
        role_perms = ROLE_PERMISSIONS.get(role, set())
        return permissions.issubset(role_perms)


class TenantIsolation:
    """Utility class for tenant isolation."""

    @staticmethod
    def get_tenant_filter(role: Role, requester_id: str) -> Dict[str, Any]:
        """
        Get the MongoDB filter for tenant isolation.

        - Lawyers: Filter by their clerk_user_id
        - Admins: No filter (they get aggregates, not raw data)
        """
        if role in {Role.LAWYER_FREE, Role.LAWYER_PREMIUM}:
            # Lawyers see only their data
            return {"$or": [
                {"clerk_user_id": requester_id},
                {"lawyer_id": requester_id},
                {"user_id": requester_id},
            ]}

        # Admins get empty filter (but should only query aggregates)
        return {}

    @staticmethod
    def verify_ownership(
        resource: Dict[str, Any],
        requester_id: str
    ) -> bool:
        """Verify that a resource belongs to the requester."""
        owner_fields = ["clerk_user_id", "lawyer_id", "user_id", "owner_id"]
        for field in owner_fields:
            if resource.get(field) == requester_id:
                return True
        return False
