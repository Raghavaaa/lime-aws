"""
Redis Job Queue (No Celery)
============================

Lightweight async job queue using Redis lists + streams.

Features:
- Job submission (returns immediately)
- Job status tracking
- Dead Letter Queue (DLQ) after 3 retries
- Priority queues
- Concurrency limits via semaphores

No Celery, no Kombu - just Redis + asyncio.
"""

import os
import json
import asyncio
import logging
import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, Callable, List
from enum import Enum
from dataclasses import dataclass, asdict

import redis.asyncio as redis

logger = logging.getLogger(__name__)


class JobStatus(str, Enum):
    """Job status states."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    DLQ = "dlq"  # Dead Letter Queue


@dataclass
class Job:
    """Job definition."""
    job_id: str
    job_type: str  # "ocr", "llm", etc.
    tenant_id: str
    payload: Dict[str, Any]
    status: JobStatus = JobStatus.PENDING
    created_at: str = None
    started_at: str = None
    completed_at: str = None
    result: Optional[Dict] = None
    error: Optional[str] = None
    retries: int = 0
    max_retries: int = 3
    priority: int = 5  # 1=highest, 10=lowest

    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.utcnow().isoformat()

    def to_dict(self) -> Dict:
        return {
            "job_id": self.job_id,
            "job_type": self.job_type,
            "tenant_id": self.tenant_id,
            "payload": self.payload,
            "status": self.status.value if isinstance(self.status, JobStatus) else self.status,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "result": self.result,
            "error": self.error,
            "retries": self.retries,
            "max_retries": self.max_retries,
            "priority": self.priority,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "Job":
        data["status"] = JobStatus(data.get("status", "pending"))
        return cls(**data)


class JobQueue:
    """
    Redis-backed job queue.

    Queue structure:
    - jobs:queue:{job_type} → Redis List (FIFO queue)
    - jobs:status:{job_id} → Redis Hash (job details)
    - jobs:dlq → Dead Letter Queue
    """

    # Redis key prefixes
    QUEUE_PREFIX = "jobs:queue"
    STATUS_PREFIX = "jobs:status"
    DLQ_KEY = "jobs:dlq"
    METRICS_KEY = "jobs:metrics"

    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self._workers: Dict[str, asyncio.Task] = {}
        self._running = False

    async def submit(
        self,
        job_type: str,
        tenant_id: str,
        payload: Dict[str, Any],
        priority: int = 5,
        max_retries: int = 3,
    ) -> str:
        """
        Submit a job to the queue.

        Returns immediately with job_id.
        """
        job_id = f"{job_type}_{uuid.uuid4().hex[:12]}"

        job = Job(
            job_id=job_id,
            job_type=job_type,
            tenant_id=tenant_id,
            payload=payload,
            priority=priority,
            max_retries=max_retries,
        )

        # Store job status
        await self.redis.hset(
            f"{self.STATUS_PREFIX}:{job_id}",
            mapping={k: json.dumps(v) if isinstance(v, (dict, list)) else str(v)
                     for k, v in job.to_dict().items()}
        )

        # Set expiry (7 days)
        await self.redis.expire(f"{self.STATUS_PREFIX}:{job_id}", 604800)

        # Add to queue (LPUSH for FIFO with RPOP)
        queue_key = f"{self.QUEUE_PREFIX}:{job_type}"
        await self.redis.lpush(queue_key, job_id)

        # Update metrics
        await self._increment_metric(f"submitted:{job_type}")

        logger.info(f"Job submitted: {job_id} (type={job_type}, tenant={tenant_id})")

        return job_id

    async def get_status(self, job_id: str) -> Optional[Job]:
        """Get job status."""
        data = await self.redis.hgetall(f"{self.STATUS_PREFIX}:{job_id}")

        if not data:
            return None

        # Parse JSON fields
        parsed = {}
        for k, v in data.items():
            try:
                parsed[k] = json.loads(v)
            except (json.JSONDecodeError, TypeError):
                parsed[k] = v

        # Convert retries/priority to int
        if "retries" in parsed:
            parsed["retries"] = int(parsed["retries"])
        if "max_retries" in parsed:
            parsed["max_retries"] = int(parsed["max_retries"])
        if "priority" in parsed:
            parsed["priority"] = int(parsed["priority"])

        return Job.from_dict(parsed)

    async def update_status(
        self,
        job_id: str,
        status: JobStatus,
        result: Optional[Dict] = None,
        error: Optional[str] = None,
    ) -> None:
        """Update job status."""
        updates = {"status": status.value}

        if status == JobStatus.PROCESSING:
            updates["started_at"] = datetime.utcnow().isoformat()
        elif status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.DLQ):
            updates["completed_at"] = datetime.utcnow().isoformat()

        if result:
            updates["result"] = json.dumps(result)
        if error:
            updates["error"] = error

        await self.redis.hset(f"{self.STATUS_PREFIX}:{job_id}", mapping=updates)

    async def get_next_job(self, job_type: str, timeout: int = 5) -> Optional[str]:
        """
        Get next job from queue (blocking).

        Uses BRPOP for efficient blocking.
        """
        queue_key = f"{self.QUEUE_PREFIX}:{job_type}"
        result = await self.redis.brpop(queue_key, timeout=timeout)

        if result:
            _, job_id = result
            return job_id
        return None

    async def requeue(self, job: Job) -> None:
        """Requeue a job for retry."""
        job.retries += 1
        job.status = JobStatus.PENDING

        # Update status
        await self.redis.hset(
            f"{self.STATUS_PREFIX}:{job.job_id}",
            mapping={"retries": str(job.retries), "status": "pending", "error": job.error or ""}
        )

        # Add back to queue
        queue_key = f"{self.QUEUE_PREFIX}:{job.job_type}"
        await self.redis.lpush(queue_key, job.job_id)

        logger.info(f"Job requeued: {job.job_id} (retry {job.retries}/{job.max_retries})")

    async def send_to_dlq(self, job: Job, error: str) -> None:
        """Send failed job to Dead Letter Queue."""
        job.status = JobStatus.DLQ
        job.error = error

        # Update status
        await self.update_status(job.job_id, JobStatus.DLQ, error=error)

        # Add to DLQ list
        await self.redis.lpush(self.DLQ_KEY, json.dumps(job.to_dict()))

        # Update metrics
        await self._increment_metric(f"dlq:{job.job_type}")

        logger.warning(f"Job sent to DLQ: {job.job_id} (error={error})")

    async def get_queue_depth(self, job_type: str) -> int:
        """Get number of pending jobs in queue."""
        queue_key = f"{self.QUEUE_PREFIX}:{job_type}"
        return await self.redis.llen(queue_key)

    async def get_dlq_count(self) -> int:
        """Get number of jobs in DLQ."""
        return await self.redis.llen(self.DLQ_KEY)

    async def get_metrics(self) -> Dict[str, Any]:
        """Get queue metrics for observability."""
        metrics = {
            "queues": {},
            "dlq_count": await self.get_dlq_count(),
        }

        # Get queue depths for known types
        for job_type in ["ocr", "llm", "default"]:
            metrics["queues"][job_type] = {
                "depth": await self.get_queue_depth(job_type),
            }

        return metrics

    async def _increment_metric(self, metric: str) -> None:
        """Increment a metric counter."""
        await self.redis.hincrby(self.METRICS_KEY, metric, 1)


# Singleton instance
_job_queue: Optional[JobQueue] = None


def get_job_queue(redis_client: redis.Redis = None) -> JobQueue:
    """Get or create job queue instance."""
    global _job_queue

    if _job_queue is None and redis_client:
        _job_queue = JobQueue(redis_client)

    if _job_queue is None:
        raise RuntimeError("Job queue not initialized")

    return _job_queue
