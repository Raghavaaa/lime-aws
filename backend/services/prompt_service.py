"""
Prompt Template Service
Manages CRUD operations for prompt templates and integration with AI pipeline
"""
import os
import logging
from typing import List, Optional, Dict, Any
from datetime import datetime
from motor.motor_asyncio import AsyncIOMotorClient
from bson import ObjectId

from models.prompt import PromptTemplate, PromptCreate, PromptUpdate, PromptResponse

logger = logging.getLogger(__name__)


class PromptService:
    """Service for managing prompt templates"""
    
    def __init__(self, db_client: AsyncIOMotorClient):
        self.db = db_client.legalindia
        self.collection = self.db.prompts
        
    async def create_prompt(self, prompt: PromptCreate, created_by: str = "admin") -> PromptResponse:
        """Create a new prompt template"""
        prompt_dict = prompt.dict()
        prompt_dict["created_by"] = created_by
        prompt_dict["created_at"] = datetime.utcnow()
        prompt_dict["updated_at"] = datetime.utcnow()
        prompt_dict["active"] = True
        prompt_dict["usage_count"] = 0
        
        result = await self.collection.insert_one(prompt_dict)
        
        # Also save to filesystem for backward compatibility
        prompts_dir = "/Users/raghavankarthik/lindia-b/legalindia/backend/prompts"
        os.makedirs(prompts_dir, exist_ok=True)
        
        filename = f"{prompt.name.lower().replace(' ', '_')}_prompt.txt"
        filepath = os.path.join(prompts_dir, filename)
        
        with open(filepath, 'w') as f:
            f.write(prompt.content)
        
        logger.info(f"Created prompt template: {prompt.name} (ID: {result.inserted_id})")
        
        created = await self.collection.find_one({"_id": result.inserted_id})
        return self._to_response(created)
    
    async def get_prompt(self, prompt_id: str) -> Optional[PromptResponse]:
        """Get prompt by ID"""
        try:
            prompt = await self.collection.find_one({"_id": ObjectId(prompt_id)})
            return self._to_response(prompt) if prompt else None
        except Exception as e:
            logger.error(f"Error fetching prompt {prompt_id}: {e}")
            return None
    
    async def get_prompt_by_name(self, name: str) -> Optional[PromptResponse]:
        """Get prompt by name"""
        prompt = await self.collection.find_one({"name": name, "active": True})
        return self._to_response(prompt) if prompt else None
    
    async def list_prompts(self, active_only: bool = True) -> List[PromptResponse]:
        """List all prompts"""
        query = {"active": True} if active_only else {}
        cursor = self.collection.find(query).sort("created_at", -1)
        prompts = await cursor.to_list(length=100)
        return [self._to_response(p) for p in prompts]
    
    async def update_prompt(self, prompt_id: str, update: PromptUpdate) -> Optional[PromptResponse]:
        """Update prompt template"""
        try:
            update_dict = {k: v for k, v in update.dict().items() if v is not None}
            update_dict["updated_at"] = datetime.utcnow()
            
            result = await self.collection.update_one(
                {"_id": ObjectId(prompt_id)},
                {"$set": update_dict}
            )
            
            if result.modified_count > 0:
                # Update filesystem if content changed
                if "content" in update_dict:
                    prompt = await self.collection.find_one({"_id": ObjectId(prompt_id)})
                    if prompt:
                        prompts_dir = "/Users/raghavankarthik/lindia-b/legalindia/backend/prompts"
                        filename = f"{prompt['name'].lower().replace(' ', '_')}_prompt.txt"
                        filepath = os.path.join(prompts_dir, filename)
                        
                        with open(filepath, 'w') as f:
                            f.write(update_dict["content"])
                
                logger.info(f"Updated prompt {prompt_id}")
                return await self.get_prompt(prompt_id)
            
            return None
        except Exception as e:
            logger.error(f"Error updating prompt {prompt_id}: {e}")
            return None
    
    async def delete_prompt(self, prompt_id: str) -> bool:
        """Soft delete (deactivate) a prompt"""
        try:
            result = await self.collection.update_one(
                {"_id": ObjectId(prompt_id)},
                {"$set": {"active": False, "updated_at": datetime.utcnow()}}
            )
            return result.modified_count > 0
        except Exception as e:
            logger.error(f"Error deleting prompt {prompt_id}: {e}")
            return False
    
    async def increment_usage(self, prompt_id: str):
        """Increment usage counter"""
        try:
            await self.collection.update_one(
                {"_id": ObjectId(prompt_id)},
                {"$inc": {"usage_count": 1}}
            )
        except Exception as e:
            logger.error(f"Error incrementing usage for {prompt_id}: {e}")
    
    def _to_response(self, prompt: Dict[str, Any]) -> PromptResponse:
        """Convert MongoDB document to PromptResponse"""
        if not prompt:
            return None
        
        return PromptResponse(
            id=str(prompt["_id"]),
            name=prompt.get("name", ""),
            tone=prompt.get("tone", ""),
            target_length_min=prompt.get("target_length_min", 200),
            target_length_max=prompt.get("target_length_max", 800),
            content=prompt.get("content", ""),
            model_preference=prompt.get("model_preference"),
            active=prompt.get("active", True),
            usage_count=prompt.get("usage_count", 0),
            created_at=prompt.get("created_at", datetime.utcnow()),
            updated_at=prompt.get("updated_at", datetime.utcnow())
        )

