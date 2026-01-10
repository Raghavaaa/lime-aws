"""
Observability Module
====================

AWS-native observability:
- CloudWatch Logs (structured JSON)
- CloudWatch Metrics (via structured logs)
- AWS X-Ray (optional tracing)

No SigNoz, no ClickHouse - simple and AWS-native.
"""

from .cloudwatch import (
    CloudWatchLogger,
    CloudWatchJSONFormatter,
    configure_cloudwatch_logging,
    log_request_middleware,
    get_logger,
    get_request_id,
    set_request_id,
    get_tenant_id,
    set_tenant_id,
)

from .telemetry import (
    setup_telemetry,
    get_tracer,
    get_meter,
)

from .metrics import (
    MetricsCollector,
    QueueMetricsCollector,
    LatencyStats,
    get_metrics_collector,
    get_queue_metrics_collector,
    get_combined_metrics,
    compute_latency_stats,
)

from .structured_logger import (
    StructuredLogger,
    JSONFormatter,
)

__all__ = [
    # CloudWatch (primary)
    'CloudWatchLogger',
    'CloudWatchJSONFormatter',
    'configure_cloudwatch_logging',
    'log_request_middleware',
    'get_logger',
    'get_request_id',
    'set_request_id',
    'get_tenant_id',
    'set_tenant_id',

    # Telemetry
    'setup_telemetry',
    'get_tracer',
    'get_meter',

    # Metrics
    'MetricsCollector',
    'QueueMetricsCollector',
    'LatencyStats',
    'get_metrics_collector',
    'get_queue_metrics_collector',
    'get_combined_metrics',
    'compute_latency_stats',

    # Structured Logger (legacy)
    'StructuredLogger',
    'JSONFormatter',
]
