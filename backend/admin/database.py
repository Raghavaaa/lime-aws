"""
Admin Database Operations - MongoDB
Handles all admin-related database operations
"""
import os
import logging
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from bson import ObjectId
import bcrypt
from motor.motor_asyncio import AsyncIOMotorClient

from admin.models import (
    AdminUser, PromptModel, LLMConfig, AdminLog, LLMRequestLog,
    LLMProvider, ModuleType, PromptVersion
)

logger = logging.getLogger(__name__)

# MongoDB connection
_mongo_client: Optional[AsyncIOMotorClient] = None


def get_admin_db():
    """Get MongoDB database for admin operations"""
    global _mongo_client
    if _mongo_client is None:
        mongodb_url = os.getenv("MONGODB_URL", "mongodb://localhost:27017")
        _mongo_client = AsyncIOMotorClient(mongodb_url)
    return _mongo_client.legalindia_admin


# ============================================================================
# Admin User Operations
# ============================================================================

async def create_admin_user(
    email: str,
    password: str,
    full_name: str,
    is_super_admin: bool = True,
    allowed_ips: List[str] = None
) -> AdminUser:
    """Create a new admin user"""
    db = get_admin_db()
    collection = db.admin_users
    
    # Check if admin already exists
    existing = await collection.find_one({"email": email})
    if existing:
        raise ValueError(f"Admin with email {email} already exists")
    
    # Hash password
    password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    
    admin_doc = {
        "email": email,
        "password_hash": password_hash,
        "full_name": full_name,
        "is_super_admin": is_super_admin,
        "is_active": True,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "allowed_ips": allowed_ips or []
    }
    
    result = await collection.insert_one(admin_doc)
    admin_doc["_id"] = str(result.inserted_id)
    
    logger.info(f"Created admin user: {email}")
    return AdminUser(**admin_doc)


async def verify_admin_password(email: str, password: str) -> Optional[AdminUser]:
    """Verify admin credentials"""
    db = get_admin_db()
    collection = db.admin_users
    
    admin = await collection.find_one({"email": email})
    if not admin:
        return None
    
    if not admin.get("is_active"):
        return None
    
    password_hash = admin.get("password_hash")
    if not password_hash:
        return None
    
    if bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8')):
        # Update last login
        await collection.update_one(
            {"_id": admin["_id"]},
            {"$set": {"last_login": datetime.utcnow()}}
        )
        admin["_id"] = str(admin["_id"])
        return AdminUser(**admin)
    
    return None


async def get_admin_by_id(admin_id: str) -> Optional[AdminUser]:
    """Get admin user by ID"""
    db = get_admin_db()
    collection = db.admin_users
    
    try:
        admin = await collection.find_one({"_id": ObjectId(admin_id)})
        if admin:
            admin["_id"] = str(admin["_id"])
            return AdminUser(**admin)
    except Exception as e:
        logger.error(f"Error getting admin by ID: {e}")
    return None


async def get_admin_by_email(email: str) -> Optional[AdminUser]:
    """Get admin user by email"""
    db = get_admin_db()
    collection = db.admin_users
    
    admin = await collection.find_one({"email": email})
    if admin:
        admin["_id"] = str(admin["_id"])
        return AdminUser(**admin)
    return None


# ============================================================================
# Prompt Management Operations
# ============================================================================

async def create_prompt(
    name: str,
    description: str,
    instruction: str,
    module: ModuleType,
    pipeline_order: List[LLMProvider],
    created_by: str
) -> PromptModel:
    """Create a new prompt"""
    db = get_admin_db()
    collection = db.prompts
    
    prompt_doc = {
        "name": name,
        "description": description,
        "instruction": instruction,
        "module": module.value,
        "pipeline_order": [p.value for p in pipeline_order],
        "is_active": True,
        "version": 1,
        "version_history": [],
        "created_by": created_by,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    
    result = await collection.insert_one(prompt_doc)
    prompt_doc["_id"] = str(result.inserted_id)
    
    logger.info(f"Created prompt: {name} for module {module}")
    return PromptModel(**prompt_doc)


async def get_prompt_by_id(prompt_id: str) -> Optional[PromptModel]:
    """Get prompt by ID"""
    db = get_admin_db()
    collection = db.prompts
    
    try:
        prompt = await collection.find_one({"_id": ObjectId(prompt_id)})
        if prompt:
            prompt["_id"] = str(prompt["_id"])
            return PromptModel(**prompt)
    except Exception as e:
        logger.error(f"Error getting prompt: {e}")
    return None


async def list_prompts(
    module: Optional[ModuleType] = None,
    is_active: Optional[bool] = None
) -> List[PromptModel]:
    """List all prompts with optional filters"""
    db = get_admin_db()
    collection = db.prompts
    
    query = {}
    if module:
        query["module"] = module.value
    if is_active is not None:
        query["is_active"] = is_active
    
    prompts = await collection.find(query).sort("created_at", -1).to_list(length=1000)
    
    result = []
    for prompt in prompts:
        prompt["_id"] = str(prompt["_id"])
        try:
            result.append(PromptModel(**prompt))
        except Exception as e:
            logger.error(f"Error parsing prompt: {e}")
    
    return result


async def update_prompt(
    prompt_id: str,
    updated_by: str,
    reason: Optional[str] = None,
    **updates
) -> Optional[PromptModel]:
    """Update a prompt and maintain version history"""
    db = get_admin_db()
    collection = db.prompts
    
    try:
        # Get current prompt
        current = await collection.find_one({"_id": ObjectId(prompt_id)})
        if not current:
            return None
        
        # Save current version to history
        if "instruction" in updates and updates["instruction"] != current.get("instruction"):
            version_entry = {
                "version": current.get("version", 1),
                "instruction": current.get("instruction", ""),
                "modified_by": updated_by,
                "modified_at": datetime.utcnow(),
                "reason": reason
            }
            
            # Increment version
            updates["version"] = current.get("version", 1) + 1
            
            # Add to history
            await collection.update_one(
                {"_id": ObjectId(prompt_id)},
                {"$push": {"version_history": version_entry}}
            )
        
        # Update prompt
        updates["updated_at"] = datetime.utcnow()
        
        result = await collection.update_one(
            {"_id": ObjectId(prompt_id)},
            {"$set": updates}
        )
        
        if result.modified_count > 0:
            return await get_prompt_by_id(prompt_id)
        
    except Exception as e:
        logger.error(f"Error updating prompt: {e}")
    
    return None


async def delete_prompt(prompt_id: str) -> bool:
    """Delete a prompt (soft delete by setting is_active=False)"""
    db = get_admin_db()
    collection = db.prompts
    
    try:
        result = await collection.update_one(
            {"_id": ObjectId(prompt_id)},
            {"$set": {"is_active": False, "updated_at": datetime.utcnow()}}
        )
        return result.modified_count > 0
    except Exception as e:
        logger.error(f"Error deleting prompt: {e}")
        return False


async def get_prompt_by_module(module: ModuleType) -> Optional[PromptModel]:
    """Get active prompt for a module"""
    db = get_admin_db()
    collection = db.prompts
    
    prompt = await collection.find_one({
        "module": module.value,
        "is_active": True
    })
    
    if prompt:
        prompt["_id"] = str(prompt["_id"])
        return PromptModel(**prompt)
    return None


# ============================================================================
# LLM Configuration Operations
# ============================================================================

async def create_llm_config(config_data: Dict[str, Any]) -> LLMConfig:
    """Create LLM configuration"""
    db = get_admin_db()
    collection = db.llm_configs
    
    # Encrypt API key if present
    if "api_key" in config_data and config_data["api_key"]:
        # TODO: Implement encryption
        pass
    
    config_doc = {
        **config_data,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "total_requests": 0,
        "total_failures": 0,
        "total_tokens_used": 0,
        "avg_response_time_ms": 0,
        "circuit_breaker_state": "CLOSED",
        "circuit_breaker_failures": 0,
        "response_quality_weight": 1.0
    }
    
    result = await collection.insert_one(config_doc)
    config_doc["_id"] = str(result.inserted_id)
    
    logger.info(f"Created LLM config: {config_data.get('name')}")
    return LLMConfig(**config_doc)


async def get_llm_config(llm_name: LLMProvider) -> Optional[LLMConfig]:
    """Get LLM configuration by name"""
    db = get_admin_db()
    collection = db.llm_configs
    
    config = await collection.find_one({"name": llm_name.value})
    if config:
        config["_id"] = str(config["_id"])
        return LLMConfig(**config)
    return None


async def list_llm_configs(is_active: Optional[bool] = None) -> List[LLMConfig]:
    """List all LLM configurations"""
    db = get_admin_db()
    collection = db.llm_configs
    
    query = {}
    if is_active is not None:
        query["is_active"] = is_active
    
    configs = await collection.find(query).sort("order", 1).to_list(length=100)
    
    result = []
    for config in configs:
        config["_id"] = str(config["_id"])
        try:
            result.append(LLMConfig(**config))
        except Exception as e:
            logger.error(f"Error parsing LLM config: {e}")
    
    return result


async def update_llm_config(llm_name: LLMProvider, **updates) -> Optional[LLMConfig]:
    """Update LLM configuration"""
    db = get_admin_db()
    collection = db.llm_configs
    
    updates["updated_at"] = datetime.utcnow()
    
    result = await collection.update_one(
        {"name": llm_name.value},
        {"$set": updates}
    )
    
    if result.modified_count > 0:
        return await get_llm_config(llm_name)
    return None


async def update_llm_stats(
    llm_name: LLMProvider,
    success: bool,
    response_time_ms: float,
    tokens_used: int = 0,
    error: Optional[str] = None
):
    """Update LLM usage statistics"""
    db = get_admin_db()
    collection = db.llm_configs
    
    config = await collection.find_one({"name": llm_name.value})
    if not config:
        return
    
    total_requests = config.get("total_requests", 0) + 1
    total_failures = config.get("total_failures", 0) + (0 if success else 1)
    total_tokens = config.get("total_tokens_used", 0) + tokens_used
    
    # Calculate new average response time
    old_avg = config.get("avg_response_time_ms", 0)
    new_avg = ((old_avg * (total_requests - 1)) + response_time_ms) / total_requests
    
    updates = {
        "total_requests": total_requests,
        "total_failures": total_failures,
        "total_tokens_used": total_tokens,
        "avg_response_time_ms": new_avg,
        "last_used_at": datetime.utcnow()
    }
    
    if not success and error:
        updates["last_error"] = error
        updates["last_error_at"] = datetime.utcnow()
        
        # Update circuit breaker
        cb_failures = config.get("circuit_breaker_failures", 0) + 1
        updates["circuit_breaker_failures"] = cb_failures
        updates["circuit_breaker_last_failure"] = datetime.utcnow()
        
        # Open circuit if too many failures
        if cb_failures >= 5:
            updates["circuit_breaker_state"] = "OPEN"
            logger.warning(f"Circuit breaker OPENED for {llm_name.value}")
    else:
        # Reset circuit breaker on success
        if config.get("circuit_breaker_state") == "HALF_OPEN":
            updates["circuit_breaker_state"] = "CLOSED"
            updates["circuit_breaker_failures"] = 0
            logger.info(f"Circuit breaker CLOSED for {llm_name.value}")
    
    await collection.update_one(
        {"name": llm_name.value},
        {"$set": updates}
    )


async def reset_circuit_breaker(llm_name: LLMProvider):
    """Reset circuit breaker for an LLM"""
    db = get_admin_db()
    collection = db.llm_configs
    
    await collection.update_one(
        {"name": llm_name.value},
        {"$set": {
            "circuit_breaker_state": "HALF_OPEN",
            "circuit_breaker_failures": 0,
            "updated_at": datetime.utcnow()
        }}
    )
    logger.info(f"Circuit breaker reset to HALF_OPEN for {llm_name.value}")


# ============================================================================
# Logging Operations
# ============================================================================

async def log_admin_action(
    admin_id: str,
    admin_email: str,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None
):
    """Log admin action"""
    db = get_admin_db()
    collection = db.admin_logs
    
    log_doc = {
        "admin_id": admin_id,
        "admin_email": admin_email,
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "details": details or {},
        "ip_address": ip_address,
        "timestamp": datetime.utcnow()
    }
    
    await collection.insert_one(log_doc)


async def log_llm_request(
    llm_provider: LLMProvider,
    request_data: Dict[str, Any],
    success: bool,
    response_time_ms: float,
    response_data: Optional[Dict[str, Any]] = None,
    error: Optional[str] = None,
    tokens_used: int = 0,
    prompt_id: Optional[str] = None
):
    """Log LLM request"""
    db = get_admin_db()
    collection = db.llm_request_logs
    
    log_doc = {
        "prompt_id": prompt_id,
        "llm_provider": llm_provider.value,
        "request_data": request_data,
        "response_data": response_data,
        "success": success,
        "error": error,
        "response_time_ms": response_time_ms,
        "tokens_used": tokens_used,
        "timestamp": datetime.utcnow()
    }
    
    await collection.insert_one(log_doc)


async def get_admin_logs(
    limit: int = 100,
    admin_id: Optional[str] = None,
    action: Optional[str] = None
) -> List[AdminLog]:
    """Get admin activity logs"""
    db = get_admin_db()
    collection = db.admin_logs
    
    query = {}
    if admin_id:
        query["admin_id"] = admin_id
    if action:
        query["action"] = action
    
    logs = await collection.find(query).sort("timestamp", -1).limit(limit).to_list(length=limit)
    
    result = []
    for log in logs:
        log["_id"] = str(log["_id"])
        try:
            result.append(AdminLog(**log))
        except Exception as e:
            logger.error(f"Error parsing admin log: {e}")
    
    return result


async def get_llm_request_logs(
    limit: int = 100,
    llm_provider: Optional[LLMProvider] = None,
    success: Optional[bool] = None
) -> List[LLMRequestLog]:
    """Get LLM request logs"""
    db = get_admin_db()
    collection = db.llm_request_logs
    
    query = {}
    if llm_provider:
        query["llm_provider"] = llm_provider.value
    if success is not None:
        query["success"] = success
    
    logs = await collection.find(query).sort("timestamp", -1).limit(limit).to_list(length=limit)
    
    result = []
    for log in logs:
        log["_id"] = str(log["_id"])
        try:
            result.append(LLMRequestLog(**log))
        except Exception as e:
            logger.error(f"Error parsing LLM request log: {e}")
    
    return result





