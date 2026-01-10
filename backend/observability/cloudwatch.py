"""
CloudWatch Observability
========================

AWS-native observability using:
1. Structured JSON logs → CloudWatch Logs
2. CloudWatch Metrics (custom metrics)
3. X-Ray tracing (optional)

No SigNoz, no ClickHouse, no extra infrastructure.
CloudWatch integrates natively with ALB, ECS, EKS.

Log Format (JSON):
{
    "timestamp": "2025-01-05T10:30:00.000Z",
    "level": "INFO",
    "message": "Request processed",
    "tenant_id": "user_abc123",
    "request_id": "req_xyz",
    "trace_id": "1-abc-def",
    "latency_ms": 150,
    "path": "/api/research",
    "status_code": 200
}

CloudWatch Insights Query:
    fields @timestamp, @message, tenant_id, latency_ms
    | filter level = "ERROR"
    | sort @timestamp desc
    | limit 100
"""

import os
import sys
import json
import logging
import time
import uuid
from datetime import datetime
from typing import Dict, Any, Optional
from contextvars import ContextVar
from functools import wraps

# Request context for trace propagation
_request_id: ContextVar[Optional[str]] = ContextVar('request_id', default=None)
_tenant_id: ContextVar[Optional[str]] = ContextVar('tenant_id', default=None)
_trace_id: ContextVar[Optional[str]] = ContextVar('trace_id', default=None)


def get_request_id() -> Optional[str]:
    return _request_id.get()


def set_request_id(request_id: str):
    _request_id.set(request_id)


def get_tenant_id() -> Optional[str]:
    return _tenant_id.get()


def set_tenant_id(tenant_id: str):
    _tenant_id.set(tenant_id)


class CloudWatchJSONFormatter(logging.Formatter):
    """
    JSON formatter for CloudWatch Logs.

    Outputs structured JSON that CloudWatch Logs Insights can query.
    """

    def format(self, record: logging.LogRecord) -> str:
        # Base log structure
        log_entry = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        # Add context from contextvars
        if _request_id.get():
            log_entry["request_id"] = _request_id.get()
        if _tenant_id.get():
            log_entry["tenant_id"] = _tenant_id.get()
        if _trace_id.get():
            log_entry["trace_id"] = _trace_id.get()

        # Add extra fields from record
        if hasattr(record, 'extra_data') and record.extra_data:
            log_entry.update(record.extra_data)

        # Add exception info
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)
            log_entry["exception_type"] = record.exc_info[0].__name__ if record.exc_info[0] else None

        # Single line JSON for CloudWatch
        return json.dumps(log_entry, default=str)


class CloudWatchLogger:
    """
    Structured logger for CloudWatch.

    Usage:
        from observability.cloudwatch import get_logger

        logger = get_logger(__name__)
        logger.info("Processing request", extra_data={
            "path": "/api/research",
            "latency_ms": 150
        })
    """

    def __init__(self, name: str = "app"):
        self.logger = logging.getLogger(name)

        # Only configure once
        if not any(isinstance(h, logging.StreamHandler) and
                   isinstance(h.formatter, CloudWatchJSONFormatter)
                   for h in self.logger.handlers):
            self._configure()

    def _configure(self):
        """Configure logger with JSON formatter."""
        self.logger.setLevel(logging.INFO)

        # Remove existing handlers
        self.logger.handlers = []

        # Add JSON handler for stdout (CloudWatch captures stdout)
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(CloudWatchJSONFormatter())
        self.logger.addHandler(handler)

        # Prevent propagation to root logger
        self.logger.propagate = False

    def _log(self, level: int, message: str, extra_data: Optional[Dict] = None, **kwargs):
        """Internal log method with extra data."""
        extra = {"extra_data": extra_data or {}}
        extra["extra_data"].update(kwargs)
        self.logger.log(level, message, extra=extra)

    def info(self, message: str, extra_data: Optional[Dict] = None, **kwargs):
        self._log(logging.INFO, message, extra_data, **kwargs)

    def warning(self, message: str, extra_data: Optional[Dict] = None, **kwargs):
        self._log(logging.WARNING, message, extra_data, **kwargs)

    def error(self, message: str, extra_data: Optional[Dict] = None, **kwargs):
        self._log(logging.ERROR, message, extra_data, **kwargs)

    def critical(self, message: str, extra_data: Optional[Dict] = None, **kwargs):
        self._log(logging.CRITICAL, message, extra_data, **kwargs)

    def debug(self, message: str, extra_data: Optional[Dict] = None, **kwargs):
        self._log(logging.DEBUG, message, extra_data, **kwargs)

    # Specialized logging methods
    def log_request(
        self,
        method: str,
        path: str,
        status_code: int,
        latency_ms: float,
        **kwargs
    ):
        """Log HTTP request."""
        self.info(
            f"{method} {path} {status_code}",
            extra_data={
                "type": "http_request",
                "method": method,
                "path": path,
                "status_code": status_code,
                "latency_ms": round(latency_ms, 2),
                **kwargs
            }
        )

    def log_llm_call(
        self,
        provider: str,
        model: str,
        latency_ms: float,
        tokens_in: int = 0,
        tokens_out: int = 0,
        cached: bool = False,
        **kwargs
    ):
        """Log LLM API call."""
        self.info(
            f"LLM: {provider}/{model}",
            extra_data={
                "type": "llm_call",
                "provider": provider,
                "model": model,
                "latency_ms": round(latency_ms, 2),
                "tokens_in": tokens_in,
                "tokens_out": tokens_out,
                "tokens_total": tokens_in + tokens_out,
                "cached": cached,
                **kwargs
            }
        )

    def log_db_query(
        self,
        collection: str,
        operation: str,
        latency_ms: float,
        **kwargs
    ):
        """Log database query."""
        self.info(
            f"DB: {operation} {collection}",
            extra_data={
                "type": "db_query",
                "collection": collection,
                "operation": operation,
                "latency_ms": round(latency_ms, 2),
                **kwargs
            }
        )

    def log_background_job(
        self,
        job_type: str,
        job_id: str,
        status: str,
        duration_ms: Optional[float] = None,
        **kwargs
    ):
        """Log background job execution."""
        self.info(
            f"Job: {job_type} {status}",
            extra_data={
                "type": "background_job",
                "job_type": job_type,
                "job_id": job_id,
                "status": status,
                "duration_ms": round(duration_ms, 2) if duration_ms else None,
                **kwargs
            }
        )


# Singleton logger instances
_loggers: Dict[str, CloudWatchLogger] = {}


def get_logger(name: str = "app") -> CloudWatchLogger:
    """Get or create a CloudWatch logger."""
    if name not in _loggers:
        _loggers[name] = CloudWatchLogger(name)
    return _loggers[name]


def configure_cloudwatch_logging(
    level: str = "INFO",
    service_name: str = "legalindia-backend"
):
    """
    Configure all logging to use CloudWatch JSON format.

    Call this once at application startup.
    """
    # Set root logger
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper()))

    # Remove all existing handlers
    root.handlers = []

    # Add JSON handler
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(CloudWatchJSONFormatter())
    root.addHandler(handler)

    # Reduce noise from third-party libraries
    for lib in ["httpx", "httpcore", "urllib3", "asyncio", "motor", "pymongo"]:
        logging.getLogger(lib).setLevel(logging.WARNING)

    # Log startup
    logger = get_logger(service_name)
    logger.info(
        "CloudWatch logging configured",
        extra_data={
            "type": "startup",
            "service": service_name,
            "log_level": level,
            "environment": os.getenv("ENVIRONMENT", "development"),
        }
    )


# FastAPI middleware for request logging
def log_request_middleware(app):
    """
    FastAPI middleware for automatic request logging.

    Usage:
        from observability.cloudwatch import log_request_middleware

        app = FastAPI()
        log_request_middleware(app)
    """
    from fastapi import Request
    from starlette.middleware.base import BaseHTTPMiddleware

    logger = get_logger("http")

    class RequestLoggingMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request: Request, call_next):
            # Generate request ID
            request_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())[:8]
            set_request_id(request_id)

            # Get tenant ID if available
            if hasattr(request.state, "clerk_user_id"):
                set_tenant_id(request.state.clerk_user_id)

            # Time the request
            start_time = time.time()

            try:
                response = await call_next(request)
                latency_ms = (time.time() - start_time) * 1000

                # Log request (skip health checks to reduce noise)
                if not request.url.path.startswith("/health"):
                    logger.log_request(
                        method=request.method,
                        path=request.url.path,
                        status_code=response.status_code,
                        latency_ms=latency_ms,
                    )

                # Add request ID to response headers
                response.headers["X-Request-Id"] = request_id

                return response

            except Exception as e:
                latency_ms = (time.time() - start_time) * 1000
                logger.error(
                    f"Request failed: {str(e)}",
                    extra_data={
                        "type": "http_error",
                        "method": request.method,
                        "path": request.url.path,
                        "latency_ms": latency_ms,
                        "error": str(e),
                    }
                )
                raise

    app.add_middleware(RequestLoggingMiddleware)
