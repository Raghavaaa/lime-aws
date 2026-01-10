"""
Database Backup Service
Automated daily backups with 7-day retention
"""
import os
import logging
import asyncio
import shutil
from datetime import datetime, timedelta
from typing import List, Dict, Any
from pathlib import Path
import subprocess

logger = logging.getLogger(__name__)


class BackupService:
    """Service for automated database backups"""
    
    def __init__(self, backup_dir: str = "/Users/raghavankarthik/lindia-b/shared/backups"):
        self.backup_dir = Path(backup_dir)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self.retention_days = 7
        
    async def create_backup(self) -> Dict[str, Any]:
        """Create a MongoDB backup"""
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        backup_path = self.backup_dir / f"backup_{timestamp}"
        
        try:
            # Create backup directory
            backup_path.mkdir(parents=True, exist_ok=True)
            
            # MongoDB dump command
            mongodb_url = os.getenv("MONGODB_URL", "mongodb://localhost:27017")
            
            # Use mongodump if available
            try:
                cmd = [
                    "mongodump",
                    "--uri", mongodb_url,
                    "--out", str(backup_path),
                    "--gzip"
                ]
                
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
                
                if result.returncode == 0:
                    # Get backup size
                    backup_size = sum(f.stat().st_size for f in backup_path.rglob('*') if f.is_file())
                    backup_size_mb = backup_size / (1024 * 1024)
                    
                    logger.info(f"✅ Backup created: {backup_path} ({backup_size_mb:.2f} MB)")
                    
                    return {
                        "status": "success",
                        "path": str(backup_path),
                        "size_mb": round(backup_size_mb, 2),
                        "timestamp": timestamp,
                        "method": "mongodump"
                    }
                else:
                    raise Exception(f"mongodump failed: {result.stderr}")
                    
            except FileNotFoundError:
                # Fallback: JSON export (basic backup)
                logger.warning("mongodump not found, using basic JSON export")
                
                from motor.motor_asyncio import AsyncIOMotorClient
                client = AsyncIOMotorClient(mongodb_url)
                db = client.legalindia
                
                collections = await db.list_collection_names()
                
                for coll_name in collections:
                    coll = db[coll_name]
                    docs = await coll.find({}).to_list(length=None)
                    
                    # Save to JSON
                    import json
                    coll_file = backup_path / f"{coll_name}.json"
                    with open(coll_file, 'w') as f:
                        json.dump(docs, f, default=str)
                
                backup_size = sum(f.stat().st_size for f in backup_path.rglob('*') if f.is_file())
                backup_size_mb = backup_size / (1024 * 1024)
                
                logger.info(f"✅ JSON backup created: {backup_path} ({backup_size_mb:.2f} MB)")
                
                return {
                    "status": "success",
                    "path": str(backup_path),
                    "size_mb": round(backup_size_mb, 2),
                    "timestamp": timestamp,
                    "method": "json_export"
                }
                
        except Exception as e:
            logger.error(f"Backup failed: {e}")
            # Clean up failed backup
            if backup_path.exists():
                shutil.rmtree(backup_path)
            
            return {
                "status": "failed",
                "error": str(e),
                "timestamp": timestamp
            }
    
    async def cleanup_old_backups(self) -> int:
        """Remove backups older than retention period"""
        cutoff = datetime.utcnow() - timedelta(days=self.retention_days)
        removed = 0
        
        try:
            for backup in self.backup_dir.iterdir():
                if backup.is_dir() and backup.name.startswith("backup_"):
                    # Extract timestamp from name
                    try:
                        timestamp_str = backup.name.replace("backup_", "")
                        backup_time = datetime.strptime(timestamp_str, "%Y%m%d_%H%M%S")
                        
                        if backup_time < cutoff:
                            shutil.rmtree(backup)
                            removed += 1
                            logger.info(f"Removed old backup: {backup.name}")
                    except ValueError:
                        # Skip if timestamp parsing fails
                        pass
            
            return removed
        except Exception as e:
            logger.error(f"Cleanup failed: {e}")
            return 0
    
    async def list_backups(self) -> List[Dict[str, Any]]:
        """List all available backups"""
        backups = []
        
        try:
            for backup in sorted(self.backup_dir.iterdir(), reverse=True):
                if backup.is_dir() and backup.name.startswith("backup_"):
                    # Get backup info
                    timestamp_str = backup.name.replace("backup_", "")
                    try:
                        backup_time = datetime.strptime(timestamp_str, "%Y%m%d_%H%M%S")
                        backup_size = sum(f.stat().st_size for f in backup.rglob('*') if f.is_file())
                        backup_size_mb = backup_size / (1024 * 1024)
                        
                        age_days = (datetime.utcnow() - backup_time).days
                        
                        backups.append({
                            "name": backup.name,
                            "path": str(backup),
                            "timestamp": backup_time.isoformat(),
                            "age_days": age_days,
                            "size_mb": round(backup_size_mb, 2)
                        })
                    except ValueError:
                        pass
            
            return backups
        except Exception as e:
            logger.error(f"Failed to list backups: {e}")
            return []


# Global backup service instance
backup_service = BackupService()

