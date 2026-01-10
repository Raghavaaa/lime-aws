"""
Tenant Isolation Infrastructure
================================

Comprehensive multi-tenant security for legal-grade systems.

Components:
1. Runtime Guard - AUTH_BYPASS protection
2. Tenant Context - clerk_user_id scoping
3. Tenant Redis - Scoped cache/session/rate-limit
4. Tenant Sessions - Redis-backed sessions
5. Tenant Storage - Scoped filesystem/MinIO
6. Tenant Celery - Isolated task results
7. OPA Policy - Policy-based authorization
8. Circuit Breaker - External API resilience
9. Cost Attribution - Per-tenant LLM tracking
10. Kill Switch - Data sovereignty purge
11. Observability - SigNoz/Prometheus metrics
12. Field Encryption - Per-tenant encryption at rest
13. Legal Vault - Append-only evidentiary records

Stack: FastAPI, MongoDB, Redis, Celery, Clerk, SigNoz, OPA

Quick Start:
    from fastapi import FastAPI
    from tenant_isolation.setup import quick_setup

    app = FastAPI()
    quick_setup(app)
"""

from .runtime_guard import (
    RuntimeGuard,
    RuntimeMode,
    require_production_safe,
    startup_guard,
)
from .tenant_context import (
    TenantContext,
    get_current_tenant,
    require_tenant,
    TenantMiddleware,
)
from .tenant_redis import (
    TenantRedis,
    tenant_cache_key,
    get_tenant_redis,
)
from .tenant_sessions import (
    TenantSessionManager,
    TenantSession,
    get_session_manager,
)
from .tenant_storage import (
    TenantStorage,
    get_tenant_storage,
)
from .tenant_celery import (
    TenantCeleryConfig,
    create_tenant_task,
)
from .circuit_breaker import (
    CircuitBreaker,
    CircuitState,
    get_circuit_breaker,
)
from .cost_attribution import (
    CostTracker,
    LLMUsageRecord,
    get_cost_tracker,
)
from .kill_switch import (
    DataSovereigntyKillSwitch,
    PurgeResult,
)
from .opa_policy import (
    OPAClient,
    PolicyDecision,
    require_policy,
)
from .observability import (
    TenantMetrics,
    SystemMetrics,
    AutoScaleThresholds,
    setup_signoz,
    instrument_fastapi,
    get_metrics,
    get_system_metrics,
)
from .field_encryption import (
    TenantFieldEncryptor,
    EncryptedFieldMiddleware,
    get_field_encryptor,
    generate_master_key,
    SensitivityLevel,
    SENSITIVE_FIELDS,
)
from .legal_vault import (
    LegalVault,
    VaultRecord,
    RecordType,
    get_legal_vault,
    generate_signing_keypair,
)
from .autoscale import (
    AutoScaleMonitor,
    ScaleRecommendation,
    HealthReport,
    get_autoscale_monitor,
    create_metrics_endpoint,
    create_health_endpoint,
)
from .setup import (
    init_tenant_isolation,
    configure_logging,
    quick_setup,
)

__all__ = [
    # Runtime Guard
    'RuntimeGuard',
    'RuntimeMode',
    'require_production_safe',
    'startup_guard',

    # Tenant Context
    'TenantContext',
    'get_current_tenant',
    'require_tenant',
    'TenantMiddleware',

    # Tenant Redis
    'TenantRedis',
    'tenant_cache_key',
    'get_tenant_redis',

    # Tenant Sessions
    'TenantSessionManager',
    'TenantSession',
    'get_session_manager',

    # Tenant Storage
    'TenantStorage',
    'get_tenant_storage',

    # Tenant Celery
    'TenantCeleryConfig',
    'create_tenant_task',

    # Circuit Breaker
    'CircuitBreaker',
    'CircuitState',
    'get_circuit_breaker',

    # Cost Attribution
    'CostTracker',
    'LLMUsageRecord',
    'get_cost_tracker',

    # Kill Switch
    'DataSovereigntyKillSwitch',
    'PurgeResult',

    # OPA Policy
    'OPAClient',
    'PolicyDecision',
    'require_policy',

    # Observability (SigNoz)
    'TenantMetrics',
    'SystemMetrics',
    'AutoScaleThresholds',
    'setup_signoz',
    'instrument_fastapi',
    'get_metrics',
    'get_system_metrics',

    # Field Encryption
    'TenantFieldEncryptor',
    'EncryptedFieldMiddleware',
    'get_field_encryptor',
    'generate_master_key',
    'SensitivityLevel',
    'SENSITIVE_FIELDS',

    # Legal Vault
    'LegalVault',
    'VaultRecord',
    'RecordType',
    'get_legal_vault',
    'generate_signing_keypair',

    # Auto-Scaling
    'AutoScaleMonitor',
    'ScaleRecommendation',
    'HealthReport',
    'get_autoscale_monitor',
    'create_metrics_endpoint',
    'create_health_endpoint',

    # Setup
    'init_tenant_isolation',
    'configure_logging',
    'quick_setup',
]

__version__ = '1.0.0'
