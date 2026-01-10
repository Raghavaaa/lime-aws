"""
Worker Process Entry Point
==========================

Run this to start background workers:

    python -m workers.worker_process

Or with specific worker types:

    python -m workers.worker_process --ocr
    python -m workers.worker_process --llm
    python -m workers.worker_process --all

Environment variables:
    REDIS_URL: Redis connection URL (default: redis://localhost:6379)
    OCR_CONCURRENCY: OCR worker concurrency (default: 2)
    LLM_CONCURRENCY: LLM worker concurrency (default: 5)
"""

import os
import sys
import signal
import asyncio
import logging
import argparse
from typing import List

import redis.asyncio as redis

from .job_queue import JobQueue, get_job_queue
from .ocr_worker import OCRWorker, OCRConfig
from .llm_worker import LLMWorker, LLMConfig

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
    ]
)
logger = logging.getLogger(__name__)


class WorkerManager:
    """
    Manages multiple workers with graceful shutdown.
    """

    def __init__(self, redis_url: str):
        self.redis_url = redis_url
        self.redis_client: redis.Redis = None
        self.job_queue: JobQueue = None
        self.workers: List = []
        self._shutdown_event = asyncio.Event()

    async def initialize(self) -> None:
        """Initialize Redis connection and job queue."""
        self.redis_client = redis.from_url(
            self.redis_url,
            encoding="utf-8",
            decode_responses=True,
        )

        # Test connection
        await self.redis_client.ping()
        logger.info(f"Connected to Redis: {self.redis_url}")

        # Initialize job queue
        self.job_queue = get_job_queue(self.redis_client)

    async def start_ocr_worker(self, concurrency: int = 2) -> None:
        """Start OCR worker."""
        config = OCRConfig(max_concurrent_per_worker=concurrency)
        worker = OCRWorker(self.job_queue, config)
        self.workers.append(worker)
        await worker.start()

    async def start_llm_worker(self, concurrency: int = 5) -> None:
        """Start LLM worker."""
        config = LLMConfig(max_concurrent_per_worker=concurrency)
        worker = LLMWorker(self.job_queue, self.redis_client, config)
        self.workers.append(worker)
        await worker.start()

    async def run(
        self,
        enable_ocr: bool = True,
        enable_llm: bool = True,
        ocr_concurrency: int = 2,
        llm_concurrency: int = 5,
    ) -> None:
        """Run workers until shutdown signal."""
        await self.initialize()

        tasks = []

        if enable_ocr:
            tasks.append(self.start_ocr_worker(ocr_concurrency))
            logger.info(f"Starting OCR worker (concurrency={ocr_concurrency})")

        if enable_llm:
            tasks.append(self.start_llm_worker(llm_concurrency))
            logger.info(f"Starting LLM worker (concurrency={llm_concurrency})")

        if not tasks:
            logger.warning("No workers enabled!")
            return

        # Run workers
        await asyncio.gather(*tasks, return_exceptions=True)

    async def shutdown(self) -> None:
        """Gracefully shutdown all workers."""
        logger.info("Shutting down workers...")

        # Stop all workers
        for worker in self.workers:
            await worker.stop()

        # Close Redis connection
        if self.redis_client:
            await self.redis_client.close()

        logger.info("Workers shutdown complete")


def setup_signal_handlers(manager: WorkerManager, loop: asyncio.AbstractEventLoop) -> None:
    """Setup signal handlers for graceful shutdown."""

    def signal_handler(sig):
        logger.info(f"Received signal {sig}")
        loop.create_task(manager.shutdown())

    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, lambda s=sig: signal_handler(s))


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="LegalIndia Background Workers")
    parser.add_argument(
        "--ocr",
        action="store_true",
        help="Enable OCR worker only",
    )
    parser.add_argument(
        "--llm",
        action="store_true",
        help="Enable LLM worker only",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Enable all workers (default)",
    )
    parser.add_argument(
        "--redis-url",
        default=os.getenv("REDIS_URL", "redis://localhost:6379"),
        help="Redis URL",
    )
    parser.add_argument(
        "--ocr-concurrency",
        type=int,
        default=int(os.getenv("OCR_CONCURRENCY", "2")),
        help="OCR worker concurrency",
    )
    parser.add_argument(
        "--llm-concurrency",
        type=int,
        default=int(os.getenv("LLM_CONCURRENCY", "5")),
        help="LLM worker concurrency",
    )

    args = parser.parse_args()

    # Determine which workers to enable
    if args.ocr and not args.llm:
        enable_ocr, enable_llm = True, False
    elif args.llm and not args.ocr:
        enable_ocr, enable_llm = False, True
    else:
        # Default: all workers
        enable_ocr, enable_llm = True, True

    # Create manager
    manager = WorkerManager(args.redis_url)

    # Run
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    # Setup signal handlers
    setup_signal_handlers(manager, loop)

    try:
        loop.run_until_complete(
            manager.run(
                enable_ocr=enable_ocr,
                enable_llm=enable_llm,
                ocr_concurrency=args.ocr_concurrency,
                llm_concurrency=args.llm_concurrency,
            )
        )
    except KeyboardInterrupt:
        pass
    finally:
        loop.run_until_complete(manager.shutdown())
        loop.close()


if __name__ == "__main__":
    main()
