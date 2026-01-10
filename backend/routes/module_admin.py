"""
Module Admin Routes
Admin control for Research and Property Opinion modules
"""
import logging
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel

from admin.auth import verify_admin_token
from admin.module_control import (
    get_module_config, update_module_config,
    get_prompt_template, list_prompt_templates, create_prompt_template,
    execute_module_pipeline, LLMPipelineItem
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/module-control", tags=["Module Control"])


# ============================================================================
# Models
# ============================================================================

class ModuleConfigResponse(BaseModel):
    module: str
    selected_prompt_id: str
    selected_prompt_name: str
    pipeline: List[dict]


class ModuleConfigUpdateRequest(BaseModel):
    selected_prompt_id: Optional[str] = None
    pipeline: Optional[List[dict]] = None


class TestPipelineRequest(BaseModel):
    module: str
    sample_query: str


# ============================================================================
# Admin Endpoints
# ============================================================================

@router.get("/config/{module}")
async def get_config(module: str, admin = Depends(verify_admin_token)):
    """Get current configuration for Research or Property Opinion"""
    if module not in ["research", "property_opinion"]:
        raise HTTPException(status_code=400, detail="Invalid module")
    
    config = await get_module_config(module)
    
    if not config:
        raise HTTPException(status_code=404, detail=f"No config for {module}")
    
    # Get prompt name
    template = await get_prompt_template(config["selected_prompt_id"])
    prompt_name = template["name"] if template else "Unknown"
    
    return {
        "module": config["module"],
        "selected_prompt_id": config["selected_prompt_id"],
        "selected_prompt_name": prompt_name,
        "pipeline": config["pipeline"]
    }


@router.post("/config/{module}/update")
async def update_config(
    module: str,
    update: ModuleConfigUpdateRequest,
    admin = Depends(verify_admin_token)
):
    """Update configuration for Research or Property Opinion"""
    if module not in ["research", "property_opinion"]:
        raise HTTPException(status_code=400, detail="Invalid module")
    
    # Validation
    if update.selected_prompt_id:
        template = await get_prompt_template(update.selected_prompt_id)
        if not template:
            raise HTTPException(status_code=404, detail="Template not found")
    
    if update.pipeline:
        if len(update.pipeline) == 0:
            raise HTTPException(status_code=400, detail="Pipeline cannot be empty")
    
    # Update
    updated_config = await update_module_config(
        module=module,
        selected_prompt_id=update.selected_prompt_id,
        pipeline=update.pipeline
    )
    
    logger.info(f"[OK] Config updated for {module}")
    
    return {"success": True, "module": module, "config": updated_config}


@router.get("/templates")
async def get_templates(category: Optional[str] = None, admin = Depends(verify_admin_token)):
    """List all prompt templates"""
    templates = await list_prompt_templates(category)
    return {"templates": templates}


@router.post("/templates/create")
async def create_template(
    name: str,
    category: str,
    template: str,
    description: str = "",
    admin = Depends(verify_admin_token)
):
    """Create new prompt template"""
    new_template = await create_prompt_template(
        name=name,
        category=category,
        template=template,
        description=description
    )
    
    return {"success": True, "template": new_template}


@router.post("/test-pipeline")
async def test_module_pipeline(
    test_request: TestPipelineRequest,
    admin = Depends(verify_admin_token)
):
    """
    Test pipeline for a module
    Shows exact prompt sent and response received
    """
    if test_request.module not in ["research", "property_opinion"]:
        raise HTTPException(status_code=400, detail="Invalid module")
    
    # Get config
    config = await get_module_config(test_request.module)
    
    if not config:
        raise HTTPException(status_code=404, detail=f"No config for {test_request.module}")
    
    # Get template
    template = await get_prompt_template(config["selected_prompt_id"])
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    # Attach (NO MODIFICATION)
    final_prompt = f"{template['template']}\n\n{test_request.sample_query}"
    
    # Log what's being sent
    logger.info(f"[OK] Test - Template: {len(template['template'])} chars")
    logger.info(f"[OK] Test - Query: {len(test_request.sample_query)} chars")
    logger.info(f"[OK] Test - Combined: {len(final_prompt)} chars")
    logger.info(f"[OK] Test - Pipeline: {[p['name'] for p in config['pipeline']]}")
    
    # Execute
    result = await execute_module_pipeline(
        module=test_request.module,
        user_query=test_request.sample_query,
        user_email="admin_test"
    )
    
    return {
        "module": test_request.module,
        "sample_query": test_request.sample_query,
        "template_used": template["name"],
        "final_prompt": final_prompt,
        "final_prompt_length": len(final_prompt),
        "pipeline_used": result["pipeline_used"],
        "response": result["response"],
        "response_length": len(result["response"]),
        "time_seconds": result["time_seconds"],
        "logs": [
            "[OK] Template fetched",
            "[OK] Template attached",
            f"[OK] Pipeline executed: {' → '.join(result['pipeline_used'])}",
            "[OK] Response returned"
        ]
    }

