"""
Production Configuration Module
================================

Highway-ready infrastructure for 10K-50K users.

Non-Negotiable Production Requirements:
1. Tenant Isolation (every query scoped by tenant_id)
2. Background Workers (no OCR/LLM in HTTP handlers)
3. Circuit Breakers (resilience for external APIs)
4. Rate Limiting (per-tenant Redis-backed)
5. Health Endpoints (/health/live, /health/ready)
6. MongoDB Indexes (pre-built before production)
7. JWT Blacklist (JTI validation for revocation)
8. Distributed Tracing (OpenTelemetry → SigNoz)
"""

from .health import (
    create_health_endpoints,
    HealthChecker,
    ReadinessChecker,
)
from .indexes import (
    create_production_indexes,
    verify_indexes,
    PRODUCTION_INDEXES,
)
from .jwt_blacklist import (
    JWTBlacklist,
    add_to_blacklist,
    is_blacklisted,
)
from .rate_limiter import (
    TenantRateLimiter,
    RateLimitConfig,
    check_rate_limit,
)

__all__ = [
    # Health
    'create_health_endpoints',
    'HealthChecker',
    'ReadinessChecker',

    # Indexes
    'create_production_indexes',
    'verify_indexes',
    'PRODUCTION_INDEXES',

    # JWT Blacklist
    'JWTBlacklist',
    'add_to_blacklist',
    'is_blacklisted',

    # Rate Limiting
    'TenantRateLimiter',
    'RateLimitConfig',
    'check_rate_limit',
]
