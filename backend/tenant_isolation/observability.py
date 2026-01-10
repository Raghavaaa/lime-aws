"""
Observability - Tenant Metrics and Monitoring
==============================================

Per-tenant observability with:
- SigNoz integration (OpenTelemetry)
- Prometheus metrics
- Auto-scaling thresholds
- Performance monitoring

Usage:
    from tenant_isolation import setup_signoz, get_metrics

    # In startup
    setup_signoz()

    # Record metrics
    metrics = get_metrics()
    await metrics.record_request(endpoint="/api/research", latency_ms=150)
"""

import os
import time
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from contextlib import asynccontextmanager
from functools import wraps

from .tenant_context import get_current_tenant, TenantContext

# Try to import OpenTelemetry for SigNoz
try:
    from opentelemetry import trace, metrics as otel_metrics
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
    from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    OTEL_AVAILABLE = True
except ImportError:
    OTEL_AVAILABLE = False

# Try to import prometheus
try:
    from prometheus_client import Counter, Histogram, Gauge, CollectorRegistry
    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False


logger = logging.getLogger(__name__)


@dataclass
class AutoScaleThresholds:
    """Thresholds for auto-scaling alerts."""
    # Redis
    redis_connection_percent: float = 80.0
    redis_memory_percent: float = 80.0

    # MongoDB
    mongodb_latency_p95_ms: float = 500.0
    mongodb_connection_percent: float = 80.0

    # Application
    request_latency_p95_ms: float = 2000.0
    error_rate_percent: float = 5.0

    # Worker
    celery_queue_length: int = 100
    worker_utilization_percent: float = 80.0


@dataclass
class TenantMetricsSnapshot:
    """Point-in-time metrics for a tenant."""
    tenant_id: str
    timestamp: datetime

    # Request metrics
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    avg_latency_ms: float = 0.0
    p95_latency_ms: float = 0.0

    # Cache metrics
    cache_hits: int = 0
    cache_misses: int = 0
    cache_hit_rate: float = 0.0

    # Rate limit metrics
    rate_limit_hits: int = 0

    # Cost metrics
    llm_cost_usd: float = 0.0
    tokens_used: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "tenant_id": self.tenant_id,
            "timestamp": self.timestamp.isoformat(),
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "avg_latency_ms": self.avg_latency_ms,
            "p95_latency_ms": self.p95_latency_ms,
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "cache_hit_rate": self.cache_hit_rate,
            "rate_limit_hits": self.rate_limit_hits,
            "llm_cost_usd": self.llm_cost_usd,
            "tokens_used": self.tokens_used,
        }


# Global tracer and meter for SigNoz
_tracer = None
_meter = None


def _get_tracer():
    """Get OpenTelemetry tracer."""
    global _tracer
    if _tracer is None and OTEL_AVAILABLE:
        _tracer = trace.get_tracer(__name__)
    return _tracer


def _get_meter():
    """Get OpenTelemetry meter."""
    global _meter
    if _meter is None and OTEL_AVAILABLE:
        _meter = otel_metrics.get_meter(__name__)
    return _meter


class TenantMetrics:
    """
    Per-tenant metrics collection.

    Integrates with SigNoz (OpenTelemetry) and Prometheus.
    """

    def __init__(self, tenant: TenantContext):
        """
        Initialize tenant metrics.

        Args:
            tenant: Tenant context
        """
        self.tenant = tenant
        self._latencies: List[float] = []
        self._start_time = datetime.utcnow()

        # Prometheus metrics (if available)
        if PROMETHEUS_AVAILABLE:
            labels = ["tenant_id", "endpoint", "method", "status"]

            self.request_counter = Counter(
                "tenant_requests_total",
                "Total requests by tenant",
                labels
            )

            self.request_latency = Histogram(
                "tenant_request_latency_seconds",
                "Request latency by tenant",
                labels,
                buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0]
            )

            self.cache_operations = Counter(
                "tenant_cache_operations_total",
                "Cache operations by tenant",
                ["tenant_id", "operation", "result"]
            )

            self.rate_limit_counter = Counter(
                "tenant_rate_limits_total",
                "Rate limit hits by tenant",
                ["tenant_id", "endpoint"]
            )

        # OpenTelemetry metrics for SigNoz
        if OTEL_AVAILABLE:
            meter = _get_meter()
            if meter:
                self._otel_request_counter = meter.create_counter(
                    "tenant.requests",
                    description="Total requests by tenant"
                )
                self._otel_latency_histogram = meter.create_histogram(
                    "tenant.request.latency",
                    description="Request latency in milliseconds"
                )

    async def record_request(
        self,
        endpoint: str,
        method: str = "GET",
        status: int = 200,
        latency_ms: float = 0.0
    ) -> None:
        """
        Record a request metric.

        Args:
            endpoint: API endpoint
            method: HTTP method
            status: Response status code
            latency_ms: Request latency in milliseconds
        """
        # Store latency for percentile calculation
        self._latencies.append(latency_ms)
        if len(self._latencies) > 10000:
            self._latencies = self._latencies[-10000:]

        # Prometheus
        if PROMETHEUS_AVAILABLE:
            labels = {
                "tenant_id": self.tenant.clerk_user_id,
                "endpoint": endpoint,
                "method": method,
                "status": str(status)
            }
            self.request_counter.labels(**labels).inc()
            self.request_latency.labels(**labels).observe(latency_ms / 1000)

        # SigNoz (OpenTelemetry)
        if OTEL_AVAILABLE and hasattr(self, '_otel_request_counter'):
            attributes = {
                "tenant_id": self.tenant.clerk_user_id,
                "endpoint": endpoint,
                "method": method,
                "status": str(status)
            }
            self._otel_request_counter.add(1, attributes)
            self._otel_latency_histogram.record(latency_ms, attributes)

        # Standard logging
        logger.debug(
            f"Request: tenant={self.tenant.clerk_user_id} "
            f"endpoint={endpoint} method={method} status={status} "
            f"latency_ms={latency_ms:.2f}"
        )

    async def record_cache_operation(
        self,
        operation: str,  # "get", "set", "delete"
        hit: bool = True
    ) -> None:
        """Record a cache operation."""
        result = "hit" if hit else "miss"

        if PROMETHEUS_AVAILABLE:
            self.cache_operations.labels(
                tenant_id=self.tenant.clerk_user_id,
                operation=operation,
                result=result
            ).inc()

    async def record_rate_limit(self, endpoint: str) -> None:
        """Record a rate limit hit."""
        if PROMETHEUS_AVAILABLE:
            self.rate_limit_counter.labels(
                tenant_id=self.tenant.clerk_user_id,
                endpoint=endpoint
            ).inc()

        logger.warning(
            f"Rate limit exceeded: tenant={self.tenant.clerk_user_id} "
            f"endpoint={endpoint}"
        )

    def get_snapshot(self) -> TenantMetricsSnapshot:
        """Get current metrics snapshot."""
        # Calculate percentiles
        sorted_latencies = sorted(self._latencies) if self._latencies else [0]
        avg_latency = sum(sorted_latencies) / len(sorted_latencies) if sorted_latencies else 0
        p95_index = int(len(sorted_latencies) * 0.95)
        p95_latency = sorted_latencies[p95_index] if sorted_latencies else 0

        return TenantMetricsSnapshot(
            tenant_id=self.tenant.clerk_user_id,
            timestamp=datetime.utcnow(),
            total_requests=len(self._latencies),
            avg_latency_ms=avg_latency,
            p95_latency_ms=p95_latency,
        )

    @asynccontextmanager
    async def measure_request(self, endpoint: str, method: str = "GET"):
        """
        Context manager to measure request duration.

        Usage:
            async with metrics.measure_request("/api/research"):
                result = await do_something()
        """
        start = time.time()
        status = 200

        try:
            yield
        except Exception as e:
            status = 500
            raise
        finally:
            latency_ms = (time.time() - start) * 1000
            await self.record_request(endpoint, method, status, latency_ms)


class SystemMetrics:
    """
    System-wide metrics collection.

    Monitors auto-scaling thresholds.
    """

    def __init__(self, thresholds: Optional[AutoScaleThresholds] = None):
        """
        Initialize system metrics.

        Args:
            thresholds: Auto-scaling thresholds
        """
        self.thresholds = thresholds or AutoScaleThresholds()

        if PROMETHEUS_AVAILABLE:
            self.redis_connections = Gauge(
                "redis_connections_active",
                "Active Redis connections"
            )

            self.redis_memory = Gauge(
                "redis_memory_bytes",
                "Redis memory usage"
            )

            self.mongodb_latency = Gauge(
                "mongodb_latency_seconds",
                "MongoDB query latency"
            )

            self.celery_queue_length = Gauge(
                "celery_queue_length",
                "Celery queue length",
                ["queue"]
            )

    async def check_redis_health(self, redis_client) -> Dict[str, Any]:
        """Check Redis health and metrics."""
        try:
            info = await redis_client.info()

            connections = info.get("connected_clients", 0)
            max_connections = int(os.getenv("REDIS_MAX_CONNECTIONS", "50"))
            connection_percent = (connections / max_connections) * 100

            memory_used = info.get("used_memory", 0)
            memory_max = info.get("maxmemory", 0) or float("inf")
            memory_percent = (memory_used / memory_max) * 100 if memory_max else 0

            if PROMETHEUS_AVAILABLE:
                self.redis_connections.set(connections)
                self.redis_memory.set(memory_used)

            # Check thresholds
            alerts = []
            if connection_percent >= self.thresholds.redis_connection_percent:
                alerts.append(f"Redis connections at {connection_percent:.1f}%")

            if memory_percent >= self.thresholds.redis_memory_percent:
                alerts.append(f"Redis memory at {memory_percent:.1f}%")

            return {
                "healthy": len(alerts) == 0,
                "connections": connections,
                "connection_percent": connection_percent,
                "memory_used": memory_used,
                "memory_percent": memory_percent,
                "alerts": alerts,
            }

        except Exception as e:
            return {"healthy": False, "error": str(e)}

    async def check_mongodb_health(self, db) -> Dict[str, Any]:
        """Check MongoDB health and metrics."""
        try:
            start = time.time()
            await db.command("ping")
            latency_ms = (time.time() - start) * 1000

            if PROMETHEUS_AVAILABLE:
                self.mongodb_latency.set(latency_ms / 1000)

            alerts = []
            if latency_ms >= self.thresholds.mongodb_latency_p95_ms:
                alerts.append(f"MongoDB latency at {latency_ms:.1f}ms")

            return {
                "healthy": len(alerts) == 0,
                "latency_ms": latency_ms,
                "alerts": alerts,
            }

        except Exception as e:
            return {"healthy": False, "error": str(e)}

    async def check_celery_health(self, celery_app) -> Dict[str, Any]:
        """Check Celery health and metrics."""
        try:
            # Get queue lengths
            inspect = celery_app.control.inspect()
            active = inspect.active() or {}
            reserved = inspect.reserved() or {}

            total_active = sum(len(tasks) for tasks in active.values())
            total_reserved = sum(len(tasks) for tasks in reserved.values())
            queue_length = total_active + total_reserved

            if PROMETHEUS_AVAILABLE:
                self.celery_queue_length.labels(queue="default").set(queue_length)

            alerts = []
            if queue_length >= self.thresholds.celery_queue_length:
                alerts.append(f"Celery queue length at {queue_length}")

            return {
                "healthy": len(alerts) == 0,
                "queue_length": queue_length,
                "active_tasks": total_active,
                "reserved_tasks": total_reserved,
                "alerts": alerts,
            }

        except Exception as e:
            return {"healthy": False, "error": str(e)}

    def get_all_alerts(self) -> List[str]:
        """Get all active alerts."""
        # This would aggregate alerts from all health checks
        return []


def setup_signoz(
    service_name: str = "legalindia-backend",
    environment: Optional[str] = None,
    signoz_endpoint: Optional[str] = None
) -> None:
    """
    Setup SigNoz for observability (OpenTelemetry).

    Args:
        service_name: Service name for SigNoz
        environment: Environment name
        signoz_endpoint: SigNoz OTLP endpoint (default: localhost:4317)
    """
    if not OTEL_AVAILABLE:
        logger.warning("OpenTelemetry not available, skipping SigNoz setup")
        return

    env = environment or os.getenv("ENVIRONMENT", "development")
    endpoint = signoz_endpoint or os.getenv("SIGNOZ_ENDPOINT", "localhost:4317")

    try:
        # Create resource
        resource = Resource.create({
            "service.name": service_name,
            "deployment.environment": env,
        })

        # Setup tracing
        trace_exporter = OTLPSpanExporter(endpoint=endpoint, insecure=True)
        trace_provider = TracerProvider(resource=resource)
        trace_provider.add_span_processor(BatchSpanProcessor(trace_exporter))
        trace.set_tracer_provider(trace_provider)

        # Setup metrics
        metric_exporter = OTLPMetricExporter(endpoint=endpoint, insecure=True)
        metric_reader = PeriodicExportingMetricReader(metric_exporter)
        meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])
        otel_metrics.set_meter_provider(meter_provider)

        logger.info(f"SigNoz configured: {service_name} ({env}) -> {endpoint}")

    except Exception as e:
        logger.error(f"Failed to configure SigNoz: {e}")


def instrument_fastapi(app) -> None:
    """
    Instrument FastAPI app with OpenTelemetry.

    Args:
        app: FastAPI application instance
    """
    if not OTEL_AVAILABLE:
        logger.warning("OpenTelemetry not available, skipping FastAPI instrumentation")
        return

    try:
        FastAPIInstrumentor.instrument_app(app)
        logger.info("FastAPI instrumented with OpenTelemetry")
    except Exception as e:
        logger.error(f"Failed to instrument FastAPI: {e}")


# Singleton metrics
_tenant_metrics: Dict[str, TenantMetrics] = {}
_system_metrics: Optional[SystemMetrics] = None


def get_metrics(tenant: Optional[TenantContext] = None) -> TenantMetrics:
    """
    Get TenantMetrics instance.

    Args:
        tenant: Optional tenant context

    Returns:
        TenantMetrics instance
    """
    if tenant is None:
        tenant = get_current_tenant()

    if tenant is None:
        raise ValueError("No tenant context available")

    cache_key = tenant.clerk_user_id

    if cache_key not in _tenant_metrics:
        _tenant_metrics[cache_key] = TenantMetrics(tenant)

    return _tenant_metrics[cache_key]


def get_system_metrics() -> SystemMetrics:
    """Get SystemMetrics instance."""
    global _system_metrics

    if _system_metrics is None:
        _system_metrics = SystemMetrics()

    return _system_metrics
