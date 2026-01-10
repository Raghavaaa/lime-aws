"""
Telemetry Configuration
=======================

Simple observability setup for production:
- CloudWatch Logs (structured JSON)
- CloudWatch Metrics (via EMF or custom)
- AWS X-Ray (optional, for distributed tracing)

No SigNoz, no ClickHouse, no OpenTelemetry complexity.
"""

import os
import logging
from typing import Optional

from fastapi import FastAPI

from .cloudwatch import (
    configure_cloudwatch_logging,
    log_request_middleware,
    get_logger,
)

logger = logging.getLogger(__name__)


def setup_telemetry(
    app: FastAPI,
    service_name: str = "legalindia-backend",
    enable_xray: bool = False,
):
    """
    Set up observability for the FastAPI app.

    Args:
        app: FastAPI application
        service_name: Service name for logging
        enable_xray: Enable AWS X-Ray tracing (requires aws-xray-sdk)
    """
    # Configure CloudWatch JSON logging
    log_level = os.getenv("LOG_LEVEL", "INFO")
    configure_cloudwatch_logging(level=log_level, service_name=service_name)

    # Add request logging middleware
    log_request_middleware(app)

    # Optional: AWS X-Ray
    if enable_xray and os.getenv("AWS_XRAY_DAEMON_ADDRESS"):
        try:
            from aws_xray_sdk.core import xray_recorder
            from aws_xray_sdk.ext.fastapi.middleware import XRayMiddleware

            xray_recorder.configure(service=service_name)
            app.add_middleware(XRayMiddleware, recorder=xray_recorder)
            logger.info(f"AWS X-Ray enabled for {service_name}")

        except ImportError:
            logger.warning("aws-xray-sdk not installed - X-Ray disabled")

    logger.info(f"Telemetry configured: {service_name}")
    logger.info(f"  Log level: {log_level}")
    logger.info(f"  Format: CloudWatch JSON")
    logger.info(f"  X-Ray: {'enabled' if enable_xray else 'disabled'}")


def get_tracer(name: str = __name__):
    """
    Get a tracer instance.

    For CloudWatch, this just returns a logger.
    For X-Ray, this would return an X-Ray segment.
    """
    return get_logger(name)


def get_meter(name: str = __name__):
    """
    Get a meter instance for metrics.

    For CloudWatch, metrics are logged as structured JSON.
    CloudWatch Logs Insights can query and aggregate them.
    """
    return get_logger(name)
