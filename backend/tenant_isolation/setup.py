"""
Tenant Isolation Setup
======================

Initialize all tenant isolation components on application startup.

Usage:
    from tenant_isolation.setup import init_tenant_isolation

    # In FastAPI startup
    @app.on_event("startup")
    async def startup():
        await init_tenant_isolation(app)
"""

import os
import logging
from typing import Optional

from fastapi import FastAPI

from .runtime_guard import startup_guard, get_runtime_guard
from .observability import setup_signoz, instrument_fastapi, get_system_metrics
from .autoscale import get_autoscale_monitor, create_metrics_endpoint, create_health_endpoint

logger = logging.getLogger(__name__)


async def init_tenant_isolation(
    app: FastAPI,
    service_name: str = "legalindia-backend",
    enable_signoz: bool = True,
    enable_metrics_endpoint: bool = True,
    enable_health_endpoint: bool = True,
) -> None:
    """
    Initialize tenant isolation infrastructure.

    Args:
        app: FastAPI application instance
        service_name: Service name for observability
        enable_signoz: Enable SigNoz tracing/metrics
        enable_metrics_endpoint: Add /metrics endpoint
        enable_health_endpoint: Add /health endpoint
    """
    logger.info("Initializing tenant isolation infrastructure...")

    # 1. Runtime guard - validates AUTH_BYPASS configuration
    startup_guard()
    guard = get_runtime_guard()
    logger.info(f"Runtime mode: {guard.runtime_mode.value}")

    # 2. Setup SigNoz observability (OpenTelemetry)
    if enable_signoz:
        signoz_endpoint = os.getenv("SIGNOZ_ENDPOINT", "localhost:4317")
        environment = os.getenv("ENVIRONMENT", "development")

        setup_signoz(
            service_name=service_name,
            environment=environment,
            signoz_endpoint=signoz_endpoint
        )

        # Instrument FastAPI with OpenTelemetry
        instrument_fastapi(app)

        logger.info(f"SigNoz configured: {service_name} -> {signoz_endpoint}")

    # 3. Setup auto-scale monitor
    monitor = get_autoscale_monitor()

    # 4. Add endpoints
    if enable_metrics_endpoint:
        app.add_api_route(
            "/metrics",
            create_metrics_endpoint(),
            methods=["GET"],
            tags=["monitoring"],
            include_in_schema=False
        )
        logger.info("Metrics endpoint added: /metrics")

    if enable_health_endpoint:
        app.add_api_route(
            "/health",
            create_health_endpoint(monitor),
            methods=["GET"],
            tags=["monitoring"]
        )
        logger.info("Health endpoint added: /health")

    logger.info("Tenant isolation infrastructure initialized")


def configure_logging(
    level: str = "INFO",
    format_string: Optional[str] = None
) -> None:
    """
    Configure logging for the application.

    Args:
        level: Log level (DEBUG, INFO, WARNING, ERROR)
        format_string: Custom format string
    """
    if format_string is None:
        format_string = (
            "%(asctime)s | %(levelname)-8s | %(name)s:%(lineno)d | %(message)s"
        )

    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format=format_string,
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # Reduce noise from third-party libraries
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("asyncio").setLevel(logging.WARNING)


# Quick setup for main.py
def quick_setup(app: FastAPI) -> None:
    """
    Quick setup for development.

    Usage:
        from fastapi import FastAPI
        from tenant_isolation.setup import quick_setup

        app = FastAPI()
        quick_setup(app)
    """
    configure_logging(level=os.getenv("LOG_LEVEL", "INFO"))

    @app.on_event("startup")
    async def _startup():
        await init_tenant_isolation(app)
