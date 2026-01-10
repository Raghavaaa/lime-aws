"""
Background Workers (No Celery)
==============================

Lightweight async worker system using:
- asyncio for concurrency
- Redis for job queue
- Semaphores for rate limiting
- Circuit breakers for AI providers

No Celery, no Kombu, no extra dependencies.

Usage:
    from workers import JobQueue, submit_ocr_job, submit_llm_job

    # Initialize (once at startup)
    import redis.asyncio as redis
    redis_client = redis.from_url("redis://localhost:6379")
    job_queue = get_job_queue(redis_client)

    # Submit OCR job (returns immediately)
    job_id = await submit_ocr_job(tenant_id, file_path)

    # Submit LLM job (returns immediately)
    job_id = await submit_llm_job(tenant_id, prompt, model="gpt-4")

    # Check status
    status = await get_ocr_status(job_id)
    result = await get_llm_result(job_id)

    # Start workers (in separate process)
    ocr_worker = OCRWorker(job_queue)
    llm_worker = LLMWorker(job_queue, redis_client)
    await asyncio.gather(
        ocr_worker.start(),
        llm_worker.start(),
    )
"""

from .job_queue import (
    JobQueue,
    JobStatus,
    Job,
    get_job_queue,
)
from .ocr_worker import (
    OCRWorker,
    OCRConfig,
    submit_ocr_job,
    get_ocr_status,
)
from .llm_worker import (
    LLMWorker,
    LLMConfig,
    CircuitBreaker,
    CircuitState,
    submit_llm_job,
    get_llm_result,
    get_circuit_breaker_status,
)

__all__ = [
    # Job Queue
    'JobQueue',
    'JobStatus',
    'Job',
    'get_job_queue',

    # OCR
    'OCRWorker',
    'OCRConfig',
    'submit_ocr_job',
    'get_ocr_status',

    # LLM
    'LLMWorker',
    'LLMConfig',
    'CircuitBreaker',
    'CircuitState',
    'submit_llm_job',
    'get_llm_result',
    'get_circuit_breaker_status',
]
