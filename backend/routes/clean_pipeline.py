"""
Clean Pipeline - No Modification System
Fetch → Attach → Send → Store (Nothing else)
"""
import logging
import time
import httpx
import os
import hashlib
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from datetime import datetime

from auth.clerk import verify_clerk_token
from db import get_client
from bson import ObjectId

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/pipeline", tags=["Clean Pipeline"])


class PipelineRequest(BaseModel):
    query: str
    category: str


class PipelineResponse(BaseModel):
    query_id: str
    query: str
    category: str
    template_used: str
    response: str
    pipeline: list
    time_seconds: float


# ============================================================================
# Template Retrieval (No Modification)
# ============================================================================

async def fetch_template(category: str) -> dict:
    """Fetch exact template from database"""
    client = get_client()
    db = client.legalindia
    collection = db.pipeline_templates
    
    template_doc = await collection.find_one({
        "category": category,
        "is_active": True
    })
    
    if not template_doc:
        logger.error(f"[FAIL] Template not found for category: {category}")
        return None
    
    logger.info(f"[OK] Template fetched for {category}")
    return template_doc


async def verify_template_integrity(template_doc: dict) -> bool:
    """Verify template integrity with checksum"""
    stored_checksum = template_doc.get("checksum")
    current_checksum = hashlib.md5(template_doc["template"].encode()).hexdigest()
    
    if stored_checksum and stored_checksum != current_checksum:
        logger.error(f"[FAIL] Template integrity mismatch for {template_doc['category']}")
        return False
    
    logger.info(f"[OK] Template integrity verified")
    return True


# ============================================================================
# Prompt Attachment (No Modification)
# ============================================================================

def attach_template_to_query(template: str, user_query: str) -> str:
    """
    Attach template to query - NO MODIFICATION
    Just concatenate: template + newlines + query
    """
    final_prompt = f"{template}\n\n{user_query}"
    
    logger.info(f"[OK] Template attached: {len(template)} + {len(user_query)} = {len(final_prompt)} chars")
    
    return final_prompt


# ============================================================================
# Pipeline Execution (No Modification)
# ============================================================================

async def execute_llm_pipeline(final_prompt: str, pipeline_order: list) -> dict:
    """
    Execute LLM pipeline - NO MODIFICATION
    Sends final_prompt exactly as-is through each LLM
    """
    api_key = os.getenv("DEEPSEEK_API_KEY")
    
    if not api_key:
        logger.error("[FAIL] No API key configured")
        raise Exception("No API key")
    
    logger.info(f"[OK] Query sent to LLM pipeline: {pipeline_order}")
    
    start_time = time.time()
    current_text = final_prompt
    
    for llm_name in pipeline_order:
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
                        "messages": [
                            {"role": "user", "content": current_text}
                        ],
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
    
    logger.info(f"[OK] Pipeline execution complete: {time_taken:.2f}s")
    
    return {
        "response": current_text,
        "time_seconds": time_taken
    }


# ============================================================================
# Storage (No Modification)
# ============================================================================

async def store_result(
    user_email: str,
    query: str,
    category: str,
    final_prompt: str,
    response: str,
    pipeline: list
) -> str:
    """Store result - NO MODIFICATION"""
    client = get_client()
    db = client.legalindia
    collection = db.pipeline_results
    
    doc = {
        "user_email": user_email,
        "category": category,
        "query": query,
        "final_prompt": final_prompt,
        "response": response,
        "pipeline": pipeline,
        "created_at": datetime.utcnow()
    }
    
    result = await collection.insert_one(doc)
    query_id = str(result.inserted_id)
    
    logger.info(f"[OK] Response stored: {query_id}")
    
    return query_id


# ============================================================================
# Main Endpoint
# ============================================================================

@router.post("/execute", response_model=PipelineResponse)
async def execute_clean_pipeline(
    request: PipelineRequest,
    current_user: dict = Depends(verify_clerk_token)
):
    """
    Clean pipeline execution
    Fetch → Attach → Send → Store (NO MODIFICATION)
    """
    user_email = current_user["email"]
    
    # Step 1: Fetch template
    template_doc = await fetch_template(request.category)
    
    if not template_doc:
        raise HTTPException(status_code=404, detail=f"No template for category: {request.category}")
    
    # Step 2: Verify integrity
    if not await verify_template_integrity(template_doc):
        raise HTTPException(status_code=500, detail="Template integrity check failed")
    
    # Step 3: Attach template to query (NO MODIFICATION)
    final_prompt = attach_template_to_query(
        template=template_doc["template"],
        user_query=request.query
    )
    
    # Step 4: Execute pipeline
    pipeline_order = template_doc.get("pipeline_order", ["DeepSeek"])
    
    result = await execute_llm_pipeline(
        final_prompt=final_prompt,
        pipeline_order=pipeline_order
    )
    
    # Step 5: Store (NO MODIFICATION)
    query_id = await store_result(
        user_email=user_email,
        query=request.query,
        category=request.category,
        final_prompt=final_prompt,
        response=result["response"],
        pipeline=pipeline_order
    )
    
    logger.info(f"[OK] Execution complete for {user_email}")
    
    return PipelineResponse(
        query_id=query_id,
        query=request.query,
        category=request.category,
        template_used=template_doc.get("name", request.category),
        response=result["response"],
        pipeline=pipeline_order,
        time_seconds=result["time_seconds"]
    )


# ============================================================================
# Template Management
# ============================================================================

class TemplateSetRequest(BaseModel):
    category: str
    template: str
    pipeline_order: list


@router.post("/template/set")
async def set_template(
    request: TemplateSetRequest,
    current_user: dict = Depends(verify_clerk_token)
):
    """Set template for category"""
    client = get_client()
    db = client.legalindia
    collection = db.pipeline_templates
    
    # Calculate checksum
    checksum = hashlib.md5(request.template.encode()).hexdigest()
    
    doc = {
        "category": request.category,
        "template": request.template,
        "pipeline_order": request.pipeline_order,
        "checksum": checksum,
        "is_active": True,
        "updated_at": datetime.utcnow()
    }
    
    await collection.update_one(
        {"category": request.category},
        {"$set": doc},
        upsert=True
    )
    
    logger.info(f"[OK] Template set for {request.category}")
    
    return {
        "category": request.category,
        "template_length": len(request.template),
        "checksum": checksum,
        "pipeline_order": request.pipeline_order
    }


@router.get("/template/{category}")
async def get_template_info(category: str):
    """Get template info"""
    template_doc = await fetch_template(category)
    
    if not template_doc:
        raise HTTPException(status_code=404, detail="Template not found")
    
    return {
        "category": template_doc["category"],
        "template": template_doc["template"],
        "pipeline_order": template_doc.get("pipeline_order", []),
        "checksum": template_doc.get("checksum")
    }


# ============================================================================
# Test/Debug Endpoint
# ============================================================================

@router.post("/test")
async def test_pipeline(
    request: PipelineRequest,
    current_user: dict = Depends(verify_clerk_token)
):
    """
    Test endpoint - Shows exact prompt being sent to LLM
    For developer testing only
    """
    # Fetch template
    template_doc = await fetch_template(request.category)
    
    if not template_doc:
        return {"error": "No template found"}
    
    # Attach
    final_prompt = attach_template_to_query(
        template=template_doc["template"],
        user_query=request.query
    )
    
    return {
        "category": request.category,
        "user_query": request.query,
        "template_length": len(template_doc["template"]),
        "final_prompt_length": len(final_prompt),
        "final_prompt": final_prompt,
        "pipeline_order": template_doc.get("pipeline_order", []),
        "note": "This is the EXACT text sent to LLM - no modification"
    }

