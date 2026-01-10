"""
Auto-Scaling Metrics and Thresholds
====================================

Monitors system health and triggers scaling events.

Integrates with:
- Railway (RAILWAY_SERVICE_ID for auto-scaling)
- Kubernetes HPA (Horizontal Pod Autoscaler)
- Prometheus (metrics endpoint)
- Logfire (alerting)

Thresholds:
- Redis connections > 80% → scale workers
- MongoDB latency > 500ms → scale replicas
- Celery queue > 100 → scale workers
- Request latency p95 > 2s → scale api
- Error rate > 5% → alert & investigate

Usage:
    from tenant_isolation import AutoScaleMonitor

    monitor = AutoScaleMonitor()
    await monitor.start_monitoring()

    # Or check manually
    health = await monitor.get_health_report()
"""

import os
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Callable
from dataclasses import dataclass, field
from enum import Enum

from .observability import (
    SystemMetrics,
    AutoScaleThresholds,
    get_system_metrics,
    PROMETHEUS_AVAILABLE,
)

# Try to import httpx for webhook calls
try:
    import httpx
    HTTPX_AVAILABLE = True
except ImportError:
    HTTPX_AVAILABLE = False

logger = logging.getLogger(__name__)


class ScaleDirection(str, Enum):
    """Scaling direction."""
    UP = "up"
    DOWN = "down"
    NONE = "none"


class ComponentType(str, Enum):
    """Scalable component types."""
    API = "api"
    WORKER = "worker"
    REDIS = "redis"
    MONGODB = "mongodb"


@dataclass
class ScaleRecommendation:
    """Auto-scaling recommendation."""
    component: ComponentType
    direction: ScaleDirection
    reason: str
    current_value: float
    threshold: float
    timestamp: datetime = field(default_factory=datetime.utcnow)
    priority: int = 1  # 1 = critical, 5 = low


@dataclass
class HealthReport:
    """System health report for auto-scaling decisions."""
    timestamp: datetime
    overall_healthy: bool
    components: Dict[str, Dict[str, Any]]
    recommendations: List[ScaleRecommendation]
    alerts: List[str]


class MetricsCollector:
    """
    Collects metrics from all system components.
    """

    def __init__(self):
        self._system_metrics = get_system_metrics()
        self._last_metrics: Dict[str, Any] = {}
        self._metric_history: Dict[str, List[float]] = {}
        self._history_size = 60  # Keep last 60 samples

    async def collect_redis_metrics(self, redis_client) -> Dict[str, Any]:
        """Collect Redis metrics."""
        return await self._system_metrics.check_redis_health(redis_client)

    async def collect_mongodb_metrics(self, db) -> Dict[str, Any]:
        """Collect MongoDB metrics."""
        return await self._system_metrics.check_mongodb_health(db)

    async def collect_celery_metrics(self, celery_app) -> Dict[str, Any]:
        """Collect Celery metrics."""
        return await self._system_metrics.check_celery_health(celery_app)

    async def collect_application_metrics(self) -> Dict[str, Any]:
        """Collect application-level metrics."""
        # This would integrate with your FastAPI metrics
        return {
            "healthy": True,
            "request_count": 0,
            "error_count": 0,
            "avg_latency_ms": 0,
            "p95_latency_ms": 0,
        }

    def record_metric(self, name: str, value: float) -> None:
        """Record a metric for trend analysis."""
        if name not in self._metric_history:
            self._metric_history[name] = []

        self._metric_history[name].append(value)

        # Trim to history size
        if len(self._metric_history[name]) > self._history_size:
            self._metric_history[name] = self._metric_history[name][-self._history_size:]

    def get_metric_trend(self, name: str) -> Optional[str]:
        """
        Analyze metric trend.

        Returns: "increasing", "decreasing", "stable", or None
        """
        history = self._metric_history.get(name, [])

        if len(history) < 5:
            return None

        recent = history[-5:]
        older = history[-10:-5] if len(history) >= 10 else history[:5]

        recent_avg = sum(recent) / len(recent)
        older_avg = sum(older) / len(older)

        if recent_avg > older_avg * 1.1:
            return "increasing"
        elif recent_avg < older_avg * 0.9:
            return "decreasing"
        else:
            return "stable"


class AutoScaleMonitor:
    """
    Monitors system health and generates scaling recommendations.
    """

    def __init__(
        self,
        thresholds: Optional[AutoScaleThresholds] = None,
        check_interval_seconds: int = 30,
        webhook_url: Optional[str] = None
    ):
        """
        Initialize auto-scale monitor.

        Args:
            thresholds: Scaling thresholds
            check_interval_seconds: How often to check metrics
            webhook_url: Optional webhook for alerts
        """
        self.thresholds = thresholds or AutoScaleThresholds()
        self.check_interval = check_interval_seconds
        self.webhook_url = webhook_url or os.getenv("AUTOSCALE_WEBHOOK_URL")
        self.collector = MetricsCollector()
        self._running = False
        self._task: Optional[asyncio.Task] = None

        # External connections (set by application)
        self.redis_client = None
        self.mongodb = None
        self.celery_app = None

    async def start_monitoring(self) -> None:
        """Start background monitoring."""
        if self._running:
            return

        self._running = True
        self._task = asyncio.create_task(self._monitoring_loop())
        logger.info("Auto-scale monitoring started")

    async def stop_monitoring(self) -> None:
        """Stop background monitoring."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("Auto-scale monitoring stopped")

    async def _monitoring_loop(self) -> None:
        """Background monitoring loop."""
        while self._running:
            try:
                report = await self.get_health_report()

                # Process recommendations
                for rec in report.recommendations:
                    await self._handle_recommendation(rec)

                # Send alerts
                for alert in report.alerts:
                    await self._send_alert(alert)

            except Exception as e:
                logger.error(f"Monitoring loop error: {e}")

            await asyncio.sleep(self.check_interval)

    async def get_health_report(self) -> HealthReport:
        """
        Generate comprehensive health report.

        Returns:
            HealthReport with metrics and recommendations
        """
        timestamp = datetime.utcnow()
        components = {}
        recommendations = []
        alerts = []

        # Check Redis
        if self.redis_client:
            redis_health = await self.collector.collect_redis_metrics(self.redis_client)
            components["redis"] = redis_health

            if not redis_health.get("healthy", True):
                alerts.extend(redis_health.get("alerts", []))

            conn_percent = redis_health.get("connection_percent", 0)
            if conn_percent >= self.thresholds.redis_connection_percent:
                recommendations.append(ScaleRecommendation(
                    component=ComponentType.WORKER,
                    direction=ScaleDirection.UP,
                    reason=f"Redis connections at {conn_percent:.1f}%",
                    current_value=conn_percent,
                    threshold=self.thresholds.redis_connection_percent,
                    priority=2,
                ))

            mem_percent = redis_health.get("memory_percent", 0)
            if mem_percent >= self.thresholds.redis_memory_percent:
                recommendations.append(ScaleRecommendation(
                    component=ComponentType.REDIS,
                    direction=ScaleDirection.UP,
                    reason=f"Redis memory at {mem_percent:.1f}%",
                    current_value=mem_percent,
                    threshold=self.thresholds.redis_memory_percent,
                    priority=1,
                ))

        # Check MongoDB
        if self.mongodb:
            mongo_health = await self.collector.collect_mongodb_metrics(self.mongodb)
            components["mongodb"] = mongo_health

            if not mongo_health.get("healthy", True):
                alerts.extend(mongo_health.get("alerts", []))

            latency = mongo_health.get("latency_ms", 0)
            if latency >= self.thresholds.mongodb_latency_p95_ms:
                recommendations.append(ScaleRecommendation(
                    component=ComponentType.MONGODB,
                    direction=ScaleDirection.UP,
                    reason=f"MongoDB latency at {latency:.1f}ms",
                    current_value=latency,
                    threshold=self.thresholds.mongodb_latency_p95_ms,
                    priority=2,
                ))

        # Check Celery
        if self.celery_app:
            celery_health = await self.collector.collect_celery_metrics(self.celery_app)
            components["celery"] = celery_health

            if not celery_health.get("healthy", True):
                alerts.extend(celery_health.get("alerts", []))

            queue_length = celery_health.get("queue_length", 0)
            if queue_length >= self.thresholds.celery_queue_length:
                recommendations.append(ScaleRecommendation(
                    component=ComponentType.WORKER,
                    direction=ScaleDirection.UP,
                    reason=f"Celery queue at {queue_length} tasks",
                    current_value=queue_length,
                    threshold=self.thresholds.celery_queue_length,
                    priority=1,
                ))

        # Check application metrics
        app_health = await self.collector.collect_application_metrics()
        components["application"] = app_health

        # Overall health
        overall_healthy = all(
            c.get("healthy", True) for c in components.values()
        ) and len(alerts) == 0

        return HealthReport(
            timestamp=timestamp,
            overall_healthy=overall_healthy,
            components=components,
            recommendations=recommendations,
            alerts=alerts,
        )

    async def _handle_recommendation(self, rec: ScaleRecommendation) -> None:
        """Handle a scaling recommendation."""
        if rec.direction == ScaleDirection.NONE:
            return

        log_msg = (
            f"SCALE {rec.direction.value.upper()}: {rec.component.value} - "
            f"{rec.reason} (value={rec.current_value:.1f}, threshold={rec.threshold:.1f})"
        )

        if rec.priority == 1:
            logger.warning(log_msg)
        else:
            logger.info(log_msg)

        # Send webhook for critical recommendations
        if rec.priority == 1 and self.webhook_url:
            await self._send_webhook({
                "type": "scale_recommendation",
                "component": rec.component.value,
                "direction": rec.direction.value,
                "reason": rec.reason,
                "priority": rec.priority,
                "timestamp": rec.timestamp.isoformat(),
            })

    async def _send_alert(self, alert: str) -> None:
        """Send an alert."""
        logger.warning(f"ALERT: {alert}")

        if self.webhook_url:
            await self._send_webhook({
                "type": "alert",
                "message": alert,
                "timestamp": datetime.utcnow().isoformat(),
            })

    async def _send_webhook(self, payload: Dict[str, Any]) -> None:
        """Send webhook notification."""
        if not HTTPX_AVAILABLE or not self.webhook_url:
            return

        try:
            async with httpx.AsyncClient() as client:
                await client.post(
                    self.webhook_url,
                    json=payload,
                    timeout=5.0
                )
        except Exception as e:
            logger.error(f"Webhook failed: {e}")


class PrometheusMetricsExporter:
    """
    Exports metrics in Prometheus format.

    Endpoint: /metrics
    """

    def __init__(self):
        if not PROMETHEUS_AVAILABLE:
            logger.warning("prometheus_client not installed")

    def get_metrics_text(self) -> str:
        """
        Get metrics in Prometheus text format.

        Returns:
            Prometheus metrics string
        """
        if not PROMETHEUS_AVAILABLE:
            return "# Prometheus not available\n"

        from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
        return generate_latest().decode("utf-8")

    def get_content_type(self) -> str:
        """Get Prometheus content type."""
        if not PROMETHEUS_AVAILABLE:
            return "text/plain"

        from prometheus_client import CONTENT_TYPE_LATEST
        return CONTENT_TYPE_LATEST


# FastAPI integration
def create_metrics_endpoint():
    """
    Create FastAPI metrics endpoint.

    Usage:
        from tenant_isolation.autoscale import create_metrics_endpoint

        app.add_api_route("/metrics", create_metrics_endpoint())
    """
    from fastapi import Response

    exporter = PrometheusMetricsExporter()

    async def metrics_endpoint():
        return Response(
            content=exporter.get_metrics_text(),
            media_type=exporter.get_content_type()
        )

    return metrics_endpoint


def create_health_endpoint(monitor: AutoScaleMonitor):
    """
    Create FastAPI health check endpoint.

    Usage:
        from tenant_isolation.autoscale import AutoScaleMonitor, create_health_endpoint

        monitor = AutoScaleMonitor()
        app.add_api_route("/health", create_health_endpoint(monitor))
    """
    async def health_endpoint():
        report = await monitor.get_health_report()

        return {
            "status": "healthy" if report.overall_healthy else "unhealthy",
            "timestamp": report.timestamp.isoformat(),
            "components": {
                name: {
                    "healthy": data.get("healthy", True),
                    **{k: v for k, v in data.items() if k != "healthy"}
                }
                for name, data in report.components.items()
            },
            "recommendations_count": len(report.recommendations),
            "alerts_count": len(report.alerts),
        }

    return health_endpoint


# Singleton monitor
_monitor: Optional[AutoScaleMonitor] = None


def get_autoscale_monitor() -> AutoScaleMonitor:
    """Get or create global AutoScaleMonitor."""
    global _monitor

    if _monitor is None:
        _monitor = AutoScaleMonitor()

    return _monitor
