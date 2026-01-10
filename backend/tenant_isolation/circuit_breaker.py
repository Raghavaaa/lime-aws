"""
Circuit Breaker - External API Resilience
==========================================

Prevents cascading failures when external APIs (IndiaKanoon, etc.) fail.

States:
- CLOSED: Normal operation, requests pass through
- OPEN: Circuit tripped, fast-fail all requests
- HALF_OPEN: Testing if service recovered

Usage:
    from tenant_isolation import get_circuit_breaker

    breaker = get_circuit_breaker("indiakanoon")

    async with breaker:
        result = await call_indiakanoon_api()
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, Callable, TypeVar, Generic
from enum import Enum
from dataclasses import dataclass, field
import functools

logger = logging.getLogger(__name__)

T = TypeVar('T')


class CircuitState(str, Enum):
    """Circuit breaker states."""
    CLOSED = "closed"     # Normal operation
    OPEN = "open"         # Fast-fail mode
    HALF_OPEN = "half_open"  # Testing recovery


class CircuitBreakerError(Exception):
    """Raised when circuit is open."""

    def __init__(self, service: str, state: CircuitState, retry_after: Optional[datetime] = None):
        self.service = service
        self.state = state
        self.retry_after = retry_after
        message = f"Circuit breaker OPEN for {service}. "
        if retry_after:
            message += f"Retry after {retry_after.isoformat()}"
        super().__init__(message)


@dataclass
class CircuitStats:
    """Statistics for circuit breaker."""
    total_calls: int = 0
    successful_calls: int = 0
    failed_calls: int = 0
    rejected_calls: int = 0  # Calls rejected when OPEN
    last_failure: Optional[datetime] = None
    last_success: Optional[datetime] = None
    consecutive_failures: int = 0
    consecutive_successes: int = 0


@dataclass
class CircuitConfig:
    """Configuration for circuit breaker."""
    # Failure threshold to trip circuit
    failure_threshold: int = 5

    # Consecutive successes to close circuit
    success_threshold: int = 3

    # Time to wait before testing recovery
    reset_timeout_seconds: int = 30

    # Time window for counting failures
    failure_window_seconds: int = 60

    # Maximum concurrent requests in HALF_OPEN
    half_open_max_calls: int = 3

    # Timeout for individual calls
    call_timeout_seconds: float = 30.0


class CircuitBreaker:
    """
    Circuit breaker implementation.

    Prevents cascading failures by fast-failing when a service is down.
    """

    # Global registry of circuit breakers
    _breakers: Dict[str, 'CircuitBreaker'] = {}

    def __init__(
        self,
        service_name: str,
        config: Optional[CircuitConfig] = None
    ):
        """
        Initialize circuit breaker.

        Args:
            service_name: Name of the service being protected
            config: Circuit breaker configuration
        """
        self.service_name = service_name
        self.config = config or CircuitConfig()
        self.state = CircuitState.CLOSED
        self.stats = CircuitStats()
        self._last_state_change = datetime.utcnow()
        self._half_open_calls = 0
        self._lock = asyncio.Lock()

        # Register in global registry
        CircuitBreaker._breakers[service_name] = self

    @classmethod
    def get(cls, service_name: str) -> Optional['CircuitBreaker']:
        """Get a circuit breaker by name."""
        return cls._breakers.get(service_name)

    @property
    def is_closed(self) -> bool:
        """Check if circuit is closed (normal operation)."""
        return self.state == CircuitState.CLOSED

    @property
    def is_open(self) -> bool:
        """Check if circuit is open (fast-fail)."""
        return self.state == CircuitState.OPEN

    @property
    def is_half_open(self) -> bool:
        """Check if circuit is half-open (testing)."""
        return self.state == CircuitState.HALF_OPEN

    def _should_attempt_reset(self) -> bool:
        """Check if we should attempt to reset the circuit."""
        if self.state != CircuitState.OPEN:
            return False

        elapsed = (datetime.utcnow() - self._last_state_change).total_seconds()
        return elapsed >= self.config.reset_timeout_seconds

    async def _transition_to(self, new_state: CircuitState) -> None:
        """Transition to a new state."""
        old_state = self.state
        self.state = new_state
        self._last_state_change = datetime.utcnow()

        if new_state == CircuitState.HALF_OPEN:
            self._half_open_calls = 0

        logger.info(
            f"Circuit breaker {self.service_name}: {old_state.value} -> {new_state.value}"
        )

    async def record_success(self) -> None:
        """Record a successful call."""
        async with self._lock:
            self.stats.total_calls += 1
            self.stats.successful_calls += 1
            self.stats.consecutive_successes += 1
            self.stats.consecutive_failures = 0
            self.stats.last_success = datetime.utcnow()

            if self.state == CircuitState.HALF_OPEN:
                self._half_open_calls -= 1

                if self.stats.consecutive_successes >= self.config.success_threshold:
                    await self._transition_to(CircuitState.CLOSED)

    async def record_failure(self, error: Optional[Exception] = None) -> None:
        """Record a failed call."""
        async with self._lock:
            self.stats.total_calls += 1
            self.stats.failed_calls += 1
            self.stats.consecutive_failures += 1
            self.stats.consecutive_successes = 0
            self.stats.last_failure = datetime.utcnow()

            if self.state == CircuitState.HALF_OPEN:
                self._half_open_calls -= 1
                # Any failure in HALF_OPEN trips back to OPEN
                await self._transition_to(CircuitState.OPEN)

            elif self.state == CircuitState.CLOSED:
                if self.stats.consecutive_failures >= self.config.failure_threshold:
                    await self._transition_to(CircuitState.OPEN)
                    logger.warning(
                        f"Circuit OPENED: {self.service_name} "
                        f"(consecutive_failures={self.stats.consecutive_failures})"
                    )

    async def allow_request(self) -> bool:
        """
        Check if a request should be allowed.

        Returns:
            True if request should proceed
        """
        async with self._lock:
            if self.state == CircuitState.CLOSED:
                return True

            if self.state == CircuitState.OPEN:
                if self._should_attempt_reset():
                    await self._transition_to(CircuitState.HALF_OPEN)
                    return True
                return False

            if self.state == CircuitState.HALF_OPEN:
                if self._half_open_calls < self.config.half_open_max_calls:
                    self._half_open_calls += 1
                    return True
                return False

            return False

    async def __aenter__(self) -> 'CircuitBreaker':
        """Context manager entry."""
        allowed = await self.allow_request()

        if not allowed:
            self.stats.rejected_calls += 1

            retry_after = self._last_state_change + timedelta(
                seconds=self.config.reset_timeout_seconds
            )

            raise CircuitBreakerError(
                service=self.service_name,
                state=self.state,
                retry_after=retry_after
            )

        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> bool:
        """Context manager exit."""
        if exc_type is None:
            await self.record_success()
        else:
            await self.record_failure(exc_val)

        # Don't suppress exceptions
        return False

    def get_stats(self) -> Dict[str, Any]:
        """Get circuit breaker statistics."""
        return {
            "service": self.service_name,
            "state": self.state.value,
            "total_calls": self.stats.total_calls,
            "successful_calls": self.stats.successful_calls,
            "failed_calls": self.stats.failed_calls,
            "rejected_calls": self.stats.rejected_calls,
            "consecutive_failures": self.stats.consecutive_failures,
            "consecutive_successes": self.stats.consecutive_successes,
            "last_failure": self.stats.last_failure.isoformat() if self.stats.last_failure else None,
            "last_success": self.stats.last_success.isoformat() if self.stats.last_success else None,
            "last_state_change": self._last_state_change.isoformat(),
        }

    async def reset(self) -> None:
        """Manually reset the circuit breaker."""
        async with self._lock:
            await self._transition_to(CircuitState.CLOSED)
            self.stats = CircuitStats()
            self._half_open_calls = 0


def circuit_breaker(
    service_name: str,
    config: Optional[CircuitConfig] = None
) -> Callable:
    """
    Decorator to wrap a function with circuit breaker.

    Usage:
        @circuit_breaker("indiakanoon")
        async def call_indiakanoon(query: str):
            pass
    """
    def decorator(func: Callable) -> Callable:
        breaker = CircuitBreaker(service_name, config)

        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            async with breaker:
                return await asyncio.wait_for(
                    func(*args, **kwargs),
                    timeout=breaker.config.call_timeout_seconds
                )

        # Attach breaker for access
        wrapper.circuit_breaker = breaker

        return wrapper

    return decorator


def get_circuit_breaker(
    service_name: str,
    config: Optional[CircuitConfig] = None
) -> CircuitBreaker:
    """
    Get or create a circuit breaker.

    Args:
        service_name: Name of the service
        config: Optional configuration

    Returns:
        CircuitBreaker instance
    """
    existing = CircuitBreaker.get(service_name)

    if existing:
        return existing

    return CircuitBreaker(service_name, config)


def get_all_circuit_stats() -> Dict[str, Dict[str, Any]]:
    """Get stats for all circuit breakers."""
    return {
        name: breaker.get_stats()
        for name, breaker in CircuitBreaker._breakers.items()
    }
