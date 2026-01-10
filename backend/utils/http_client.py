"""
Production HTTP Client
======================

HTTP client wrapper with:
- Configurable timeouts
- Retry with exponential backoff
- Circuit breaker integration
- Request/response logging

NEVER make external calls without timeouts.
NEVER retry indefinitely.
"""

import asyncio
import logging
import time
from typing import Optional, Dict, Any, Callable
from dataclasses import dataclass
from functools import wraps
from enum import Enum

import httpx

logger = logging.getLogger(__name__)


class RetryStrategy(str, Enum):
    """Retry strategies."""
    EXPONENTIAL = "exponential"
    LINEAR = "linear"
    NONE = "none"


@dataclass
class RetryConfig:
    """Retry configuration."""
    max_retries: int = 3
    base_delay_seconds: float = 1.0
    max_delay_seconds: float = 30.0
    strategy: RetryStrategy = RetryStrategy.EXPONENTIAL
    retry_on_status: tuple = (429, 500, 502, 503, 504)
    retry_on_exception: tuple = (httpx.TimeoutException, httpx.ConnectError)


@dataclass
class TimeoutConfig:
    """Timeout configuration."""
    connect_timeout: float = 5.0      # Connection timeout
    read_timeout: float = 30.0        # Read timeout
    write_timeout: float = 10.0       # Write timeout
    pool_timeout: float = 5.0         # Connection pool timeout

    def to_httpx_timeout(self) -> httpx.Timeout:
        """Convert to httpx Timeout object."""
        return httpx.Timeout(
            connect=self.connect_timeout,
            read=self.read_timeout,
            write=self.write_timeout,
            pool=self.pool_timeout,
        )


# Default configurations
DEFAULT_TIMEOUT = TimeoutConfig()
DEFAULT_RETRY = RetryConfig()

# Preset configurations for different services
AI_SERVICE_TIMEOUT = TimeoutConfig(
    connect_timeout=5.0,
    read_timeout=60.0,  # AI calls can be slow
    write_timeout=30.0,
    pool_timeout=5.0,
)

AI_SERVICE_RETRY = RetryConfig(
    max_retries=2,  # Limit retries for expensive AI calls
    base_delay_seconds=2.0,
    max_delay_seconds=10.0,
)

WEBHOOK_TIMEOUT = TimeoutConfig(
    connect_timeout=3.0,
    read_timeout=10.0,
    write_timeout=5.0,
    pool_timeout=3.0,
)


class ProductionHTTPClient:
    """
    Production-grade HTTP client.

    Usage:
        client = ProductionHTTPClient(
            base_url="https://api.example.com",
            timeout=AI_SERVICE_TIMEOUT,
            retry=AI_SERVICE_RETRY,
        )

        response = await client.get("/endpoint")
    """

    def __init__(
        self,
        base_url: str = "",
        timeout: TimeoutConfig = None,
        retry: RetryConfig = None,
        headers: Dict[str, str] = None,
        circuit_breaker=None,  # Optional CircuitBreaker instance
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout or DEFAULT_TIMEOUT
        self.retry = retry or DEFAULT_RETRY
        self.default_headers = headers or {}
        self.circuit_breaker = circuit_breaker

        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout.to_httpx_timeout(),
                headers=self.default_headers,
            )
        return self._client

    async def close(self) -> None:
        """Close the HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None

    async def request(
        self,
        method: str,
        url: str,
        **kwargs,
    ) -> httpx.Response:
        """
        Make an HTTP request with retries and circuit breaker.

        Args:
            method: HTTP method
            url: URL path (will be joined with base_url)
            **kwargs: Additional arguments for httpx

        Returns:
            httpx.Response

        Raises:
            httpx.HTTPError: On failure after retries
        """
        # Check circuit breaker
        if self.circuit_breaker:
            can_execute = await self.circuit_breaker.can_execute()
            if not can_execute:
                raise Exception("Circuit breaker is OPEN")

        client = await self._get_client()
        last_exception = None

        for attempt in range(self.retry.max_retries + 1):
            try:
                start_time = time.monotonic()

                response = await client.request(method, url, **kwargs)

                duration_ms = (time.monotonic() - start_time) * 1000

                # Log request
                logger.info(
                    f"HTTP {method} {url} -> {response.status_code} "
                    f"({duration_ms:.0f}ms)"
                )

                # Check if we should retry on this status
                if response.status_code in self.retry.retry_on_status:
                    if attempt < self.retry.max_retries:
                        delay = self._calculate_delay(attempt)
                        logger.warning(
                            f"Retrying {method} {url} after {delay:.1f}s "
                            f"(status={response.status_code}, attempt={attempt + 1})"
                        )
                        await asyncio.sleep(delay)
                        continue

                # Record success with circuit breaker
                if self.circuit_breaker:
                    await self.circuit_breaker.record_success()

                return response

            except self.retry.retry_on_exception as e:
                last_exception = e
                logger.warning(
                    f"Request failed: {method} {url} - {e} "
                    f"(attempt={attempt + 1}/{self.retry.max_retries + 1})"
                )

                if attempt < self.retry.max_retries:
                    delay = self._calculate_delay(attempt)
                    await asyncio.sleep(delay)
                else:
                    # Record failure with circuit breaker
                    if self.circuit_breaker:
                        await self.circuit_breaker.record_failure()

            except Exception as e:
                # Record failure with circuit breaker
                if self.circuit_breaker:
                    await self.circuit_breaker.record_failure()
                raise

        # All retries exhausted
        if last_exception:
            raise last_exception

        raise Exception(f"Request failed after {self.retry.max_retries + 1} attempts")

    def _calculate_delay(self, attempt: int) -> float:
        """Calculate retry delay based on strategy."""
        if self.retry.strategy == RetryStrategy.EXPONENTIAL:
            delay = self.retry.base_delay_seconds * (2 ** attempt)
        elif self.retry.strategy == RetryStrategy.LINEAR:
            delay = self.retry.base_delay_seconds * (attempt + 1)
        else:
            delay = self.retry.base_delay_seconds

        return min(delay, self.retry.max_delay_seconds)

    # Convenience methods

    async def get(self, url: str, **kwargs) -> httpx.Response:
        """GET request."""
        return await self.request("GET", url, **kwargs)

    async def post(self, url: str, **kwargs) -> httpx.Response:
        """POST request."""
        return await self.request("POST", url, **kwargs)

    async def put(self, url: str, **kwargs) -> httpx.Response:
        """PUT request."""
        return await self.request("PUT", url, **kwargs)

    async def delete(self, url: str, **kwargs) -> httpx.Response:
        """DELETE request."""
        return await self.request("DELETE", url, **kwargs)

    async def patch(self, url: str, **kwargs) -> httpx.Response:
        """PATCH request."""
        return await self.request("PATCH", url, **kwargs)


def with_timeout(timeout_seconds: float):
    """
    Decorator to add timeout to async functions.

    Usage:
        @with_timeout(30.0)
        async def slow_operation():
            ...
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                return await asyncio.wait_for(
                    func(*args, **kwargs),
                    timeout=timeout_seconds
                )
            except asyncio.TimeoutError:
                logger.error(f"Timeout ({timeout_seconds}s) for {func.__name__}")
                raise
        return wrapper
    return decorator


def with_retry(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    exceptions: tuple = (Exception,),
):
    """
    Decorator to add retry logic to async functions.

    Usage:
        @with_retry(max_retries=3, base_delay=2.0)
        async def flaky_operation():
            ...
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            last_exception = None

            for attempt in range(max_retries + 1):
                try:
                    return await func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt < max_retries:
                        delay = min(base_delay * (2 ** attempt), max_delay)
                        logger.warning(
                            f"Retry {func.__name__} after {delay:.1f}s "
                            f"(attempt={attempt + 1}, error={e})"
                        )
                        await asyncio.sleep(delay)
                    else:
                        logger.error(
                            f"Failed {func.__name__} after {max_retries + 1} attempts"
                        )

            raise last_exception

        return wrapper
    return decorator


# Pre-configured clients for common services

def get_ai_client(
    base_url: str,
    api_key: str,
    circuit_breaker=None,
) -> ProductionHTTPClient:
    """Get HTTP client configured for AI services."""
    return ProductionHTTPClient(
        base_url=base_url,
        timeout=AI_SERVICE_TIMEOUT,
        retry=AI_SERVICE_RETRY,
        headers={"Authorization": f"Bearer {api_key}"},
        circuit_breaker=circuit_breaker,
    )


def get_webhook_client(
    base_url: str = "",
    headers: Dict[str, str] = None,
) -> ProductionHTTPClient:
    """Get HTTP client configured for webhooks."""
    return ProductionHTTPClient(
        base_url=base_url,
        timeout=WEBHOOK_TIMEOUT,
        retry=RetryConfig(max_retries=2),
        headers=headers,
    )
