"""
Validation Service
Runs automated validation checks and auto-healing for the system
"""
import os
import logging
import asyncio
from typing import Dict, Any, List
from datetime import datetime
from motor.motor_asyncio import AsyncIOMotorClient

logger = logging.getLogger(__name__)


class ValidationService:
    """Service for running system validation and auto-healing"""
    
    def __init__(self, db_client: AsyncIOMotorClient):
        self.db = db_client.legalindia
        self.validation_collection = self.db.admin_validation
        
    async def run_full_validation(self) -> Dict[str, Any]:
        """Run complete system validation"""
        start_time = datetime.utcnow()
        results = {
            "timestamp": start_time,
            "checks": [],
            "passed": 0,
            "failed": 0,
            "warnings": 0,
            "auto_healed": []
        }
        
        # 1. Database connectivity
        db_check = await self._check_database()
        results["checks"].append(db_check)
        if db_check["status"] == "pass":
            results["passed"] += 1
        else:
            results["failed"] += 1
        
        # 2. Environment variables
        env_check = await self._check_environment()
        results["checks"].append(env_check)
        if env_check["status"] == "pass":
            results["passed"] += 1
        elif env_check["status"] == "fail":
            results["failed"] += 1
        else:
            results["warnings"] += 1
        
        # 3. AI Pipeline availability
        pipeline_check = await self._check_pipelines()
        results["checks"].append(pipeline_check)
        if pipeline_check["status"] == "pass":
            results["passed"] += 1
        else:
            results["failed"] += 1
        
        # 4. File system permissions
        fs_check = await self._check_filesystem()
        results["checks"].append(fs_check)
        if fs_check["status"] == "pass":
            results["passed"] += 1
        else:
            results["failed"] += 1
        
        # 5. Database indexes
        index_check = await self._check_indexes()
        results["checks"].append(index_check)
        if index_check["status"] == "pass":
            results["passed"] += 1
        else:
            results["failed"] += 1
            # Auto-heal: recreate missing indexes
            if await self._heal_indexes():
                results["auto_healed"].append("database_indexes")
        
        # Calculate overall status
        duration = (datetime.utcnow() - start_time).total_seconds()
        results["duration_seconds"] = duration
        results["overall_status"] = "pass" if results["failed"] == 0 else "fail"
        results["auto_pass_rate"] = round((results["passed"] / len(results["checks"])) * 100, 2)
        
        # Save validation result
        await self.validation_collection.insert_one(results)
        
        logger.info(f"Validation complete: {results['passed']}/{len(results['checks'])} passed")
        
        return results
    
    async def _check_database(self) -> Dict[str, Any]:
        """Check MongoDB connectivity"""
        try:
            await self.db.command('ping')
            
            # Check collections exist
            collections = await self.db.list_collection_names()
            required = ["lawyers", "clients", "prompts"]
            missing = [c for c in required if c not in collections]
            
            if missing:
                return {
                    "name": "Database Connectivity",
                    "status": "warn",
                    "message": f"Missing collections: {missing}",
                    "details": {"collections": collections}
                }
            
            return {
                "name": "Database Connectivity",
                "status": "pass",
                "message": "MongoDB operational, all collections present",
                "details": {"collections": len(collections)}
            }
        except Exception as e:
            return {
                "name": "Database Connectivity",
                "status": "fail",
                "message": f"MongoDB error: {str(e)}",
                "details": {"error": str(e)}
            }
    
    async def _check_environment(self) -> Dict[str, Any]:
        """Check critical environment variables"""
        required_vars = {
            "MONGODB_URL": os.getenv("MONGODB_URL"),
            "DEEPSEEK_API_KEY": os.getenv("DEEPSEEK_API_KEY"),
            "SECRET_KEY": os.getenv("SECRET_KEY")
        }
        
        missing = [k for k, v in required_vars.items() if not v]
        
        if not missing:
            return {
                "name": "Environment Variables",
                "status": "pass",
                "message": "All critical env vars configured",
                "details": {"checked": list(required_vars.keys())}
            }
        else:
            return {
                "name": "Environment Variables",
                "status": "warn",
                "message": f"Missing: {', '.join(missing)}",
                "details": {"missing": missing}
            }
    
    async def _check_pipelines(self) -> Dict[str, Any]:
        """Check AI pipeline availability"""
        try:
            # Check DeepSeek
            deepseek_ok = bool(os.getenv("DEEPSEEK_API_KEY"))
            
            # Check InLegalBERT
            legalbert_ok = False
            try:
                from huggingface_hub import InferenceClient
                legalbert_ok = True
            except ImportError:
                pass
            
            if deepseek_ok and legalbert_ok:
                return {
                    "name": "AI Pipelines",
                    "status": "pass",
                    "message": "All AI services available",
                    "details": {"deepseek": True, "legalbert": True}
                }
            elif deepseek_ok or legalbert_ok:
                return {
                    "name": "AI Pipelines",
                    "status": "warn",
                    "message": "Partial AI availability",
                    "details": {"deepseek": deepseek_ok, "legalbert": legalbert_ok}
                }
            else:
                return {
                    "name": "AI Pipelines",
                    "status": "fail",
                    "message": "No AI services available",
                    "details": {"deepseek": False, "legalbert": False}
                }
        except Exception as e:
            return {
                "name": "AI Pipelines",
                "status": "fail",
                "message": str(e),
                "details": {"error": str(e)}
            }
    
    async def _check_filesystem(self) -> Dict[str, Any]:
        """Check filesystem permissions"""
        try:
            test_dirs = [
                "/Users/raghavankarthik/lindia-b/legalindia/backend/prompts",
                "/Users/raghavankarthik/lindia-b/legalindia/backend/uploads"
            ]
            
            for dir_path in test_dirs:
                os.makedirs(dir_path, exist_ok=True)
                
                # Test write
                test_file = os.path.join(dir_path, ".test_write")
                with open(test_file, 'w') as f:
                    f.write("test")
                os.remove(test_file)
            
            return {
                "name": "Filesystem Permissions",
                "status": "pass",
                "message": "All directories writable",
                "details": {"tested": test_dirs}
            }
        except Exception as e:
            return {
                "name": "Filesystem Permissions",
                "status": "fail",
                "message": str(e),
                "details": {"error": str(e)}
            }
    
    async def _check_indexes(self) -> Dict[str, Any]:
        """Check database indexes"""
        try:
            # Check critical indexes exist
            lawyers_indexes = await self.db.lawyers.index_information()
            prompts_indexes = await self.db.prompts.index_information()
            
            has_lawyers_email = any('email' in str(idx) for idx in lawyers_indexes.values())
            has_prompts_name = any('name' in str(idx) for idx in prompts_indexes.values())
            
            if has_lawyers_email and has_prompts_name:
                return {
                    "name": "Database Indexes",
                    "status": "pass",
                    "message": "All critical indexes present",
                    "details": {
                        "lawyers": len(lawyers_indexes),
                        "prompts": len(prompts_indexes)
                    }
                }
            else:
                return {
                    "name": "Database Indexes",
                    "status": "fail",
                    "message": "Missing critical indexes",
                    "details": {
                        "lawyers_email": has_lawyers_email,
                        "prompts_name": has_prompts_name
                    }
                }
        except Exception as e:
            return {
                "name": "Database Indexes",
                "status": "fail",
                "message": str(e),
                "details": {"error": str(e)}
            }
    
    async def _heal_indexes(self) -> bool:
        """Auto-heal: Create missing indexes"""
        try:
            # Create email index on lawyers (unique)
            await self.db.lawyers.create_index("email", unique=True)
            
            # Create name index on prompts
            await self.db.prompts.create_index("name")
            
            # Create created_at indexes for sorting
            await self.db.prompts.create_index("created_at")
            await self.db.lawyers.create_index("created_at")
            
            logger.info("✅ Auto-healed: Recreated missing database indexes")
            return True
        except Exception as e:
            logger.error(f"Failed to heal indexes: {e}")
            return False
    
    async def get_last_validation(self) -> Dict[str, Any]:
        """Get the most recent validation result"""
        result = await self.validation_collection.find_one(
            {},
            sort=[("timestamp", -1)]
        )
        
        if result:
            result["_id"] = str(result["_id"])
            return result
        
        return {
            "status": "none",
            "message": "No validation runs yet"
        }

