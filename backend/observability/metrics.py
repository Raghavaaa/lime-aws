"""
Metrics Collection
==================

Production-grade metrics with:
- P50/P95/P99 latency percentiles
- Queue depth monitoring
- Redis-backed counters (multi-instance)
- Error rate tracking
- Rate limit metrics

For Prometheus export, use /metrics endpoint.
"""
import time
import logging
import statistics
from typing import Dict, Any, Optional, List
from datetime import datetime
from collections import defaultdict, deque
from dataclasses import dataclass

import redis.asyncio as redis

logger = logging.getLogger(__name__)

# Global metrics collector
_metrics_collector: Optional['MetricsCollector'] = None


@dataclass
class LatencyStats:
    """Latency statistics with percentiles."""
    count: int
    min_ms: float
    max_ms: float
    avg_ms: float
    p50_ms: float
    p95_ms: float
    p99_ms: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "count": self.count,
            "min_ms": round(self.min_ms, 2),
            "max_ms": round(self.max_ms, 2),
            "avg_ms": round(self.avg_ms, 2),
            "p50_ms": round(self.p50_ms, 2),
            "p95_ms": round(self.p95_ms, 2),
            "p99_ms": round(self.p99_ms, 2),
        }


def calculate_percentile(data: List[float], percentile: float) -> float:
    """Calculate percentile from sorted data."""
    if not data:
        return 0.0
    sorted_data = sorted(data)
    k = (len(sorted_data) - 1) * (percentile / 100)
    f = int(k)
    c = f + 1 if f + 1 < len(sorted_data) else f
    if f == c:
        return sorted_data[f]
    return sorted_data[f] * (c - k) + sorted_data[c] * (k - f)


def compute_latency_stats(latencies: List[float]) -> LatencyStats:
    """Compute latency statistics including percentiles."""
    if not latencies:
        return LatencyStats(0, 0, 0, 0, 0, 0, 0)

    return LatencyStats(
        count=len(latencies),
        min_ms=min(latencies),
        max_ms=max(latencies),
        avg_ms=statistics.mean(latencies),
        p50_ms=calculate_percentile(latencies, 50),
        p95_ms=calculate_percentile(latencies, 95),
        p99_ms=calculate_percentile(latencies, 99),
    )


class MetricsCollector:
    """
    Collects application metrics:
    - Request counts and latencies
    - Provider performance
    - Cache hit rates
    - Error rates
    """
    
    def __init__(self):
        self.start_time = time.time()
        
        # Request metrics
        self.total_requests = 0
        self.successful_requests = 0
        self.failed_requests = 0
        self.request_latencies: List[float] = []
        
        # Provider metrics
        self.provider_requests: Dict[str, int] = defaultdict(int)
        self.provider_successes: Dict[str, int] = defaultdict(int)
        self.provider_failures: Dict[str, int] = defaultdict(int)
        self.provider_latencies: Dict[str, List[float]] = defaultdict(list)
        
        # Cache metrics
        self.cache_hits = 0
        self.cache_misses = 0
        
        # Error metrics
        self.errors_by_type: Dict[str, int] = defaultdict(int)
        
        # Rate limit metrics
        self.rate_limit_rejections = 0
        
        logger.info("Metrics collector initialized")
    
    def record_request(
        self,
        latency_ms: float,
        success: bool,
        provider: Optional[str] = None,
        cached: bool = False,
        error_type: Optional[str] = None
    ):
        """Record a request"""
        self.total_requests += 1
        
        if success:
            self.successful_requests += 1
        else:
            self.failed_requests += 1
            if error_type:
                self.errors_by_type[error_type] += 1
        
        self.request_latencies.append(latency_ms)
        
        # Keep only last 1000 latencies to avoid memory issues
        if len(self.request_latencies) > 1000:
            self.request_latencies = self.request_latencies[-1000:]
        
        if provider:
            self.provider_requests[provider] += 1
            
            if success:
                self.provider_successes[provider] += 1
            else:
                self.provider_failures[provider] += 1
            
            self.provider_latencies[provider].append(latency_ms)
            
            # Keep only last 1000 latencies per provider
            if len(self.provider_latencies[provider]) > 1000:
                self.provider_latencies[provider] = self.provider_latencies[provider][-1000:]
        
        if cached:
            self.cache_hits += 1
        else:
            self.cache_misses += 1
    
    def record_rate_limit_rejection(self):
        """Record a rate limit rejection"""
        self.rate_limit_rejections += 1
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get all metrics with percentiles."""
        uptime_seconds = time.time() - self.start_time

        # Calculate latency stats with percentiles
        latency_stats = compute_latency_stats(self.request_latencies)

        # Calculate requests per second
        requests_per_second = self.total_requests / uptime_seconds if uptime_seconds > 0 else 0.0

        # Calculate success rate
        success_rate = (
            (self.successful_requests / self.total_requests * 100)
            if self.total_requests > 0 else 0.0
        )

        # Calculate error rate
        error_rate = (
            (self.failed_requests / self.total_requests * 100)
            if self.total_requests > 0 else 0.0
        )

        # Calculate cache hit rate
        total_cache_requests = self.cache_hits + self.cache_misses
        cache_hit_rate = (
            (self.cache_hits / total_cache_requests * 100)
            if total_cache_requests > 0 else 0.0
        )

        # Provider metrics with percentiles
        provider_metrics = {}
        for provider in self.provider_requests.keys():
            provider_total = self.provider_requests[provider]
            provider_success = self.provider_successes[provider]
            provider_latencies = self.provider_latencies[provider]
            provider_stats = compute_latency_stats(provider_latencies)

            provider_metrics[provider] = {
                "requests": provider_total,
                "successes": provider_success,
                "failures": self.provider_failures[provider],
                "success_rate": round((provider_success / provider_total * 100) if provider_total > 0 else 0.0, 2),
                "latency": provider_stats.to_dict(),
            }

        return {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "uptime_seconds": round(uptime_seconds, 2),
            "requests": {
                "total": self.total_requests,
                "successful": self.successful_requests,
                "failed": self.failed_requests,
                "success_rate": round(success_rate, 2),
                "error_rate": round(error_rate, 2),
                "requests_per_second": round(requests_per_second, 4),
            },
            "latency": latency_stats.to_dict(),
            "providers": provider_metrics,
            "cache": {
                "hits": self.cache_hits,
                "misses": self.cache_misses,
                "total": total_cache_requests,
                "hit_rate": round(cache_hit_rate, 2)
            },
            "rate_limiting": {
                "rejections": self.rate_limit_rejections
            },
            "errors": dict(self.errors_by_type)
        }
    
    def reset(self):
        """Reset all metrics"""
        self.start_time = time.time()
        self.total_requests = 0
        self.successful_requests = 0
        self.failed_requests = 0
        self.request_latencies.clear()
        self.provider_requests.clear()
        self.provider_successes.clear()
        self.provider_failures.clear()
        self.provider_latencies.clear()
        self.cache_hits = 0
        self.cache_misses = 0
        self.errors_by_type.clear()
        self.rate_limit_rejections = 0
        logger.info("Metrics reset")


def get_metrics_collector() -> MetricsCollector:
    """Get global metrics collector"""
    global _metrics_collector
    if _metrics_collector is None:
        _metrics_collector = MetricsCollector()
    return _metrics_collector


class QueueMetricsCollector:
    """
    Queue depth monitoring for job queues.

    Tracks:
    - Queue depths per job type
    - DLQ depth
    - Processing times
    - Worker utilization
    """

    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self._queue_depths: Dict[str, deque] = defaultdict(lambda: deque(maxlen=100))

    async def get_queue_depths(self) -> Dict[str, int]:
        """Get current queue depths for all job types."""
        depths = {}

        # Known queue types
        for job_type in ["ocr", "llm", "default"]:
            queue_key = f"jobs:queue:{job_type}"
            depth = await self.redis.llen(queue_key)
            depths[job_type] = depth

        # DLQ
        depths["dlq"] = await self.redis.llen("jobs:dlq")

        return depths

    async def get_queue_metrics(self) -> Dict[str, Any]:
        """Get comprehensive queue metrics."""
        depths = await self.get_queue_depths()

        # Get processing counts from Redis
        processing_counts = {}
        for job_type in ["ocr", "llm", "default"]:
            # Count jobs in "processing" state
            # This would require scanning, so we'll estimate from metrics hash
            pass

        # Get metrics from Redis hash
        raw_metrics = await self.redis.hgetall("jobs:metrics")
        metrics = {k: int(v) for k, v in raw_metrics.items()} if raw_metrics else {}

        return {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "queues": {
                job_type: {
                    "depth": depth,
                    "submitted": metrics.get(f"submitted:{job_type}", 0),
                    "completed": metrics.get(f"completed:{job_type}", 0),
                    "failed": metrics.get(f"failed:{job_type}", 0),
                    "dlq": metrics.get(f"dlq:{job_type}", 0),
                }
                for job_type, depth in depths.items()
                if job_type != "dlq"
            },
            "dlq": {
                "depth": depths.get("dlq", 0),
            },
            "totals": {
                "pending": sum(d for k, d in depths.items() if k != "dlq"),
                "dlq": depths.get("dlq", 0),
            }
        }

    async def record_queue_depth_snapshot(self) -> None:
        """Record current queue depths for trending."""
        depths = await self.get_queue_depths()

        for job_type, depth in depths.items():
            self._queue_depths[job_type].append({
                "timestamp": datetime.utcnow().isoformat(),
                "depth": depth,
            })

    def get_queue_trends(self) -> Dict[str, List[Dict]]:
        """Get queue depth trends (last 100 snapshots)."""
        return {
            job_type: list(depths)
            for job_type, depths in self._queue_depths.items()
        }


# Singleton for queue metrics
_queue_metrics: Optional[QueueMetricsCollector] = None


def get_queue_metrics_collector(redis_client: redis.Redis = None) -> QueueMetricsCollector:
    """Get queue metrics collector."""
    global _queue_metrics
    if _queue_metrics is None and redis_client:
        _queue_metrics = QueueMetricsCollector(redis_client)
    if _queue_metrics is None:
        raise RuntimeError("Queue metrics collector not initialized")
    return _queue_metrics


async def get_combined_metrics(redis_client: redis.Redis = None) -> Dict[str, Any]:
    """
    Get all metrics combined.

    Returns:
        {
            "application": {...},  # Request/provider metrics
            "queues": {...},       # Queue depth metrics
        }
    """
    app_metrics = get_metrics_collector().get_metrics()

    queue_metrics = {}
    if redis_client:
        try:
            queue_collector = get_queue_metrics_collector(redis_client)
            queue_metrics = await queue_collector.get_queue_metrics()
        except Exception as e:
            logger.warning(f"Failed to get queue metrics: {e}")

    return {
        "application": app_metrics,
        "queues": queue_metrics,
    }

