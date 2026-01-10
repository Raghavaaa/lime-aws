"""
Admin System - MongoDB Models
Pydantic models for admin users, prompts, LLM config, and logs
"""
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field, EmailStr
from enum import Enum


class LLMProvider(str, Enum):
    """Available LLM providers"""
    DEEPSEEK = "DeepSeek"
    GPT4O = "GPT-4o"
    LEGALBERT = "LegalBERT"
    GROQ = "Groq"
    OPENAI = "OpenAI"
    CLAUDE_SONNET = "Claude-Sonnet-4.5"
    GEMINI = "Gemini"


class ModuleType(str, Enum):
    """Application modules"""
    PROPERTY_OPINION = "Property Opinion"
    LEGAL_RESEARCH = "Legal Research"
    CONTRACT_REVIEW = "Contract Review"
    BAIL_APPLICATION = "Bail Application"
    FAMILY_LAW = "Family Law"
    GENERAL = "General"


# ============= Admin User Models =============

class AdminUser(BaseModel):
    """Admin user stored in admin_users collection"""
    id: Optional[str] = Field(None, alias="_id")
    email: EmailStr
    password_hash: str
    full_name: str
    is_super_admin: bool = True
    is_active: bool = True
    last_login: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    allowed_ips: List[str] = Field(default_factory=list)
    
    class Config:
        populate_by_name = True
        json_encoders = {datetime: lambda v: v.isoformat()}


class AdminLoginRequest(BaseModel):
    """Admin login request"""
    email: EmailStr
    password: str


class AdminLoginResponse(BaseModel):
    """Admin login response with JWT token"""
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 3600
    admin_name: str
    email: str


class AdminTokenData(BaseModel):
    """Data stored in JWT token"""
    admin_id: str
    email: str
    is_super_admin: bool
    exp: datetime


# ============= Prompt Management Models =============

class PromptVersion(BaseModel):
    """Version history for a prompt"""
    version: int
    instruction: str
    modified_by: str
    modified_at: datetime = Field(default_factory=datetime.utcnow)
    reason: Optional[str] = None


class PromptModel(BaseModel):
    """Prompt stored in prompts collection"""
    id: Optional[str] = Field(None, alias="_id")
    name: str
    description: str
    instruction: str
    module: ModuleType
    pipeline_order: List[LLMProvider]
    is_active: bool = True
    version: int = 1
    version_history: List[PromptVersion] = Field(default_factory=list)
    created_by: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    last_tested_at: Optional[datetime] = None
    test_results: Optional[Dict[str, Any]] = None
    
    class Config:
        populate_by_name = True
        json_encoders = {datetime: lambda v: v.isoformat()}


class PromptCreateRequest(BaseModel):
    """Request to create a new prompt"""
    name: str
    description: str
    instruction: str
    module: ModuleType
    pipeline_order: List[LLMProvider]


class PromptUpdateRequest(BaseModel):
    """Request to update a prompt"""
    name: Optional[str] = None
    description: Optional[str] = None
    instruction: Optional[str] = None
    module: Optional[ModuleType] = None
    pipeline_order: Optional[List[LLMProvider]] = None
    is_active: Optional[bool] = None
    reason: Optional[str] = None


class PromptTestRequest(BaseModel):
    """Request to test a prompt with sample query"""
    prompt_id: str
    sample_query: str
    use_full_pipeline: bool = True


class PromptTestResponse(BaseModel):
    """Response from prompt test"""
    success: bool
    results: List[Dict[str, Any]]
    total_time_seconds: float
    total_tokens_used: int
    errors: List[str] = Field(default_factory=list)


# ============= LLM Configuration Models =============

class LLMConfig(BaseModel):
    """LLM configuration stored in llm_config collection"""
    id: Optional[str] = Field(None, alias="_id")
    name: LLMProvider
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    is_active: bool = True
    order: int
    temperature: float = 0.3
    max_tokens: int = 4000
    timeout_seconds: int = 120
    max_retries: int = 2
    extra_params: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    total_requests: int = 0
    total_failures: int = 0
    total_tokens_used: int = 0
    avg_response_time_ms: float = 0
    last_used_at: Optional[datetime] = None
    last_error: Optional[str] = None
    last_error_at: Optional[datetime] = None
    circuit_breaker_state: str = "CLOSED"
    circuit_breaker_failures: int = 0
    circuit_breaker_last_failure: Optional[datetime] = None
    response_quality_weight: float = 1.0
    
    class Config:
        populate_by_name = True
        json_encoders = {datetime: lambda v: v.isoformat()}


class LLMConfigCreateRequest(BaseModel):
    """Request to create LLM config"""
    name: LLMProvider
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    is_active: bool = True
    order: int
    temperature: float = 0.3
    max_tokens: int = 4000
    timeout_seconds: int = 120
    max_retries: int = 2
    extra_params: Dict[str, Any] = Field(default_factory=dict)


class LLMConfigUpdateRequest(BaseModel):
    """Request to update LLM config"""
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    is_active: Optional[bool] = None
    order: Optional[int] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    timeout_seconds: Optional[int] = None
    max_retries: Optional[int] = None
    extra_params: Optional[Dict[str, Any]] = None
    response_quality_weight: Optional[float] = None


class LLMHealthStatus(BaseModel):
    """LLM health check status"""
    name: LLMProvider
    is_healthy: bool
    response_time_ms: Optional[float] = None
    error: Optional[str] = None
    last_checked_at: datetime = Field(default_factory=datetime.utcnow)


# ============= Logging Models =============

class AdminLog(BaseModel):
    """Admin action log stored in admin_logs collection"""
    id: Optional[str] = Field(None, alias="_id")
    admin_id: str
    admin_email: str
    action: str
    resource_type: str
    resource_id: Optional[str] = None
    details: Dict[str, Any] = Field(default_factory=dict)
    ip_address: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    
    class Config:
        populate_by_name = True
        json_encoders = {datetime: lambda v: v.isoformat()}


class LLMRequestLog(BaseModel):
    """LLM request log stored in llm_request_logs collection"""
    id: Optional[str] = Field(None, alias="_id")
    prompt_id: Optional[str] = None
    llm_provider: LLMProvider
    request_data: Dict[str, Any]
    response_data: Optional[Dict[str, Any]] = None
    success: bool
    error: Optional[str] = None
    response_time_ms: float
    tokens_used: int = 0
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    
    class Config:
        populate_by_name = True
        json_encoders = {datetime: lambda v: v.isoformat()}


# ============= Pipeline Execution Models =============

class PipelineExecutionRequest(BaseModel):
    """Request to execute a pipeline"""
    module: ModuleType
    query: str
    user_id: Optional[str] = None
    context: Optional[Dict[str, Any]] = None


class PipelineExecutionResponse(BaseModel):
    """Response from pipeline execution"""
    success: bool
    final_response: Optional[str] = None
    intermediate_results: List[Dict[str, Any]]
    total_time_seconds: float
    total_tokens_used: int
    llms_used: List[LLMProvider]
    errors: List[str] = Field(default_factory=list)





