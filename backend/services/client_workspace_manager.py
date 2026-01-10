"""
Client Workspace Manager
Manages isolated folder structure for each client
Version: 1.0
Date: November 8, 2025

Structure:
workspace/
  {client_id}_{client_name}/
    Documents/       # User uploads
    OCR/            # OCR output (hidden from UI)
    Opinions/       # Generated opinions (v1, v2, etc.)
    Additions/      # Additional documents
    Meta/           # Internal logs
    .config         # Hidden config file
"""

import os
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, List, Any
import shutil

logger = logging.getLogger(__name__)


class ClientWorkspaceManager:
    """Manages client-isolated folder structures"""
    
    def __init__(self, base_workspace_dir: str = "./workspace"):
        self.base_dir = Path(base_workspace_dir)
        self.base_dir.mkdir(exist_ok=True)
        logger.info(f"ClientWorkspaceManager initialized at {self.base_dir}")
    
    def _sanitize_name(self, name: str) -> str:
        """Sanitize client name for folder usage"""
        return "".join(c if c.isalnum() or c in (' ', '_', '-') else '_' for c in name)
    
    def get_client_folder_name(self, client_id: str, client_name: str) -> str:
        """Generate client folder name: {client_id}_{client_name}"""
        sanitized_name = self._sanitize_name(client_name)
        return f"{client_id}_{sanitized_name}"
    
    def get_client_workspace_path(self, client_id: str, client_name: str) -> Path:
        """Get full path to client workspace"""
        folder_name = self.get_client_folder_name(client_id, client_name)
        return self.base_dir / folder_name
    
    def create_client_workspace(self, client_id: str, client_name: str, 
                               lawyer_id: str) -> Dict[str, Any]:
        """
        Create complete client workspace with all subdirectories
        
        Returns:
            {
                "workspace_path": str,
                "folders": {
                    "documents": str,
                    "ocr": str,
                    "opinions": str,
                    "additions": str,
                    "meta": str
                },
                "config_created": bool
            }
        """
        workspace_path = self.get_client_workspace_path(client_id, client_name)
        
        try:
            # Create main workspace
            workspace_path.mkdir(parents=True, exist_ok=True)
            
            # Create subdirectories
            subdirs = {
                "documents": workspace_path / "Documents",
                "ocr": workspace_path / "OCR",
                "opinions": workspace_path / "Opinions",
                "additions": workspace_path / "Additions",
                "meta": workspace_path / "Meta"
            }
            
            for subdir in subdirs.values():
                subdir.mkdir(exist_ok=True)
            
            # Create .config file
            config_path = workspace_path / ".config"
            config_data = {
                "client_id": client_id,
                "client_name": client_name,
                "lawyer_id": lawyer_id,
                "created_at": datetime.utcnow().isoformat(),
                "last_updated": datetime.utcnow().isoformat(),
                "status": {
                    "uploaded": False,
                    "ocr_done": False,
                    "opinion_done": False,
                    "additions_pending": False
                },
                "ai_chain_used": "property_opinion",
                "file_mappings": {},
                "opinion_versions": 0
            }
            
            with open(config_path, 'w') as f:
                json.dump(config_data, f, indent=2)
            
            logger.info(f"Created workspace for client {client_id}: {workspace_path}")
            
            return {
                "workspace_path": str(workspace_path),
                "folders": {k: str(v) for k, v in subdirs.items()},
                "config_created": True
            }
            
        except Exception as e:
            logger.error(f"Failed to create workspace for client {client_id}: {e}")
            raise
    
    def ensure_workspace_exists(self, client_id: str, client_name: str, 
                               lawyer_id: str) -> Path:
        """Ensure workspace exists, create if missing (auto-recovery)"""
        workspace_path = self.get_client_workspace_path(client_id, client_name)
        
        if not workspace_path.exists():
            logger.warning(f"Workspace missing for {client_id}, auto-creating...")
            self.create_client_workspace(client_id, client_name, lawyer_id)
        
        # Verify all subdirectories exist (recovery mode)
        required_subdirs = ["Documents", "OCR", "Opinions", "Additions", "Meta"]
        for subdir in required_subdirs:
            subdir_path = workspace_path / subdir
            if not subdir_path.exists():
                logger.warning(f"Missing subdir {subdir}, recreating...")
                subdir_path.mkdir(exist_ok=True)
        
        return workspace_path
    
    def get_config(self, client_id: str, client_name: str) -> Dict[str, Any]:
        """Read client .config file"""
        workspace_path = self.get_client_workspace_path(client_id, client_name)
        config_path = workspace_path / ".config"
        
        if not config_path.exists():
            logger.warning(f"Config missing for {client_id}, returning defaults")
            return {
                "client_id": client_id,
                "status": {
                    "uploaded": False,
                    "ocr_done": False,
                    "opinion_done": False,
                    "additions_pending": False
                }
            }
        
        try:
            with open(config_path, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to read config for {client_id}: {e}")
            return {}
    
    def update_config(self, client_id: str, client_name: str, 
                     updates: Dict[str, Any]) -> bool:
        """Update client .config file"""
        workspace_path = self.get_client_workspace_path(client_id, client_name)
        config_path = workspace_path / ".config"
        
        try:
            # Read existing config
            if config_path.exists():
                with open(config_path, 'r') as f:
                    config = json.load(f)
            else:
                config = {
                    "client_id": client_id,
                    "client_name": client_name
                }
            
            # Update fields
            config.update(updates)
            config["last_updated"] = datetime.utcnow().isoformat()
            
            # Write back
            with open(config_path, 'w') as f:
                json.dump(config, f, indent=2)
            
            logger.info(f"Updated config for {client_id}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to update config for {client_id}: {e}")
            return False
    
    def save_document(self, client_id: str, client_name: str, 
                     file_path: str, filename: str, 
                     is_addition: bool = False) -> str:
        """
        Save document to client workspace
        
        Args:
            is_addition: If True, save to Additions/, else Documents/
        
        Returns:
            Relative path within workspace
        """
        workspace_path = self.get_client_workspace_path(client_id, client_name)
        
        target_dir = workspace_path / ("Additions" if is_addition else "Documents")
        target_path = target_dir / filename
        
        # Copy file
        shutil.copy2(file_path, target_path)
        
        # Update config
        config = self.get_config(client_id, client_name)
        if "file_mappings" not in config:
            config["file_mappings"] = {}
        
        config["file_mappings"][filename] = {
            "saved_at": datetime.utcnow().isoformat(),
            "is_addition": is_addition,
            "path": str(target_path.relative_to(workspace_path))
        }
        config["status"]["uploaded"] = True
        
        if is_addition:
            config["status"]["additions_pending"] = True
        
        self.update_config(client_id, client_name, config)
        
        logger.info(f"Saved document {filename} for client {client_id}")
        return str(target_path)
    
    def save_ocr_output(self, client_id: str, client_name: str, 
                       original_filename: str, ocr_text: str) -> str:
        """Save OCR output to OCR folder"""
        workspace_path = self.get_client_workspace_path(client_id, client_name)
        ocr_dir = workspace_path / "OCR"
        
        # Create OCR filename
        base_name = Path(original_filename).stem
        ocr_filename = f"{base_name}_ocr.txt"
        ocr_path = ocr_dir / ocr_filename
        
        # Save OCR text
        with open(ocr_path, 'w', encoding='utf-8') as f:
            f.write(ocr_text)
        
        # Update config
        config = self.get_config(client_id, client_name)
        if "ocr_mappings" not in config:
            config["ocr_mappings"] = {}
        
        config["ocr_mappings"][original_filename] = {
            "ocr_file": ocr_filename,
            "ocr_path": str(ocr_path.relative_to(workspace_path)),
            "processed_at": datetime.utcnow().isoformat(),
            "char_count": len(ocr_text)
        }
        config["status"]["ocr_done"] = True
        
        self.update_config(client_id, client_name, config)
        
        logger.info(f"Saved OCR output for {original_filename} in client {client_id}")
        return str(ocr_path)
    
    def get_all_ocr_texts(self, client_id: str, client_name: str) -> Dict[str, str]:
        """
        Get all OCR texts for a client (for merged opinion generation)
        
        Returns:
            {filename: ocr_text}
        """
        workspace_path = self.get_client_workspace_path(client_id, client_name)
        ocr_dir = workspace_path / "OCR"
        
        ocr_texts = {}
        
        if not ocr_dir.exists():
            logger.warning(f"OCR directory missing for client {client_id}")
            return ocr_texts
        
        for ocr_file in ocr_dir.glob("*_ocr.txt"):
            try:
                with open(ocr_file, 'r', encoding='utf-8') as f:
                    ocr_texts[ocr_file.stem] = f.read()
            except Exception as e:
                logger.error(f"Failed to read OCR file {ocr_file}: {e}")
        
        return ocr_texts
    
    def save_opinion(self, client_id: str, client_name: str, 
                    opinion_content: str, version: Optional[int] = None) -> Dict[str, Any]:
        """
        Save opinion to Opinions folder with versioning
        
        Returns:
            {
                "version": int,
                "filename": str,
                "path": str
            }
        """
        workspace_path = self.get_client_workspace_path(client_id, client_name)
        opinions_dir = workspace_path / "Opinions"
        
        # Get current version
        config = self.get_config(client_id, client_name)
        if version is None:
            version = config.get("opinion_versions", 0) + 1
        
        # Create filename
        opinion_filename = f"property_opinion_v{version}.txt"
        opinion_path = opinions_dir / opinion_filename
        
        # Save opinion
        with open(opinion_path, 'w', encoding='utf-8') as f:
            f.write(opinion_content)
        
        # Update config
        config["opinion_versions"] = version
        config["status"]["opinion_done"] = True
        config["status"]["additions_pending"] = False
        
        if "opinion_history" not in config:
            config["opinion_history"] = []
        
        config["opinion_history"].append({
            "version": version,
            "filename": opinion_filename,
            "created_at": datetime.utcnow().isoformat(),
            "char_count": len(opinion_content)
        })
        
        self.update_config(client_id, client_name, config)
        
        logger.info(f"Saved opinion v{version} for client {client_id}")
        
        return {
            "version": version,
            "filename": opinion_filename,
            "path": str(opinion_path)
        }
    
    def get_opinion_history(self, client_id: str, client_name: str) -> List[Dict[str, Any]]:
        """Get all opinion versions for a client"""
        config = self.get_config(client_id, client_name)
        return config.get("opinion_history", [])
    
    def get_opinion(self, client_id: str, client_name: str, 
                   version: Optional[int] = None) -> Optional[str]:
        """
        Get opinion content by version
        If version is None, returns latest
        """
        workspace_path = self.get_client_workspace_path(client_id, client_name)
        opinions_dir = workspace_path / "Opinions"
        
        if version is None:
            # Get latest version
            config = self.get_config(client_id, client_name)
            version = config.get("opinion_versions", 1)
        
        opinion_filename = f"property_opinion_v{version}.txt"
        opinion_path = opinions_dir / opinion_filename
        
        if not opinion_path.exists():
            logger.warning(f"Opinion v{version} not found for client {client_id}")
            return None
        
        try:
            with open(opinion_path, 'r', encoding='utf-8') as f:
                return f.read()
        except Exception as e:
            logger.error(f"Failed to read opinion v{version} for client {client_id}: {e}")
            return None
    
    def check_workspace_status(self, client_id: str, client_name: str) -> Dict[str, Any]:
        """
        Check workspace completeness and return status
        
        Returns:
            {
                "complete": bool,
                "missing": List[str],
                "warnings": List[str],
                "status": Dict
            }
        """
        workspace_path = self.get_client_workspace_path(client_id, client_name)
        
        if not workspace_path.exists():
            return {
                "complete": False,
                "missing": ["workspace"],
                "warnings": ["Workspace does not exist"],
                "status": {}
            }
        
        config = self.get_config(client_id, client_name)
        status = config.get("status", {})
        
        missing = []
        warnings = []
        
        # Check subdirectories
        required_subdirs = ["Documents", "OCR", "Opinions", "Additions", "Meta"]
        for subdir in required_subdirs:
            if not (workspace_path / subdir).exists():
                missing.append(subdir)
        
        # Check status flags
        if not status.get("uploaded", False):
            warnings.append("No documents uploaded")
        
        if status.get("uploaded") and not status.get("ocr_done"):
            warnings.append("OCR processing incomplete")
        
        if status.get("ocr_done") and not status.get("opinion_done"):
            warnings.append("Opinion not generated")
        
        return {
            "complete": len(missing) == 0 and len(warnings) == 0,
            "missing": missing,
            "warnings": warnings,
            "status": status
        }
    
    def get_workspace_stats(self, client_id: str, client_name: str) -> Dict[str, Any]:
        """Get workspace statistics"""
        workspace_path = self.get_client_workspace_path(client_id, client_name)
        
        if not workspace_path.exists():
            return {
                "exists": False,
                "total_size": 0,
                "file_count": 0
            }
        
        total_size = 0
        file_count = 0
        
        for file_path in workspace_path.rglob("*"):
            if file_path.is_file() and not file_path.name.startswith('.'):
                total_size += file_path.stat().st_size
                file_count += 1
        
        config = self.get_config(client_id, client_name)
        
        return {
            "exists": True,
            "total_size": total_size,
            "file_count": file_count,
            "documents": len(list((workspace_path / "Documents").glob("*"))),
            "ocr_files": len(list((workspace_path / "OCR").glob("*"))),
            "opinions": len(list((workspace_path / "Opinions").glob("*"))),
            "additions": len(list((workspace_path / "Additions").glob("*"))),
            "opinion_versions": config.get("opinion_versions", 0),
            "created_at": config.get("created_at"),
            "last_updated": config.get("last_updated")
        }
    
    def list_all_workspaces(self) -> List[Dict[str, Any]]:
        """List all client workspaces (for admin dashboard)"""
        workspaces = []
        
        for workspace_dir in self.base_dir.iterdir():
            if workspace_dir.is_dir() and not workspace_dir.name.startswith('.'):
                config_path = workspace_dir / ".config"
                
                if config_path.exists():
                    try:
                        with open(config_path, 'r') as f:
                            config = json.load(f)
                        
                        workspaces.append({
                            "folder_name": workspace_dir.name,
                            "client_id": config.get("client_id"),
                            "client_name": config.get("client_name"),
                            "lawyer_id": config.get("lawyer_id"),
                            "created_at": config.get("created_at"),
                            "last_updated": config.get("last_updated"),
                            "status": config.get("status", {})
                        })
                    except Exception as e:
                        logger.error(f"Failed to read config for {workspace_dir.name}: {e}")
        
        return sorted(workspaces, key=lambda x: x.get("last_updated", ""), reverse=True)


# Singleton instance
_workspace_manager = None

def get_workspace_manager() -> ClientWorkspaceManager:
    """Get singleton instance of ClientWorkspaceManager"""
    global _workspace_manager
    if _workspace_manager is None:
        _workspace_manager = ClientWorkspaceManager()
    return _workspace_manager



