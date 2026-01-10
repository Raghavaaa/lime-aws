"""
Template Save - Simple Working Endpoint
"""
import logging
import hashlib
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from datetime import datetime

from auth.clerk import verify_clerk_token
from db import get_client

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/template", tags=["Template Save"])


class SaveTemplateRequest(BaseModel):
    category: str
    template: str
    pipeline_order: list


@router.post("/save")
async def save_template(
    request: SaveTemplateRequest,
    current_user: dict = Depends(verify_clerk_token)
):
    """Save template - working endpoint"""
    try:
        client = get_client()
        db = client.legalindia
        collection = db.pipeline_templates
        
        # Calculate checksum
        checksum = hashlib.md5(request.template.encode()).hexdigest()
        
        # Update or insert
        result = await collection.update_one(
            {"category": request.category},
            {"$set": {
                "category": request.category,
                "template": request.template,
                "pipeline_order": request.pipeline_order,
                "checksum": checksum,
                "is_active": True,
                "updated_at": datetime.utcnow()
            }},
            upsert=True
        )
        
        logger.info(f"[OK] Template saved for {request.category}")
        
        return {
            "success": True,
            "category": request.category,
            "template_length": len(request.template),
            "pipeline": request.pipeline_order
        }
        
    except Exception as e:
        logger.error(f"[FAIL] Save error: {e}")
        return {"success": False, "error": str(e)}





