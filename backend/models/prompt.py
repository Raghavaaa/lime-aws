"""
Prompt Template Model for Admin CRM
Stores reusable prompt templates with tone, length, and content metadata
"""
from datetime import datetime
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field


class PromptTemplate(BaseModel):
    """Prompt template for AI responses"""
    name: str = Field(..., description="Unique prompt name (e.g., 'Aggressive', 'Professional')")
    tone: str = Field(..., description="Response tone (aggressive, professional, brief, detailed)")
    target_length_min: int = Field(200, description="Minimum character count")
    target_length_max: int = Field(800, description="Maximum character count")
    content: str = Field(..., description="Full prompt instruction text")
    
    # Metadata
    model_preference: Optional[str] = Field(None, description="Preferred LLM (deepseek, legalbert, auto)")
    include_cases: bool = Field(True, description="Include case citations")
    include_sections: bool = Field(True, description="Include legal sections")
    
    # Admin fields
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    created_by: Optional[str] = Field(None, description="Admin username")
    active: bool = Field(True, description="Is this prompt active")
    usage_count: int = Field(0, description="How many times used")
    
    class Config:
        schema_extra = {
            "example": {
                "name": "Aggressive",
                "tone": "aggressive",
                "target_length_min": 700,
                "target_length_max": 800,
                "content": "aggressive in 700 to 800 charectors",
                "model_preference": "deepseek",
                "include_cases": True,
                "include_sections": True,
                "active": True
            }
        }


class PromptResponse(BaseModel):
    """Response model for prompt operations"""
    id: str
    name: str
    tone: str
    target_length_min: int
    target_length_max: int
    content: str
    model_preference: Optional[str]
    active: bool
    usage_count: int
    created_at: datetime
    updated_at: datetime


class PromptCreate(BaseModel):
    """Create new prompt template"""
    name: str
    tone: str
    target_length_min: int = 200
    target_length_max: int = 800
    content: str
    model_preference: Optional[str] = "auto"
    include_cases: bool = True
    include_sections: bool = True


class PromptUpdate(BaseModel):
    """Update existing prompt template"""
    name: Optional[str] = None
    tone: Optional[str] = None
    target_length_min: Optional[int] = None
    target_length_max: Optional[int] = None
    content: Optional[str] = None
    model_preference: Optional[str] = None
    include_cases: Optional[bool] = None
    include_sections: Optional[bool] = None
    active: Optional[bool] = None


class LLMRequest(BaseModel):
    """Unified LLM processing request"""
    model_id: str = Field(..., description="LLM to use (deepseek, legalbert, auto)")
    prompt_id: Optional[str] = Field(None, description="Prompt template ID (optional)")
    query: str = Field(..., description="User's legal query")
    max_tokens: Optional[int] = Field(None, description="Override max tokens")
    temperature: Optional[float] = Field(0.3, description="LLM temperature")
    
    class Config:
        schema_extra = {
            "example": {
                "model_id": "auto",
                "prompt_id": "aggressive_prompt_123",
                "query": "need bail for theft case"
            }
        }


class LLMResponse(BaseModel):
    """Unified LLM processing response"""
    answer: str
    model_used: str
    prompt_used: Optional[str]
    character_count: int
    tokens_used: int
    latency_ms: int
    cost_estimate: float
    timestamp: datetime = Field(default_factory=datetime.utcnow)

