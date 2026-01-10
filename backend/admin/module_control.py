"""
Module Control System
Admin control for Research and Property Opinion modules
"""
import logging
import hashlib
import os
from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel
from bson import ObjectId

from db import get_client

logger = logging.getLogger(__name__)


# ============================================================================
# Models
# ============================================================================

class LLMPipelineItem(BaseModel):
    name: str
    order: int
    is_active: bool


class ModuleConfig(BaseModel):
    module: str
    selected_prompt_id: str
    pipeline: List[LLMPipelineItem]
    last_updated: datetime


class ModuleConfigUpdate(BaseModel):
    selected_prompt_id: Optional[str] = None
    pipeline: Optional[List[LLMPipelineItem]] = None


# ============================================================================
# Database Operations
# ============================================================================

async def get_module_config(module: str) -> Optional[dict]:
    """Get configuration for a module"""
    client = get_client()
    db = client.legalindia
    collection = db.module_config
    
    config = await collection.find_one({"module": module})
    
    if config:
        config["_id"] = str(config["_id"])
        logger.info(f"[OK] Config fetched for {module}")
    else:
        logger.warning(f"[FAIL] No config for {module}")
    
    return config


async def update_module_config(
    module: str,
    selected_prompt_id: Optional[str] = None,
    pipeline: Optional[List[dict]] = None
) -> dict:
    """
    Update module configuration
    Creates history backup before update
    """
    client = get_client()
    db = client.legalindia
    collection = db.module_config
    history_collection = db.config_history
    
    # Validation
    if module not in ["research", "property_opinion"]:
        raise ValueError(f"Invalid module: {module}. Must be 'research' or 'property_opinion'")
    
    # Get current config for backup
    current = await collection.find_one({"module": module})
    
    if current:
        # Backup to history
        current["_id"] = str(current["_id"])
        current["backup_timestamp"] = datetime.utcnow()
        await history_collection.insert_one(current)
        logger.info(f"[OK] Config backed up for {module}")
    
    # Build update
    update_data = {
        "module": module,
        "last_updated": datetime.utcnow()
    }
    
    if selected_prompt_id:
        update_data["selected_prompt_id"] = selected_prompt_id
    
    if pipeline:
        # Validate pipeline
        if not pipeline or len(pipeline) == 0:
            raise ValueError("Pipeline cannot be empty")
        
        update_data["pipeline"] = pipeline
    
    # Update or insert
    await collection.update_one(
        {"module": module},
        {"$set": update_data},
        upsert=True
    )
    
    logger.info(f"[OK] Config updated for {module}")
    
    # Return updated config
    return await get_module_config(module)


async def get_prompt_template(prompt_id: str) -> Optional[dict]:
    """Get prompt template by ID"""
    client = get_client()
    db = client.legalindia
    collection = db.prompt_templates
    
    try:
        template = await collection.find_one({"_id": ObjectId(prompt_id)})
        
        if template:
            template["_id"] = str(template["_id"])
            
            # Verify integrity with checksum
            stored_checksum = template.get("checksum")
            if stored_checksum:
                current_checksum = hashlib.md5(template["template"].encode()).hexdigest()
                if stored_checksum != current_checksum:
                    logger.error(f"[FAIL] Template integrity check failed for {prompt_id}")
                    return None
            
            logger.info(f"[OK] Template fetched: {prompt_id}")
            return template
        
    except Exception as e:
        logger.error(f"[FAIL] Error fetching template {prompt_id}: {e}")
    
    return None


async def list_prompt_templates(category: Optional[str] = None) -> List[dict]:
    """List all prompt templates"""
    client = get_client()
    db = client.legalindia
    collection = db.prompt_templates
    
    query = {"is_active": True}
    if category:
        query["category"] = category
    
    templates = await collection.find(query).to_list(length=100)
    
    for t in templates:
        t["_id"] = str(t["_id"])
    
    return templates


async def create_prompt_template(
    name: str,
    category: str,
    template: str,
    description: str = ""
) -> dict:
    """Create new prompt template with checksum"""
    client = get_client()
    db = client.legalindia
    collection = db.prompt_templates
    
    # Calculate checksum
    checksum = hashlib.md5(template.encode()).hexdigest()
    
    doc = {
        "name": name,
        "category": category,
        "template": template,
        "description": description,
        "checksum": checksum,
        "is_active": True,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    
    result = await collection.insert_one(doc)
    doc["_id"] = str(result.inserted_id)
    
    logger.info(f"[OK] Template created: {name}")
    
    return doc


# ============================================================================
# Pipeline Execution (No Modification)
# ============================================================================

async def execute_module_pipeline(
    module: str,
    user_query: str,
    user_email: str
) -> dict:
    """
    Execute pipeline for a module
    Fetch → Attach → Send → Store (NO MODIFICATION)
    """
    import time
    import httpx
    
    # Get module config
    config = await get_module_config(module)
    
    if not config:
        raise Exception(f"No config for module: {module}")
    
    logger.info(f"[OK] Config fetched for {module}")
    
    # Get prompt template
    template = await get_prompt_template(config["selected_prompt_id"])
    
    if not template:
        raise Exception(f"Template not found: {config['selected_prompt_id']}")
    
    logger.info(f"[OK] Template fetched")
    
    # Attach template to query (NO MODIFICATION)
    final_prompt = f"{template['template']}\n\n{user_query}"
    
    logger.info(f"[OK] Template attached: {len(template['template'])} + {len(user_query)} = {len(final_prompt)} chars")
    
    # Execute pipeline
    api_key = os.getenv("DEEPSEEK_API_KEY")
    
    if not api_key:
        raise Exception("No API key configured")
    
    start_time = time.time()
    current_text = final_prompt
    pipeline_used = []
    
    for llm_item in sorted(config["pipeline"], key=lambda x: x["order"]):
        if not llm_item["is_active"]:
            continue
        
        llm_name = llm_item["name"]
        pipeline_used.append(llm_name)
        
        logger.info(f"[OK] Executing {llm_name}...")
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    "https://api.deepseek.com/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json"
                    },
                    json={
                        "model": "deepseek-chat",
                        "messages": [{"role": "user", "content": current_text}],
                        "temperature": 0.3,
                        "max_tokens": 4000
                    },
                    timeout=120.0
                )
                
                if response.status_code == 200:
                    data = response.json()
                    current_text = data["choices"][0]["message"]["content"]
                    logger.info(f"[OK] {llm_name} completed: {len(current_text)} chars")
                else:
                    logger.error(f"[FAIL] {llm_name} error: {response.status_code}")
                    
        except Exception as e:
            logger.error(f"[FAIL] {llm_name} exception: {str(e)}")
    
    time_taken = time.time() - start_time
    
    logger.info(f"[OK] Pipeline execution complete")
    
    # Store result (NO MODIFICATION)
    query_id = await store_pipeline_result(
        user_email=user_email,
        module=module,
        user_query=user_query,
        final_prompt=final_prompt,
        response=current_text,
        pipeline_used=pipeline_used,
        time_seconds=time_taken
    )
    
    logger.info(f"[OK] Response stored: {query_id}")
    
    return {
        "query_id": query_id,
        "response": current_text,
        "pipeline_used": pipeline_used,
        "time_seconds": time_taken
    }


async def store_pipeline_result(
    user_email: str,
    module: str,
    user_query: str,
    final_prompt: str,
    response: str,
    pipeline_used: list,
    time_seconds: float
) -> str:
    """Store pipeline result"""
    client = get_client()
    db = client.legalindia
    collection = db.pipeline_results
    
    doc = {
        "user_email": user_email,
        "module": module,
        "query": user_query,
        "final_prompt": final_prompt,
        "response": response,
        "pipeline": pipeline_used,
        "time_seconds": time_seconds,
        "created_at": datetime.utcnow()
    }
    
    result = await collection.insert_one(doc)
    return str(result.inserted_id)

