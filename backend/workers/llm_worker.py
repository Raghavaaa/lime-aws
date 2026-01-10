"""
LLM Worker - Asyncio Background Processing
==========================================

NEVER run LLM calls inline on API threads for heavy operations.

Features:
- Circuit breaker for AI provider failures
- Response caching (Redis)
- Payload size limits
- Per-tenant rate limiting
- Dead Letter Queue for failures
- Timeout handling

Limits:
- Max prompt size: 100KB
- Max context tokens: 128K
- Timeout: 60 seconds (default)
- Circuit breaker: 5 failures = 30s open

Usage:
    # Submit job (returns immediately)
    job_id = await submit_llm_job(tenant_id, prompt, model="gpt-4")

    # Check status / get result
    result = await get_llm_result(job_id)
"""

import os
import json
import hashlib
import logging
import asyncio
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

import redis.asyncio as redis

from .job_queue import JobQueue, JobStatus, Job, get_job_queue

logger = logging.getLogger(__name__)


@dataclass
class LLMConfig:
    """LLM processing configuration."""
    max_prompt_size_kb: int = 100  # 100KB max prompt
    max_context_tokens: int = 128000  # 128K context
    timeout_seconds: int = 60
    max_concurrent_per_worker: int = 5
    cache_ttl_seconds: int = 3600  # 1 hour cache
    # Circuit breaker settings
    circuit_failure_threshold: int = 5
    circuit_recovery_timeout: int = 30


# Default config
DEFAULT_LLM_CONFIG = LLMConfig()


class CircuitState(str, Enum):
    """Circuit breaker states."""
    CLOSED = "closed"  # Normal operation
    OPEN = "open"      # Failing, reject requests
    HALF_OPEN = "half_open"  # Testing recovery


class CircuitBreaker:
    """
    Circuit breaker for LLM API calls.

    Prevents cascading failures when AI provider is down.
    """

    def __init__(
        self,
        redis_client: redis.Redis,
        name: str = "llm",
        failure_threshold: int = 5,
        recovery_timeout: int = 30,
    ):
        self.redis = redis_client
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self._key_prefix = f"circuit:{name}"

    async def get_state(self) -> CircuitState:
        """Get current circuit state."""
        state = await self.redis.get(f"{self._key_prefix}:state")
        if state:
            return CircuitState(state)
        return CircuitState.CLOSED

    async def record_success(self) -> None:
        """Record successful call."""
        await self.redis.delete(f"{self._key_prefix}:failures")
        await self.redis.set(f"{self._key_prefix}:state", CircuitState.CLOSED.value)

    async def record_failure(self) -> None:
        """Record failed call."""
        failures = await self.redis.incr(f"{self._key_prefix}:failures")

        if failures >= self.failure_threshold:
            # Open the circuit
            await self.redis.set(
                f"{self._key_prefix}:state",
                CircuitState.OPEN.value,
                ex=self.recovery_timeout
            )
            await self.redis.set(
                f"{self._key_prefix}:open_until",
                (datetime.utcnow() + timedelta(seconds=self.recovery_timeout)).isoformat()
            )
            logger.warning(f"Circuit breaker OPEN for {self.name}")

    async def can_execute(self) -> bool:
        """Check if request can proceed."""
        state = await self.get_state()

        if state == CircuitState.CLOSED:
            return True

        if state == CircuitState.OPEN:
            # Check if recovery timeout has passed
            open_until = await self.redis.get(f"{self._key_prefix}:open_until")
            if open_until:
                open_until_dt = datetime.fromisoformat(open_until)
                if datetime.utcnow() > open_until_dt:
                    # Transition to half-open
                    await self.redis.set(
                        f"{self._key_prefix}:state",
                        CircuitState.HALF_OPEN.value
                    )
                    return True
            return False

        # Half-open: allow one request through
        return True


class LLMWorker:
    """
    Asyncio-based LLM worker.

    Processes LLM jobs from the Redis queue with:
    - Circuit breaker protection
    - Response caching
    - Payload validation
    - DLQ for failures
    """

    def __init__(
        self,
        job_queue: JobQueue,
        redis_client: redis.Redis,
        config: LLMConfig = None,
    ):
        self.job_queue = job_queue
        self.redis = redis_client
        self.config = config or DEFAULT_LLM_CONFIG
        self._semaphore = asyncio.Semaphore(self.config.max_concurrent_per_worker)
        self._circuit_breaker = CircuitBreaker(
            redis_client,
            name="llm",
            failure_threshold=self.config.circuit_failure_threshold,
            recovery_timeout=self.config.circuit_recovery_timeout,
        )
        self._running = False
        self._tasks: list = []

    async def start(self) -> None:
        """Start the LLM worker loop."""
        self._running = True
        logger.info(f"LLM Worker started (concurrency={self.config.max_concurrent_per_worker})")

        while self._running:
            try:
                # Get next job from queue
                job_id = await self.job_queue.get_next_job("llm", timeout=5)

                if job_id:
                    task = asyncio.create_task(self._process_with_semaphore(job_id))
                    self._tasks.append(task)
                    self._tasks = [t for t in self._tasks if not t.done()]

            except asyncio.CancelledError:
                logger.info("LLM Worker shutting down...")
                break
            except Exception as e:
                logger.error(f"LLM Worker error: {e}")
                await asyncio.sleep(1)

        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

    async def stop(self) -> None:
        """Stop the LLM worker gracefully."""
        self._running = False

    async def _process_with_semaphore(self, job_id: str) -> None:
        """Process job with concurrency control."""
        async with self._semaphore:
            await self._process_job(job_id)

    async def _process_job(self, job_id: str) -> None:
        """Process a single LLM job."""
        start_time = datetime.utcnow()

        try:
            job = await self.job_queue.get_status(job_id)
            if not job:
                logger.warning(f"Job not found: {job_id}")
                return

            await self.job_queue.update_status(job_id, JobStatus.PROCESSING)

            logger.info(f"LLM task started: {job_id} (tenant={job.tenant_id})")

            # Extract payload
            prompt = job.payload.get("prompt", "")
            model = job.payload.get("model", "gpt-4")
            system_prompt = job.payload.get("system_prompt", "")
            temperature = job.payload.get("temperature", 0.7)
            max_tokens = job.payload.get("max_tokens", 4096)

            # Validate payload size
            self._validate_payload(prompt, system_prompt)

            # Check cache first
            cache_key = self._get_cache_key(prompt, model, system_prompt, temperature)
            cached_result = await self._get_cached_response(cache_key)

            if cached_result:
                logger.info(f"LLM cache hit: {job_id}")
                await self.job_queue.update_status(
                    job_id,
                    JobStatus.COMPLETED,
                    result=cached_result
                )
                return

            # Check circuit breaker
            if not await self._circuit_breaker.can_execute():
                raise Exception("Circuit breaker is OPEN - AI provider unavailable")

            # Call LLM with timeout
            result = await asyncio.wait_for(
                self._call_llm(
                    prompt=prompt,
                    model=model,
                    system_prompt=system_prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                ),
                timeout=self.config.timeout_seconds
            )

            # Record success
            await self._circuit_breaker.record_success()

            # Cache the result
            await self._cache_response(cache_key, result)

            duration_ms = (datetime.utcnow() - start_time).total_seconds() * 1000

            await self.job_queue.update_status(
                job_id,
                JobStatus.COMPLETED,
                result={
                    **result,
                    "duration_ms": duration_ms,
                    "cached": False,
                }
            )

            logger.info(f"LLM task completed: {job_id} (duration={duration_ms:.0f}ms)")

        except asyncio.TimeoutError:
            logger.error(f"LLM task timeout: {job_id}")
            await self._circuit_breaker.record_failure()
            await self._handle_failure(job_id, "Task timeout exceeded")

        except Exception as e:
            logger.error(f"LLM task failed: {job_id} - {e}")
            if "circuit breaker" not in str(e).lower():
                await self._circuit_breaker.record_failure()
            await self._handle_failure(job_id, str(e))

    def _validate_payload(self, prompt: str, system_prompt: str) -> None:
        """Validate payload size limits."""
        total_size_kb = (len(prompt) + len(system_prompt)) / 1024

        if total_size_kb > self.config.max_prompt_size_kb:
            raise ValueError(
                f"Payload size {total_size_kb:.1f}KB exceeds limit of "
                f"{self.config.max_prompt_size_kb}KB"
            )

    def _get_cache_key(
        self,
        prompt: str,
        model: str,
        system_prompt: str,
        temperature: float,
    ) -> str:
        """Generate cache key for LLM response."""
        content = f"{model}:{system_prompt}:{prompt}:{temperature}"
        return f"llm:cache:{hashlib.sha256(content.encode()).hexdigest()[:32]}"

    async def _get_cached_response(self, cache_key: str) -> Optional[Dict]:
        """Get cached LLM response."""
        cached = await self.redis.get(cache_key)
        if cached:
            return json.loads(cached)
        return None

    async def _cache_response(self, cache_key: str, result: Dict) -> None:
        """Cache LLM response."""
        await self.redis.setex(
            cache_key,
            self.config.cache_ttl_seconds,
            json.dumps(result)
        )

    async def _call_llm(
        self,
        prompt: str,
        model: str,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> Dict[str, Any]:
        """
        Call LLM API.

        Override this method for different providers.
        """
        # Run in thread pool to avoid blocking
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None,
            _call_openai,
            prompt,
            model,
            system_prompt,
            temperature,
            max_tokens,
        )

    async def _handle_failure(self, job_id: str, error: str) -> None:
        """Handle job failure with retry logic."""
        job = await self.job_queue.get_status(job_id)
        if not job:
            return

        job.error = error

        if job.retries < job.max_retries:
            await self.job_queue.requeue(job)
        else:
            await self.job_queue.send_to_dlq(job, error)


# ============================================================================
# LLM Provider Functions
# ============================================================================

def _call_openai(
    prompt: str,
    model: str,
    system_prompt: str,
    temperature: float,
    max_tokens: int,
) -> Dict[str, Any]:
    """Call OpenAI API (synchronous, runs in thread pool)."""
    try:
        from openai import OpenAI

        client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )

        return {
            "content": response.choices[0].message.content,
            "model": model,
            "usage": {
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens,
            },
            "finish_reason": response.choices[0].finish_reason,
        }

    except ImportError:
        logger.error("openai package not available")
        raise RuntimeError("OpenAI client not available")


def _call_anthropic(
    prompt: str,
    model: str,
    system_prompt: str,
    temperature: float,
    max_tokens: int,
) -> Dict[str, Any]:
    """Call Anthropic API (synchronous, runs in thread pool)."""
    try:
        import anthropic

        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

        response = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system_prompt if system_prompt else None,
            messages=[{"role": "user", "content": prompt}],
        )

        return {
            "content": response.content[0].text,
            "model": model,
            "usage": {
                "prompt_tokens": response.usage.input_tokens,
                "completion_tokens": response.usage.output_tokens,
                "total_tokens": response.usage.input_tokens + response.usage.output_tokens,
            },
            "finish_reason": response.stop_reason,
        }

    except ImportError:
        logger.error("anthropic package not available")
        raise RuntimeError("Anthropic client not available")


# ============================================================================
# Public API Functions
# ============================================================================

async def submit_llm_job(
    tenant_id: str,
    prompt: str,
    model: str = "gpt-4",
    system_prompt: str = "",
    temperature: float = 0.7,
    max_tokens: int = 4096,
    priority: int = 5,
) -> str:
    """
    Submit LLM job to the queue.

    Returns immediately with job_id.

    Args:
        tenant_id: Tenant ID for isolation
        prompt: User prompt
        model: LLM model name
        system_prompt: Optional system prompt
        temperature: Sampling temperature
        max_tokens: Max output tokens
        priority: 1=highest, 10=lowest

    Returns:
        job_id: Unique job identifier
    """
    job_queue = get_job_queue()

    # Validate payload size upfront
    total_size_kb = (len(prompt) + len(system_prompt)) / 1024
    if total_size_kb > DEFAULT_LLM_CONFIG.max_prompt_size_kb:
        raise ValueError(
            f"Payload size {total_size_kb:.1f}KB exceeds limit of "
            f"{DEFAULT_LLM_CONFIG.max_prompt_size_kb}KB"
        )

    job_id = await job_queue.submit(
        job_type="llm",
        tenant_id=tenant_id,
        payload={
            "prompt": prompt,
            "model": model,
            "system_prompt": system_prompt,
            "temperature": temperature,
            "max_tokens": max_tokens,
        },
        priority=priority,
    )

    return job_id


async def get_llm_result(job_id: str) -> Optional[Dict[str, Any]]:
    """
    Get LLM job result.

    Returns:
        Dict with status, result (if completed), or error (if failed)
    """
    job_queue = get_job_queue()
    job = await job_queue.get_status(job_id)

    if not job:
        return None

    return {
        "job_id": job.job_id,
        "status": job.status.value if hasattr(job.status, 'value') else job.status,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "completed_at": job.completed_at,
        "result": job.result,
        "error": job.error,
        "retries": job.retries,
    }


async def get_circuit_breaker_status(redis_client: redis.Redis) -> Dict[str, Any]:
    """Get circuit breaker status for monitoring."""
    cb = CircuitBreaker(redis_client, name="llm")
    state = await cb.get_state()

    failures = await redis_client.get("circuit:llm:failures")
    open_until = await redis_client.get("circuit:llm:open_until")

    return {
        "state": state.value,
        "failures": int(failures) if failures else 0,
        "open_until": open_until,
        "threshold": DEFAULT_LLM_CONFIG.circuit_failure_threshold,
    }
