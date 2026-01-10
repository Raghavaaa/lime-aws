"""
Admin Prompt Control API
Manage system prompts dynamically - Admin/Control only, hidden from lawyers
"""
import logging
from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from services.secret_prompts import secret_prompts, SystemPrompt, PromptModule

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/control/prompts", tags=["Control - Prompts"])


class PromptUpdateRequest(BaseModel):
    module: str
    prompt: str
    

class PromptResponse(BaseModel):
    module: str
    prompt: str
    version: int
    enabled: bool


@router.get("/")
async def list_prompts():
    """List all system prompts (admin only)"""
    prompts = secret_prompts.list_prompts(include_disabled=True)
    
    return {
        "prompts": [
            {
                "module": prompt.module.value,
                "prompt": prompt.prompt,
                "version": prompt.version,
                "enabled": prompt.enabled,
                "created_by": prompt.created_by
            }
            for prompt in prompts.values()
        ]
    }


@router.get("/{module}")
async def get_prompt(module: str):
    """Get specific module prompt"""
    try:
        prompt_module = PromptModule(module)
        prompt = secret_prompts.get_prompt(prompt_module)
        
        if not prompt:
            raise HTTPException(status_code=404, detail=f"Prompt not found for module: {module}")
        
        prompt_entry = secret_prompts.prompts.get(module)
        
        return {
            "module": module,
            "prompt": prompt,
            "version": prompt_entry.version if prompt_entry else 1,
            "enabled": prompt_entry.enabled if prompt_entry else True
        }
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid module: {module}")


@router.put("/{module}")
async def update_prompt(module: str, request: PromptUpdateRequest):
    """Update system prompt (admin only)"""
    try:
        prompt_module = PromptModule(module)
        
        # Get existing prompt to increment version
        existing = secret_prompts.prompts.get(module)
        version = (existing.version + 1) if existing else 1
        
        # Create new prompt
        new_prompt = SystemPrompt(
            module=prompt_module,
            prompt=request.prompt,
            version=version,
            created_by="admin",
            enabled=True
        )
        
        # Update in memory
        secret_prompts.set_prompt(new_prompt, admin_user_id="admin")
        
        logger.info(f"Prompt updated: {module} (v{version})")
        
        return {
            "success": True,
            "module": module,
            "version": version,
            "message": "Prompt updated successfully. Changes active immediately."
        }
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid module: {module}")


@router.post("/reset/{module}")
async def reset_prompt(module: str):
    """Reset prompt to default (admin only)"""
    try:
        prompt_module = PromptModule(module)
        
        # Reinitialize defaults
        secret_prompts._initialize_defaults()
        
        logger.info(f"Prompt reset to default: {module}")
        
        return {
            "success": True,
            "module": module,
            "message": "Prompt reset to default"
        }
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid module: {module}")


@router.get("/modules/list")
async def list_modules():
    """List available prompt modules"""
    return {
        "modules": [
            {
                "id": "property_opinion",
                "name": "Property Opinion",
                "description": "Property document analysis and legal opinions"
            },
            {
                "id": "research",
                "name": "Legal Research",
                "description": "Case law research and statute references"
            },
            {
                "id": "junior",
                "name": "Junior Assistant",
                "description": "General legal guidance and document drafting"
            }
        ]
    }


