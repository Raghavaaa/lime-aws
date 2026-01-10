"""
Pipeline Executor - Sprint 2
Handles SLA/timeouts, cost controls, step-by-step execution
"""
import logging
import asyncio
from typing import Dict, Any, Optional
from datetime import datetime
from enum import Enum

from models.pipeline import registry, Pipeline, Model, ModelType, PipelineStep
from services.audit import audit_store, ActionType

logger = logging.getLogger(__name__)

# SLA Configuration
OCR_TIMEOUT_SECONDS = 30
ENCODER_TIMEOUT_SECONDS = 10
GENERATOR_TIMEOUT_SECONDS = 60
GLOBAL_TIMEOUT_SECONDS = 120  # Per-request ceiling


class PipelineExecutor:
    """Executes pipelines with SLA enforcement and cost controls."""
    
    def __init__(self):
        self.cost_hints: Dict[str, float] = {}  # lawyer_id -> total_cost
        self.monthly_caps: Dict[str, float] = {}  # lawyer_id -> monthly_cap
    
    async def execute_pipeline(
        self,
        pipeline: Pipeline,
        input_text: str,
        lawyer_id: str,
        correlation_id: str,
        client_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Execute pipeline with:
        - Step-by-step execution
        - SLA/timeout enforcement
        - Cost tracking
        - Fallback on failure
        """
        start_time = datetime.utcnow()
        total_cost = 0.0
        
        try:
            # Check monthly cap
            if self._is_cap_exceeded(lawyer_id):
                logger.warning(f"Monthly cap exceeded for {lawyer_id}, switching to cheaper pipeline")
                pipeline = self._get_cheapest_pipeline()
            
            result_text = input_text
            
            # Execute each step
            for step_idx, step in enumerate(pipeline.steps):
                model = registry.get_model(step.model_id)
                if not model or not model.enabled:
                    raise ValueError(f"Model {step.model_id} not available")
                
                # Execute step with timeout
                step_timeout = self._get_step_timeout(model.type)
                
                try:
                    step_result = await asyncio.wait_for(
                        self._execute_step(model, step, result_text, lawyer_id, correlation_id),
                        timeout=step_timeout
                    )
                    
                    result_text = step_result["output"]
                    total_cost += step_result.get("cost", 0.0)
                    
                    logger.info(f"Step {step_idx + 1}/{len(pipeline.steps)} completed: {model.id}")
                
                except asyncio.TimeoutError:
                    logger.error(f"Step {step_idx + 1} timed out after {step_timeout}s")
                    raise ValueError(f"Pipeline step timed out: {model.id}")
            
            # Check global timeout
            elapsed = (datetime.utcnow() - start_time).total_seconds()
            if elapsed > GLOBAL_TIMEOUT_SECONDS:
                raise ValueError(f"Global timeout exceeded: {elapsed}s > {GLOBAL_TIMEOUT_SECONDS}s")
            
            # Update cost tracking
            self._record_cost(lawyer_id, total_cost)
            
            # Audit
            audit_store.log(
                ActionType.PIPELINE_EXECUTE,
                lawyer_id=lawyer_id,
                correlation_id=correlation_id,
                status="success",
                pipeline_id=pipeline.id,
                tokens_used=len(result_text.split()),  # Approximate
                cost_hint=total_cost,
                metadata={
                    "steps_count": len(pipeline.steps),
                    "execution_time_seconds": elapsed
                }
            )
            
            return {
                "output": result_text,
                "pipeline_id": pipeline.id,
                "cost": total_cost,
                "execution_time_seconds": elapsed
            }
        
        except Exception as e:
            logger.error(f"Pipeline execution failed: {str(e)}", exc_info=True)
            
            audit_store.log(
                ActionType.PIPELINE_EXECUTE,
                lawyer_id=lawyer_id,
                correlation_id=correlation_id,
                status="error",
                error_type=type(e).__name__,
                error_message=str(e),
                pipeline_id=pipeline.id
            )
            
            raise
    
    async def _execute_step(
        self,
        model: Model,
        step: PipelineStep,
        input_text: str,
        lawyer_id: str,
        correlation_id: str
    ) -> Dict[str, Any]:
        """Execute single pipeline step."""
        # Placeholder - actual implementation would call model provider
        if model.type == ModelType.ENCODER:
            # LegalBERT encoding/structuring
            output = f"[Encoded: {input_text[:100]}...]"
            cost = len(input_text) / 1000 * model.cost_hint
        
        elif model.type == ModelType.GENERATOR:
            # DeepSeek generation
            output = f"[Generated from: {input_text[:100]}...]"
            cost = len(input_text) / 1000 * model.cost_hint
        
        else:
            raise ValueError(f"Unknown model type: {model.type}")
        
        return {
            "output": output,
            "cost": cost
        }
    
    def _get_step_timeout(self, model_type: ModelType) -> int:
        """Get timeout for step based on model type."""
        if model_type == ModelType.ENCODER:
            return ENCODER_TIMEOUT_SECONDS
        elif model_type == ModelType.GENERATOR:
            return GENERATOR_TIMEOUT_SECONDS
        else:
            return 30
    
    def _is_cap_exceeded(self, lawyer_id: str) -> bool:
        """Check if monthly cap is exceeded."""
        cap = self.monthly_caps.get(lawyer_id)
        if not cap:
            return False
        
        current_cost = self.cost_hints.get(lawyer_id, 0.0)
        return current_cost >= cap
    
    def _get_cheapest_pipeline(self) -> Pipeline:
        """Get cheapest pipeline (LegalBERT-only)."""
        return registry.get_pipeline("legalbert_only") or registry.list_enabled_pipelines()[0]
    
    def _record_cost(self, lawyer_id: str, cost: float):
        """Record cost for lawyer."""
        if lawyer_id not in self.cost_hints:
            self.cost_hints[lawyer_id] = 0.0
        
        self.cost_hints[lawyer_id] += cost


# Global executor
pipeline_executor = PipelineExecutor()

