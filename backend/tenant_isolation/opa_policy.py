"""
OPA Policy - Open Policy Agent Integration
============================================

Policy-based authorization using Open Policy Agent.

Features:
- Tenant isolation policies
- Role-based access control
- Resource-level permissions
- Audit logging of decisions

Usage:
    from tenant_isolation import require_policy

    @require_policy("data.authz.allow_read")
    async def get_document(document_id: str):
        pass
"""

import os
import json
import asyncio
import functools
import logging
from datetime import datetime
from typing import Optional, Dict, Any, Callable, List
from dataclasses import dataclass, field
from enum import Enum

import httpx

from .tenant_context import get_current_tenant, TenantContext

logger = logging.getLogger(__name__)


class PolicyAction(str, Enum):
    """Common policy actions."""
    READ = "read"
    WRITE = "write"
    DELETE = "delete"
    ADMIN = "admin"
    EXECUTE = "execute"


@dataclass
class PolicyDecision:
    """Result of a policy evaluation."""
    allowed: bool
    policy: str
    tenant_id: str
    action: str
    resource: str
    reason: Optional[str] = None
    evaluated_at: datetime = field(default_factory=datetime.utcnow)
    evaluation_time_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "allowed": self.allowed,
            "policy": self.policy,
            "tenant_id": self.tenant_id,
            "action": self.action,
            "resource": self.resource,
            "reason": self.reason,
            "evaluated_at": self.evaluated_at.isoformat(),
            "evaluation_time_ms": self.evaluation_time_ms,
        }


class OPAError(Exception):
    """Raised when OPA evaluation fails."""
    pass


class PolicyDeniedError(Exception):
    """Raised when policy denies access."""

    def __init__(self, decision: PolicyDecision):
        self.decision = decision
        super().__init__(f"Policy denied: {decision.policy} - {decision.reason}")


class OPAClient:
    """
    Open Policy Agent client.

    Evaluates policies against OPA server or embedded rules.
    """

    def __init__(
        self,
        opa_url: Optional[str] = None,
        timeout: float = 1.0,
        fallback_allow: bool = False
    ):
        """
        Initialize OPA client.

        Args:
            opa_url: OPA server URL (e.g., http://localhost:8181)
            timeout: Request timeout in seconds
            fallback_allow: Allow on OPA failure (DANGEROUS in prod)
        """
        self.opa_url = opa_url or os.getenv("OPA_URL", "http://localhost:8181")
        self.timeout = timeout
        self.fallback_allow = fallback_allow
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.opa_url,
                timeout=self.timeout
            )
        return self._client

    async def evaluate(
        self,
        policy: str,
        input_data: Dict[str, Any]
    ) -> PolicyDecision:
        """
        Evaluate a policy.

        Args:
            policy: Policy path (e.g., "data.authz.allow")
            input_data: Input data for policy evaluation

        Returns:
            PolicyDecision
        """
        start_time = datetime.utcnow()

        tenant = get_current_tenant()
        tenant_id = tenant.clerk_user_id if tenant else "unknown"

        try:
            client = await self._get_client()

            # Build OPA query URL
            policy_path = policy.replace(".", "/")
            url = f"/v1/{policy_path}"

            response = await client.post(
                url,
                json={"input": input_data}
            )

            if response.status_code != 200:
                raise OPAError(f"OPA returned status {response.status_code}")

            result = response.json()
            allowed = result.get("result", False)

            elapsed_ms = (datetime.utcnow() - start_time).total_seconds() * 1000

            decision = PolicyDecision(
                allowed=allowed,
                policy=policy,
                tenant_id=tenant_id,
                action=input_data.get("action", "unknown"),
                resource=input_data.get("resource", "unknown"),
                reason=result.get("reason"),
                evaluation_time_ms=elapsed_ms
            )

            # Log decision
            log_level = logging.INFO if allowed else logging.WARNING
            logger.log(
                log_level,
                f"Policy decision: policy={policy} allowed={allowed} "
                f"tenant={tenant_id} action={input_data.get('action', 'unknown')}"
            )

            return decision

        except httpx.TimeoutException:
            logger.error(f"OPA timeout for policy {policy}")

            if self.fallback_allow:
                return PolicyDecision(
                    allowed=True,
                    policy=policy,
                    tenant_id=tenant_id,
                    action=input_data.get("action", "unknown"),
                    resource=input_data.get("resource", "unknown"),
                    reason="OPA timeout - fallback allow"
                )

            raise OPAError(f"OPA timeout for policy {policy}")

        except Exception as e:
            logger.error(f"OPA error for policy {policy}: {e}")

            if self.fallback_allow:
                return PolicyDecision(
                    allowed=True,
                    policy=policy,
                    tenant_id=tenant_id,
                    action=input_data.get("action", "unknown"),
                    resource=input_data.get("resource", "unknown"),
                    reason=f"OPA error - fallback allow: {e}"
                )

            raise OPAError(f"OPA error: {e}")

    async def check_tenant_access(
        self,
        resource_type: str,
        resource_id: str,
        action: PolicyAction,
        resource_tenant_id: Optional[str] = None
    ) -> PolicyDecision:
        """
        Check if current tenant can access a resource.

        Args:
            resource_type: Type of resource (e.g., "document", "client")
            resource_id: Resource identifier
            action: Requested action
            resource_tenant_id: Tenant that owns the resource

        Returns:
            PolicyDecision
        """
        tenant = get_current_tenant()
        if tenant is None:
            return PolicyDecision(
                allowed=False,
                policy="data.authz.tenant_access",
                tenant_id="unknown",
                action=action.value,
                resource=f"{resource_type}/{resource_id}",
                reason="No tenant context"
            )

        input_data = {
            "tenant_id": tenant.clerk_user_id,
            "tenant_type": tenant.tenant_type.value,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "resource_tenant_id": resource_tenant_id or tenant.clerk_user_id,
            "action": action.value,
        }

        return await self.evaluate("data.authz.tenant_access", input_data)

    async def health_check(self) -> Dict[str, Any]:
        """Check OPA server health."""
        try:
            client = await self._get_client()
            response = await client.get("/health")

            return {
                "healthy": response.status_code == 200,
                "status_code": response.status_code,
                "opa_url": self.opa_url
            }
        except Exception as e:
            return {
                "healthy": False,
                "error": str(e),
                "opa_url": self.opa_url
            }


# Global OPA client
_opa_client: Optional[OPAClient] = None


def get_opa_client() -> OPAClient:
    """Get or create global OPA client."""
    global _opa_client

    if _opa_client is None:
        from .runtime_guard import get_runtime_guard
        guard = get_runtime_guard()

        # Don't fallback allow in production
        fallback = not guard.is_production_like()

        _opa_client = OPAClient(fallback_allow=fallback)

    return _opa_client


def require_policy(
    policy: str,
    action: Optional[PolicyAction] = None,
    resource_extractor: Optional[Callable] = None
) -> Callable:
    """
    Decorator to enforce policy on endpoint.

    Usage:
        @require_policy("data.authz.allow_read", action=PolicyAction.READ)
        async def get_document(document_id: str):
            pass

        @require_policy(
            "data.authz.allow",
            resource_extractor=lambda args, kwargs: f"document/{kwargs['document_id']}"
        )
        async def update_document(document_id: str, data: dict):
            pass
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            opa = get_opa_client()
            tenant = get_current_tenant()

            # Build input data
            input_data = {
                "tenant_id": tenant.clerk_user_id if tenant else "unknown",
                "tenant_type": tenant.tenant_type.value if tenant else "unknown",
                "action": action.value if action else "execute",
                "endpoint": func.__name__,
            }

            # Extract resource if extractor provided
            if resource_extractor:
                input_data["resource"] = resource_extractor(args, kwargs)

            # Evaluate policy
            decision = await opa.evaluate(policy, input_data)

            if not decision.allowed:
                raise PolicyDeniedError(decision)

            return await func(*args, **kwargs)

        return wrapper
    return decorator


def require_tenant_resource(
    resource_type: str,
    resource_id_param: str = "resource_id",
    action: PolicyAction = PolicyAction.READ
) -> Callable:
    """
    Decorator to enforce tenant owns the resource.

    Usage:
        @require_tenant_resource("document", "document_id", PolicyAction.READ)
        async def get_document(document_id: str):
            pass
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            opa = get_opa_client()

            # Get resource ID from kwargs
            resource_id = kwargs.get(resource_id_param)
            if resource_id is None:
                raise ValueError(f"Missing required parameter: {resource_id_param}")

            # Check access
            decision = await opa.check_tenant_access(
                resource_type=resource_type,
                resource_id=resource_id,
                action=action
            )

            if not decision.allowed:
                raise PolicyDeniedError(decision)

            return await func(*args, **kwargs)

        return wrapper
    return decorator


# ============================================================================
# Default Policies (Embedded)
# ============================================================================

class EmbeddedPolicyEngine:
    """
    Embedded policy engine for when OPA is not available.

    Provides basic tenant isolation policies.
    """

    @staticmethod
    def evaluate_tenant_access(input_data: Dict[str, Any]) -> bool:
        """
        Evaluate tenant access policy.

        Basic rules:
        1. Tenant can only access their own resources
        2. Admin can access all resources
        3. System can access all resources
        """
        tenant_id = input_data.get("tenant_id")
        tenant_type = input_data.get("tenant_type")
        resource_tenant_id = input_data.get("resource_tenant_id")

        # Admin and system can access all
        if tenant_type in ["admin", "system"]:
            return True

        # Tenant can only access their own resources
        if tenant_id == resource_tenant_id:
            return True

        return False

    @staticmethod
    def evaluate_action_allowed(input_data: Dict[str, Any]) -> bool:
        """
        Evaluate if action is allowed.

        Basic rules:
        1. Read is always allowed for own resources
        2. Write requires owner or admin
        3. Delete requires admin
        """
        tenant_type = input_data.get("tenant_type")
        action = input_data.get("action")

        # Admin can do anything
        if tenant_type == "admin":
            return True

        # Delete is admin-only
        if action == "delete" and tenant_type != "admin":
            return False

        return True
