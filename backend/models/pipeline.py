"""
Model and Pipeline Registry
Manages available models and pipelines for LLM orchestration
"""
from typing import List, Dict, Any, Optional, Literal
from pydantic import BaseModel
from datetime import datetime
from enum import Enum


class ModelType(str, Enum):
    ENCODER = "encoder"  # For structuring/retrieval (e.g., LegalBERT)
    GENERATOR = "generator"  # For text generation (e.g., DeepSeek, GPT)


class Model(BaseModel):
    """Model registry entry."""
    id: str
    display_name: str
    type: ModelType
    provider: str  # e.g., "huggingface", "deepseek", "openai"
    cost_hint: float  # Cost per 1K tokens (approximate)
    max_tokens: int  # Maximum tokens this model can handle
    enabled: bool = True
    priority: int = 0  # Lower = higher priority for fallback
    created_at: datetime = datetime.utcnow()
    updated_at: datetime = datetime.utcnow()
    
    class Config:
        use_enum_values = True


class PipelineStep(BaseModel):
    """Single step in a pipeline."""
    model_id: str
    transform: Optional[str] = None  # Optional transform function name
    config: Dict[str, Any] = {}  # Model-specific config


class Pipeline(BaseModel):
    """Pipeline registry entry."""
    id: str
    name: str
    steps: List[PipelineStep]
    enabled: bool = True
    created_at: datetime = datetime.utcnow()
    updated_at: datetime = datetime.utcnow()


class PipelineRegistry:
    """In-memory registry for models and pipelines. In production, use database."""
    
    def __init__(self):
        self.models: Dict[str, Model] = {}
        self.pipelines: Dict[str, Pipeline] = {}
        self._initialize_defaults()
    
    def _initialize_defaults(self):
        """Initialize default models and pipelines."""
        # Default models
        self.register_model(Model(
            id="legalbert",
            display_name="LegalBERT (InLegalBERT)",
            type=ModelType.ENCODER,
            provider="huggingface",
            cost_hint=0.001,
            max_tokens=512,
            priority=0
        ))
        
        self.register_model(Model(
            id="deepseek",
            display_name="DeepSeek Chat",
            type=ModelType.GENERATOR,
            provider="deepseek",
            cost_hint=0.01,
            max_tokens=4096,
            priority=0
        ))
        
        # Default pipelines
        self.register_pipeline(Pipeline(
            id="legalbert_deepseek",
            name="LegalBERT → DeepSeek",
            steps=[
                PipelineStep(model_id="legalbert", transform="enhance_query"),
                PipelineStep(model_id="deepseek", transform="generate_response")
            ]
        ))
        
        self.register_pipeline(Pipeline(
            id="deepseek_only",
            name="DeepSeek Only",
            steps=[
                PipelineStep(model_id="deepseek", transform="generate_response")
            ]
        ))
        
        self.register_pipeline(Pipeline(
            id="legalbert_only",
            name="LegalBERT Only",
            steps=[
                PipelineStep(model_id="legalbert", transform="enhance_query")
            ]
        ))
    
    def register_model(self, model: Model):
        """Register a new model."""
        self.models[model.id] = model
    
    def register_pipeline(self, pipeline: Pipeline):
        """Register a new pipeline."""
        self.pipelines[pipeline.id] = pipeline
    
    def get_model(self, model_id: str) -> Optional[Model]:
        """Get model by ID."""
        return self.models.get(model_id)
    
    def get_pipeline(self, pipeline_id: str) -> Optional[Pipeline]:
        """Get pipeline by ID."""
        return self.pipelines.get(pipeline_id)
    
    def list_enabled_models(self, model_type: Optional[ModelType] = None) -> List[Model]:
        """List enabled models, optionally filtered by type."""
        models = [m for m in self.models.values() if m.enabled]
        if model_type:
            models = [m for m in models if m.type == model_type]
        return sorted(models, key=lambda m: m.priority)
    
    def list_enabled_pipelines(self) -> List[Pipeline]:
        """List enabled pipelines."""
        return [p for p in self.pipelines.values() if p.enabled]
    
    def select_pipeline(
        self,
        pipeline_id: Optional[str] = None,
        lawyer_id: Optional[str] = None,
        client_id: Optional[str] = None,
        default_pipeline_id: str = "legalbert_deepseek"
    ) -> Pipeline:
        """
        Select pipeline based on priority:
        1. Request-level override (pipeline_id)
        2. Per-lawyer default (from user_settings)
        3. Per-client override (from client_settings)
        4. System default (default_pipeline_id)
        
        Returns:
            Selected pipeline
        """
        # Priority 1: Request-level override
        if pipeline_id:
            pipeline = self.get_pipeline(pipeline_id)
            if pipeline and pipeline.enabled:
                return pipeline
        
        # Priority 2: Per-lawyer default (TODO: fetch from database)
        # lawyer_default = get_lawyer_default_pipeline(lawyer_id)
        # if lawyer_default:
        #     pipeline = self.get_pipeline(lawyer_default)
        #     if pipeline and pipeline.enabled:
        #         return pipeline
        
        # Priority 3: Per-client override (TODO: fetch from database)
        # if client_id:
        #     client_default = get_client_default_pipeline(client_id)
        #     if client_default:
        #         pipeline = self.get_pipeline(client_default)
        #         if pipeline and pipeline.enabled:
        #             return pipeline
        
        # Priority 4: System default
        pipeline = self.get_pipeline(default_pipeline_id)
        if pipeline and pipeline.enabled:
            return pipeline
        
        # Fallback: Use first enabled pipeline
        enabled = self.list_enabled_pipelines()
        if enabled:
            return enabled[0]
        
        raise ValueError("No enabled pipeline available")


# Global registry instance
registry = PipelineRegistry()



