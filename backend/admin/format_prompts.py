"""
Format Prompts System
Separates FORMAT TEMPLATES from USER QUERIES
"""
import logging
from typing import Optional
from datetime import datetime
from bson import ObjectId

from db import get_client

logger = logging.getLogger(__name__)


# ============================================================================
# Format Prompt Database Operations
# ============================================================================

async def create_format_prompt(
    name: str,
    description: str,
    format_text: str,
    category: str,
    created_by: str = "system"
) -> dict:
    """
    Create a format prompt template
    
    Example:
    name: "Aggressive 10 Lines"
    format_text: "FILE A BAIL APPLICATION IMMEDIATELY!..."
    category: "Bail Application"
    """
    client = get_client()
    db = client.legalindia
    collection = db.format_prompts
    
    doc = {
        "name": name,
        "description": description,
        "format_text": format_text,
        "category": category,
        "is_active": True,
        "created_by": created_by,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    
    result = await collection.insert_one(doc)
    doc["_id"] = str(result.inserted_id)
    
    logger.info(f"Created format prompt: {name} for {category}")
    return doc


async def get_format_prompt_by_name(name: str, category: str) -> Optional[dict]:
    """Get format prompt by name and category"""
    client = get_client()
    db = client.legalindia
    collection = db.format_prompts
    
    prompt = await collection.find_one({
        "name": name,
        "category": category,
        "is_active": True
    })
    
    if prompt:
        prompt["_id"] = str(prompt["_id"])
    return prompt


async def get_default_format_for_category(category: str) -> Optional[dict]:
    """Get default format prompt for a category"""
    client = get_client()
    db = client.legalindia
    collection = db.format_prompts
    
    # Get first active format for category
    prompt = await collection.find_one({
        "category": category,
        "is_active": True
    })
    
    if prompt:
        prompt["_id"] = str(prompt["_id"])
    return prompt


async def list_format_prompts(category: Optional[str] = None) -> list:
    """List all format prompts"""
    client = get_client()
    db = client.legalindia
    collection = db.format_prompts
    
    query = {"is_active": True}
    if category:
        query["category"] = category
    
    prompts = await collection.find(query).to_list(length=100)
    
    for p in prompts:
        p["_id"] = str(p["_id"])
    
    return prompts


# ============================================================================
# Pipeline Configuration (per category)
# ============================================================================

async def set_category_pipeline(
    category: str,
    pipeline_order: list,
    format_prompt_name: str
) -> dict:
    """
    Set pipeline configuration for a category
    
    Example:
    category: "Bail Application"
    pipeline_order: ["LegalBERT", "DeepSeek"]
    format_prompt_name: "Aggressive 10 Lines"
    """
    client = get_client()
    db = client.legalindia
    collection = db.category_pipelines
    
    # Upsert (update or insert)
    doc = {
        "category": category,
        "pipeline_order": pipeline_order,
        "format_prompt_name": format_prompt_name,
        "updated_at": datetime.utcnow()
    }
    
    result = await collection.update_one(
        {"category": category},
        {"$set": doc},
        upsert=True
    )
    
    logger.info(f"Set pipeline for {category}: {pipeline_order}")
    return doc


async def get_category_pipeline(category: str) -> Optional[dict]:
    """Get pipeline configuration for a category"""
    client = get_client()
    db = client.legalindia
    collection = db.category_pipelines
    
    pipeline = await collection.find_one({"category": category})
    
    if pipeline:
        pipeline["_id"] = str(pipeline["_id"])
    
    return pipeline


# ============================================================================
# Combined Prompt Generation
# ============================================================================

def combine_format_and_query(format_text: str, user_query: str) -> str:
    """
    Combine format prompt with user query
    
    Example:
    format_text: "FILE A BAIL APPLICATION IMMEDIATELY!..."
    user_query: "murder bail"
    
    Returns: Combined prompt for LLM
    """
    combined = f"{format_text}\n\nUser's Query: {user_query}\n\nProvide response following the EXACT format structure above."
    
    logger.info(f"Combined prompt: {len(format_text)} chars (format) + {len(user_query)} chars (query) = {len(combined)} chars")
    
    return combined





