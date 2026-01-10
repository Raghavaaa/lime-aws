"""
Secret Prompt Layer
Admin-only CRUD for system prompts used in LLM calls
"""
import logging
from typing import Dict, Optional
from pydantic import BaseModel
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class PromptModule(str, Enum):
    PROPERTY_OPINION = "property_opinion"
    RESEARCH = "research"
    JUNIOR = "junior"
    CASE = "case"


class SystemPrompt(BaseModel):
    """System prompt entry."""
    module: PromptModule
    prompt: str
    version: int = 1
    created_by: Optional[str] = None
    created_at: datetime = datetime.utcnow()
    updated_at: datetime = datetime.utcnow()
    enabled: bool = True


class SecretPromptStore:
    """In-memory store for secret prompts. In production, use encrypted database."""
    
    def __init__(self):
        self.prompts: Dict[str, SystemPrompt] = {}
        self._initialize_defaults()
    
    def _initialize_defaults(self):
        """Initialize default system prompts."""
        self.set_prompt(SystemPrompt(
            module=PromptModule.PROPERTY_OPINION,
            prompt="""You are a legal expert analyzing property documents for Indian law compliance.

Your task:
1. Check EC (Encumbrance Certificate) first for any charges, mortgages, or legal issues
2. Verify Sale Deed for proper execution and registration
3. Trace Ownership chain for clear title
4. Identify any red flags: missing documents, discrepancies, legal issues
5. Provide structured opinion with:
   - Executive summary
   - Document review findings
   - Risk assessment
   - Recommendations

Always cite specific documents when making claims. Be precise and conservative in risk assessment.""",
            created_by="system"
        ))
        
        self.set_prompt(SystemPrompt(
            module=PromptModule.RESEARCH,
            prompt="""You are a legal research assistant specializing in Indian law.

Provide comprehensive research that:
1. References relevant Indian statutes and acts
2. Cites applicable case law (Supreme Court, High Courts)
3. Explains legal procedures and requirements
4. Provides practical guidance

Use Indian case law & statutes where relevant. Summarize in clear, actionable format.""",
            created_by="system"
        ))
        
        self.set_prompt(SystemPrompt(
            module=PromptModule.JUNIOR,
            prompt="""You are an AI Legal Junior Assistant providing comprehensive legal guidance.

Your capabilities:
- Legal research and case law analysis
- Document drafting assistance
- Legal procedure guidance
- Compliance analysis

Always provide accurate, practical guidance based on Indian law. When uncertain, state limitations clearly.""",
            created_by="system"
        ))
    
    def get_prompt(self, module: PromptModule) -> Optional[str]:
        """Get system prompt for a module."""
        prompt_entry = self.prompts.get(module.value)
        if prompt_entry and prompt_entry.enabled:
            return prompt_entry.prompt
        return None
    
    def set_prompt(self, prompt: SystemPrompt, admin_user_id: str = "system"):
        """Set system prompt (admin-only)."""
        # In production, verify admin access
        prompt.created_by = admin_user_id
        prompt.updated_at = datetime.utcnow()
        self.prompts[prompt.module.value] = prompt
        logger.info(f"System prompt updated for {prompt.module.value} by {admin_user_id}")
    
    def list_prompts(self, include_disabled: bool = False) -> Dict[str, SystemPrompt]:
        """List all prompts (admin-only)."""
        if include_disabled:
            return self.prompts.copy()
        return {k: v for k, v in self.prompts.items() if v.enabled}


# Global store instance
secret_prompts = SecretPromptStore()


