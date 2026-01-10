"""
LLM Health Check System
Automated health monitoring for all configured LLMs
"""
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, List
import time

from admin.models import LLMProvider, LLMHealthStatus
from admin.database import list_llm_configs, update_llm_stats

logger = logging.getLogger(__name__)


class HealthCheckService:
    """Service for checking LLM health"""
    
    def __init__(self):
        self.check_interval_minutes = 30  # Check every 30 minutes
        self.running = False
    
    async def check_single_llm(self, llm_provider: LLMProvider, config: Any) -> LLMHealthStatus:
        """Check health of a single LLM"""
        start_time = time.time()
        
        try:
            # Simple health check - test with minimal request
            test_prompt = "Hello, respond with 'OK' only."
            
            # Try to call the LLM API
            from admin.pipeline_handler import pipeline_handler
            
            result = await asyncio.wait_for(
                pipeline_handler._call_llm_api(
                    llm_provider=llm_provider,
                    config=config,
                    prompt_instruction="",
                    query=test_prompt
                ),
                timeout=10  # 10 second timeout for health check
            )
            
            response_time_ms = (time.time() - start_time) * 1000
            
            return LLMHealthStatus(
                name=llm_provider,
                is_healthy=True,
                response_time_ms=response_time_ms
            )
            
        except asyncio.TimeoutError:
            return LLMHealthStatus(
                name=llm_provider,
                is_healthy=False,
                error="Health check timeout (10s)"
            )
        except Exception as e:
            return LLMHealthStatus(
                name=llm_provider,
                is_healthy=False,
                error=str(e)
            )
    
    async def check_all_llms(self) -> List[LLMHealthStatus]:
        """Check health of all active LLMs"""
        configs = await list_llm_configs(is_active=True)
        
        health_checks = []
        
        for config in configs:
            health = await self.check_single_llm(config.name, config)
            health_checks.append(health)
            
            # Update stats based on health check
            if not health.is_healthy:
                await update_llm_stats(
                    llm_name=config.name,
                    success=False,
                    response_time_ms=health.response_time_ms or 0,
                    error=health.error
                )
            
            logger.info(
                f"Health check - {config.name.value}: "
                f"{'✓ Healthy' if health.is_healthy else '✗ Unhealthy'} "
                f"({health.response_time_ms:.0f}ms)"
            )
        
        return health_checks
    
    async def run_periodic_checks(self):
        """Run periodic health checks"""
        self.running = True
        logger.info(f"Starting periodic health checks (every {self.check_interval_minutes} minutes)")
        
        while self.running:
            try:
                await self.check_all_llms()
                await asyncio.sleep(self.check_interval_minutes * 60)
            except Exception as e:
                logger.error(f"Error in periodic health check: {e}")
                await asyncio.sleep(60)  # Wait 1 minute on error
    
    def stop(self):
        """Stop periodic health checks"""
        self.running = False
        logger.info("Stopping periodic health checks")


# Global instance
health_check_service = HealthCheckService()


async def start_health_monitoring():
    """Start health monitoring service"""
    asyncio.create_task(health_check_service.run_periodic_checks())


async def stop_health_monitoring():
    """Stop health monitoring service"""
    health_check_service.stop()





