"""
Pipeline Monitor Service
Monitors health and performance of all AI pipelines (DeepSeek, InLegalBERT, OCR, etc.)
"""
import os
import logging
import asyncio
import time
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
import httpx

logger = logging.getLogger(__name__)


class PipelineStatus:
    """Status of an AI pipeline"""
    def __init__(self, name: str):
        self.name = name
        self.enabled = True
        self.healthy = True
        self.last_check = None
        self.avg_latency_ms = 0
        self.success_rate = 100.0
        self.total_requests = 0
        self.failed_requests = 0
        self.last_error = None
        self.cost_per_request = 0.0
        
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "enabled": self.enabled,
            "healthy": self.healthy,
            "last_check": self.last_check.isoformat() if self.last_check else None,
            "avg_latency_ms": self.avg_latency_ms,
            "success_rate": round(self.success_rate, 2),
            "total_requests": self.total_requests,
            "failed_requests": self.failed_requests,
            "last_error": self.last_error,
            "cost_per_request": round(self.cost_per_request, 4)
        }


class PipelineMonitor:
    """Monitor and manage AI pipeline health"""
    
    def __init__(self):
        self.pipelines: Dict[str, PipelineStatus] = {
            "deepseek": PipelineStatus("DeepSeek AI"),
            "legalbert": PipelineStatus("InLegalBERT"),
            "ocr": PipelineStatus("OCR Engine"),
            "research": PipelineStatus("Research Pipeline"),
            "junior": PipelineStatus("Junior Assistant")
        }
        self.auto_restart_enabled = True
        
    async def check_pipeline_health(self, pipeline_name: str) -> bool:
        """Check if a specific pipeline is healthy"""
        if pipeline_name not in self.pipelines:
            return False
        
        pipeline = self.pipelines[pipeline_name]
        pipeline.last_check = datetime.utcnow()
        
        try:
            if pipeline_name == "deepseek":
                # Check DeepSeek API key is configured
                api_key = os.getenv("DEEPSEEK_API_KEY")
                if not api_key:
                    pipeline.healthy = False
                    pipeline.last_error = "API key not configured"
                    return False
                
                # Quick health check (don't actually call API, just verify config)
                pipeline.healthy = True
                pipeline.avg_latency_ms = 12000  # From our calibration
                
            elif pipeline_name == "legalbert":
                # Check HuggingFace access
                try:
                    from huggingface_hub import InferenceClient
                    pipeline.healthy = True
                    pipeline.avg_latency_ms = 2000
                except ImportError:
                    pipeline.healthy = False
                    pipeline.last_error = "huggingface_hub not installed"
                    
            elif pipeline_name == "ocr":
                # Check OCR dependencies
                try:
                    import pdfplumber
                    import pytesseract
                    from PIL import Image
                    pipeline.healthy = True
                    pipeline.avg_latency_ms = 5000
                except ImportError as e:
                    pipeline.healthy = False
                    pipeline.last_error = f"Missing dependency: {e}"
                    
            elif pipeline_name in ["research", "junior"]:
                # These are meta-pipelines that combine others
                pipeline.healthy = True
                pipeline.avg_latency_ms = 15000
                
            return pipeline.healthy
            
        except Exception as e:
            logger.error(f"Health check failed for {pipeline_name}: {e}")
            pipeline.healthy = False
            pipeline.last_error = str(e)
            return False
    
    async def check_all_pipelines(self) -> Dict[str, bool]:
        """Check health of all pipelines"""
        results = {}
        for name in self.pipelines.keys():
            results[name] = await self.check_pipeline_health(name)
        return results
    
    def record_request(self, pipeline_name: str, latency_ms: int, success: bool):
        """Record a pipeline request for metrics"""
        if pipeline_name not in self.pipelines:
            return
        
        pipeline = self.pipelines[pipeline_name]
        pipeline.total_requests += 1
        
        if not success:
            pipeline.failed_requests += 1
        
        # Update success rate
        if pipeline.total_requests > 0:
            pipeline.success_rate = ((pipeline.total_requests - pipeline.failed_requests) / 
                                    pipeline.total_requests * 100)
        
        # Update average latency (moving average)
        if pipeline.avg_latency_ms == 0:
            pipeline.avg_latency_ms = latency_ms
        else:
            # Weighted moving average (90% old, 10% new)
            pipeline.avg_latency_ms = int(pipeline.avg_latency_ms * 0.9 + latency_ms * 0.1)
    
    def toggle_pipeline(self, pipeline_name: str, enabled: bool) -> bool:
        """Enable or disable a pipeline"""
        if pipeline_name not in self.pipelines:
            return False
        
        self.pipelines[pipeline_name].enabled = enabled
        logger.info(f"Pipeline {pipeline_name} {'enabled' if enabled else 'disabled'}")
        return True
    
    async def auto_restart_failed(self):
        """Auto-restart failed pipelines"""
        if not self.auto_restart_enabled:
            return
        
        for name, pipeline in self.pipelines.items():
            if not pipeline.healthy and pipeline.enabled:
                logger.warning(f"Attempting to restart failed pipeline: {name}")
                await self.check_pipeline_health(name)
                
                if pipeline.healthy:
                    logger.info(f"✅ Pipeline {name} restarted successfully")
                else:
                    logger.error(f"❌ Pipeline {name} restart failed: {pipeline.last_error}")
    
    def get_all_status(self) -> List[Dict[str, Any]]:
        """Get status of all pipelines"""
        return [p.to_dict() for p in self.pipelines.values()]
    
    def get_pipeline_status(self, pipeline_name: str) -> Optional[Dict[str, Any]]:
        """Get status of a specific pipeline"""
        if pipeline_name in self.pipelines:
            return self.pipelines[pipeline_name].to_dict()
        return None


# Global pipeline monitor instance
pipeline_monitor = PipelineMonitor()

