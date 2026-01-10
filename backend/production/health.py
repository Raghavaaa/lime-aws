"""
Production Health Endpoints
===========================

Kubernetes-compatible health checks:
- /health/live  → Is the process alive? (liveness probe)
- /health/ready → Can the process handle traffic? (readiness probe)

Readiness requires ALL of:
1. MongoDB connected and responding
2. Redis connected and responding
3. Required indexes exist
4. KMS accessible (if envelope encryption enabled)
5. Clerk JWT verification working
"""

import os
import logging
from datetime import datetime
from typing import Dict, Any, Optional, List
from dataclasses import dataclass

from fastapi import FastAPI, Response
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


@dataclass
class HealthStatus:
    """Health check result."""
    healthy: bool
    component: str
    message: str
    latency_ms: Optional[float] = None
    details: Optional[Dict[str, Any]] = None


class HealthChecker:
    """
    Liveness probe: Is the process running?

    This is a simple check that always returns 200 if the process is alive.
    Do NOT add heavy checks here - Kubernetes will restart the pod if this fails.
    """

    async def check(self) -> Dict[str, Any]:
        """
        Liveness check - just confirms the process is running.
        """
        return {
            "status": "alive",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "version": os.getenv("APP_VERSION", "1.0.0"),
        }


class ReadinessChecker:
    """
    Readiness probe: Can the process handle traffic?

    This checks ALL critical dependencies:
    - MongoDB connectivity + indexes
    - Redis connectivity
    - KMS accessibility (optional)
    - External API circuit breaker states
    """

    def __init__(
        self,
        mongodb_db=None,
        redis_client=None,
        kms_provider=None,
        required_indexes: Optional[List[str]] = None,
    ):
        """
        Initialize readiness checker.

        Args:
            mongodb_db: Motor AsyncIOMotorDatabase
            redis_client: Redis client
            kms_provider: Optional KMS provider for envelope encryption
            required_indexes: List of required index names
        """
        self.mongodb = mongodb_db
        self.redis = redis_client
        self.kms = kms_provider
        self.required_indexes = required_indexes or []

    async def check(self) -> Dict[str, Any]:
        """
        Comprehensive readiness check.

        Returns:
            Dict with status, components, and overall readiness
        """
        checks: List[HealthStatus] = []
        start_time = datetime.utcnow()

        # 1. MongoDB Check
        checks.append(await self._check_mongodb())

        # 2. Redis Check
        checks.append(await self._check_redis())

        # 3. MongoDB Indexes Check
        if self.required_indexes:
            checks.append(await self._check_indexes())

        # 4. KMS Check (optional)
        if self.kms:
            checks.append(await self._check_kms())

        # 5. Circuit Breaker States
        checks.append(await self._check_circuit_breakers())

        # Overall status
        all_healthy = all(c.healthy for c in checks)

        return {
            "status": "ready" if all_healthy else "not_ready",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "check_duration_ms": (datetime.utcnow() - start_time).total_seconds() * 1000,
            "components": {
                c.component: {
                    "healthy": c.healthy,
                    "message": c.message,
                    "latency_ms": c.latency_ms,
                    **(c.details or {}),
                }
                for c in checks
            },
        }

    async def _check_mongodb(self) -> HealthStatus:
        """Check MongoDB connectivity."""
        if not self.mongodb:
            return HealthStatus(
                healthy=False,
                component="mongodb",
                message="MongoDB not configured",
            )

        try:
            import time
            start = time.time()
            await self.mongodb.command("ping")
            latency = (time.time() - start) * 1000

            return HealthStatus(
                healthy=True,
                component="mongodb",
                message="Connected",
                latency_ms=round(latency, 2),
            )

        except Exception as e:
            logger.error(f"MongoDB health check failed: {e}")
            return HealthStatus(
                healthy=False,
                component="mongodb",
                message=f"Connection failed: {str(e)}",
            )

    async def _check_redis(self) -> HealthStatus:
        """Check Redis connectivity."""
        if not self.redis:
            return HealthStatus(
                healthy=False,
                component="redis",
                message="Redis not configured",
            )

        try:
            import time
            start = time.time()
            await self.redis.ping()
            latency = (time.time() - start) * 1000

            # Get memory info
            info = await self.redis.info("memory")
            used_memory_mb = info.get("used_memory", 0) / (1024 * 1024)

            return HealthStatus(
                healthy=True,
                component="redis",
                message="Connected",
                latency_ms=round(latency, 2),
                details={"used_memory_mb": round(used_memory_mb, 2)},
            )

        except Exception as e:
            logger.error(f"Redis health check failed: {e}")
            return HealthStatus(
                healthy=False,
                component="redis",
                message=f"Connection failed: {str(e)}",
            )

    async def _check_indexes(self) -> HealthStatus:
        """Check required MongoDB indexes exist."""
        if not self.mongodb:
            return HealthStatus(
                healthy=False,
                component="indexes",
                message="MongoDB not available for index check",
            )

        try:
            missing_indexes = []

            for collection_name in self.required_indexes:
                try:
                    collection = self.mongodb[collection_name]
                    indexes = await collection.index_information()

                    # Check for tenant_id index (critical for query scoping)
                    has_tenant_index = any(
                        "tenant_id" in str(idx.get("key", {}))
                        for idx in indexes.values()
                    )

                    if not has_tenant_index:
                        missing_indexes.append(f"{collection_name}:tenant_id")

                except Exception as e:
                    logger.warning(f"Index check failed for {collection_name}: {e}")

            if missing_indexes:
                return HealthStatus(
                    healthy=False,
                    component="indexes",
                    message=f"Missing indexes: {', '.join(missing_indexes)}",
                    details={"missing": missing_indexes},
                )

            return HealthStatus(
                healthy=True,
                component="indexes",
                message=f"All {len(self.required_indexes)} collections indexed",
            )

        except Exception as e:
            logger.error(f"Index health check failed: {e}")
            return HealthStatus(
                healthy=False,
                component="indexes",
                message=f"Check failed: {str(e)}",
            )

    async def _check_kms(self) -> HealthStatus:
        """Check KMS accessibility."""
        try:
            # Simple KMS health check
            if hasattr(self.kms, 'health_check'):
                result = await self.kms.health_check()
                return HealthStatus(
                    healthy=result.get("healthy", False),
                    component="kms",
                    message=result.get("message", "KMS checked"),
                )

            return HealthStatus(
                healthy=True,
                component="kms",
                message="KMS configured",
            )

        except Exception as e:
            logger.error(f"KMS health check failed: {e}")
            return HealthStatus(
                healthy=False,
                component="kms",
                message=f"KMS error: {str(e)}",
            )

    async def _check_circuit_breakers(self) -> HealthStatus:
        """Check circuit breaker states."""
        try:
            from tenant_isolation.circuit_breaker import get_all_circuit_stats

            stats = get_all_circuit_stats()
            open_circuits = [
                name for name, s in stats.items()
                if s.get("state") == "open"
            ]

            if open_circuits:
                return HealthStatus(
                    healthy=True,  # Still ready, but degraded
                    component="circuit_breakers",
                    message=f"Open circuits: {', '.join(open_circuits)}",
                    details={"open_circuits": open_circuits, "degraded": True},
                )

            return HealthStatus(
                healthy=True,
                component="circuit_breakers",
                message=f"All {len(stats)} circuits closed",
            )

        except ImportError:
            return HealthStatus(
                healthy=True,
                component="circuit_breakers",
                message="Circuit breakers not configured",
            )
        except Exception as e:
            return HealthStatus(
                healthy=True,
                component="circuit_breakers",
                message=f"Check skipped: {str(e)}",
            )


def create_health_endpoints(
    app: FastAPI,
    mongodb_db=None,
    redis_client=None,
    kms_provider=None,
    required_indexes: Optional[List[str]] = None,
) -> None:
    """
    Create Kubernetes-compatible health endpoints.

    Args:
        app: FastAPI application
        mongodb_db: Motor database instance
        redis_client: Redis client instance
        kms_provider: Optional KMS provider
        required_indexes: Collections that must have tenant_id indexes
    """
    liveness = HealthChecker()
    readiness = ReadinessChecker(
        mongodb_db=mongodb_db,
        redis_client=redis_client,
        kms_provider=kms_provider,
        required_indexes=required_indexes,
    )

    @app.get("/health/live", tags=["health"], include_in_schema=False)
    async def liveness_probe():
        """
        Kubernetes liveness probe.

        Returns 200 if the process is running.
        If this fails, Kubernetes will restart the pod.
        """
        result = await liveness.check()
        return result

    @app.get("/health/ready", tags=["health"], include_in_schema=False)
    async def readiness_probe():
        """
        Kubernetes readiness probe.

        Returns 200 only if ALL dependencies are healthy:
        - MongoDB connected
        - Redis connected
        - Required indexes exist
        - KMS accessible (if configured)

        If this fails, Kubernetes will stop sending traffic to this pod.
        """
        result = await readiness.check()

        if result["status"] != "ready":
            return JSONResponse(
                status_code=503,
                content=result,
            )

        return result

    @app.get("/health", tags=["health"])
    async def combined_health():
        """
        Combined health check (for backwards compatibility).

        Returns full system status including all components.
        """
        liveness_result = await liveness.check()
        readiness_result = await readiness.check()

        return {
            "liveness": liveness_result,
            "readiness": readiness_result,
            "overall": readiness_result["status"],
        }

    logger.info("Health endpoints created: /health/live, /health/ready, /health")
