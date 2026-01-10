"""
Admin Workspace Monitoring Dashboard
View and manage all client workspaces
Version: 1.0
Date: November 8, 2025
"""

import logging
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import FileResponse

from auth.clerk import verify_clerk_token  # TODO: Add admin verification
from services.client_workspace_manager import get_workspace_manager

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/workspaces", tags=["Admin - Workspace Monitor"])


@router.get("/overview")
async def get_workspaces_overview(
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Get overview of all client workspaces
    
    Returns:
        {
            "total_workspaces": int,
            "total_storage": int (bytes),
            "workspaces": [...]
        }
    """
    workspace_mgr = get_workspace_manager()
    
    try:
        all_workspaces = workspace_mgr.list_all_workspaces()
        
        total_storage = 0
        for workspace in all_workspaces:
            stats = workspace_mgr.get_workspace_stats(
                workspace["client_id"], 
                workspace["client_name"]
            )
            workspace["stats"] = stats
            total_storage += stats.get("total_size", 0)
        
        return {
            "total_workspaces": len(all_workspaces),
            "total_storage": total_storage,
            "total_storage_mb": round(total_storage / (1024 * 1024), 2),
            "workspaces": all_workspaces
        }
        
    except Exception as e:
        logger.error(f"Failed to get workspaces overview: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/workspace/{client_id}/details")
async def get_workspace_details(
    client_id: str,
    client_name: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Get detailed information about a specific workspace
    
    Returns complete config, stats, and file listings
    """
    workspace_mgr = get_workspace_manager()
    
    try:
        config = workspace_mgr.get_config(client_id, client_name)
        stats = workspace_mgr.get_workspace_stats(client_id, client_name)
        status = workspace_mgr.check_workspace_status(client_id, client_name)
        history = workspace_mgr.get_opinion_history(client_id, client_name)
        
        # Get file listings
        workspace_path = workspace_mgr.get_client_workspace_path(client_id, client_name)
        
        documents = []
        if (workspace_path / "Documents").exists():
            documents = [f.name for f in (workspace_path / "Documents").iterdir() if f.is_file()]
        
        additions = []
        if (workspace_path / "Additions").exists():
            additions = [f.name for f in (workspace_path / "Additions").iterdir() if f.is_file()]
        
        opinions = []
        if (workspace_path / "Opinions").exists():
            opinions = [f.name for f in (workspace_path / "Opinions").iterdir() if f.is_file()]
        
        return {
            "client_id": client_id,
            "client_name": client_name,
            "workspace_path": str(workspace_path),
            "config": config,
            "stats": stats,
            "status": status,
            "history": history,
            "files": {
                "documents": documents,
                "additions": additions,
                "opinions": opinions,
                "ocr_files": stats.get("ocr_files", 0)
            }
        }
        
    except Exception as e:
        logger.error(f"Failed to get workspace details for {client_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/workspace/{client_id}/config")
async def view_workspace_config(
    client_id: str,
    client_name: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    View .config file contents (read-only)
    """
    workspace_mgr = get_workspace_manager()
    
    try:
        config = workspace_mgr.get_config(client_id, client_name)
        
        return {
            "client_id": client_id,
            "config": config,
            "readable_status": {
                "has_uploads": config.get("status", {}).get("uploaded", False),
                "ocr_complete": config.get("status", {}).get("ocr_done", False),
                "opinion_generated": config.get("status", {}).get("opinion_done", False),
                "additions_pending": config.get("status", {}).get("additions_pending", False)
            }
        }
        
    except Exception as e:
        logger.error(f"Failed to view config for {client_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/workspace/{client_id}/logs")
async def view_workspace_logs(
    client_id: str,
    client_name: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    View meta logs from /Meta/ folder
    """
    workspace_mgr = get_workspace_manager()
    
    try:
        workspace_path = workspace_mgr.get_client_workspace_path(client_id, client_name)
        meta_dir = workspace_path / "Meta"
        
        logs = []
        
        if meta_dir.exists():
            for log_file in meta_dir.glob("*.log"):
                try:
                    with open(log_file, 'r') as f:
                        content = f.read()
                    logs.append({
                        "filename": log_file.name,
                        "content": content,
                        "size": log_file.stat().st_size
                    })
                except Exception as e:
                    logger.error(f"Failed to read log {log_file}: {e}")
        
        return {
            "client_id": client_id,
            "logs": logs,
            "log_count": len(logs)
        }
        
    except Exception as e:
        logger.error(f"Failed to view logs for {client_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/workspace/{client_id}/repair")
async def repair_workspace(
    client_id: str,
    client_name: str,
    lawyer_id: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Repair/recreate missing folders in workspace
    Auto-recovery feature
    """
    workspace_mgr = get_workspace_manager()
    
    try:
        # Ensure workspace exists (will auto-create missing parts)
        workspace_path = workspace_mgr.ensure_workspace_exists(
            client_id, client_name, lawyer_id
        )
        
        # Check status after repair
        status = workspace_mgr.check_workspace_status(client_id, client_name)
        
        return {
            "client_id": client_id,
            "workspace_path": str(workspace_path),
            "repaired": True,
            "status": status
        }
        
    except Exception as e:
        logger.error(f"Failed to repair workspace for {client_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/export-audit-log")
async def export_audit_log(
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Export complete audit log of all workspaces
    For backup and compliance
    """
    workspace_mgr = get_workspace_manager()
    
    try:
        all_workspaces = workspace_mgr.list_all_workspaces()
        
        audit_data = []
        
        for workspace in all_workspaces:
            client_id = workspace["client_id"]
            client_name = workspace["client_name"]
            
            config = workspace_mgr.get_config(client_id, client_name)
            stats = workspace_mgr.get_workspace_stats(client_id, client_name)
            
            audit_data.append({
                "client_id": client_id,
                "client_name": client_name,
                "lawyer_id": workspace["lawyer_id"],
                "created_at": workspace["created_at"],
                "last_updated": workspace["last_updated"],
                "status": workspace["status"],
                "stats": stats,
                "file_mappings": config.get("file_mappings", {}),
                "opinion_versions": config.get("opinion_versions", 0),
                "validations": config.get("validations", {})
            })
        
        # Save to JSON file
        import json
        from datetime import datetime
        
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        filename = f"workspace_audit_{timestamp}.json"
        filepath = f"/tmp/{filename}"
        
        with open(filepath, 'w') as f:
            json.dump(audit_data, f, indent=2)
        
        return FileResponse(
            filepath,
            media_type="application/json",
            filename=filename
        )
        
    except Exception as e:
        logger.error(f"Failed to export audit log: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/storage-report")
async def get_storage_report(
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Get storage usage report grouped by client
    """
    workspace_mgr = get_workspace_manager()
    
    try:
        all_workspaces = workspace_mgr.list_all_workspaces()
        
        storage_by_client = []
        total_storage = 0
        
        for workspace in all_workspaces:
            stats = workspace_mgr.get_workspace_stats(
                workspace["client_id"],
                workspace["client_name"]
            )
            
            size = stats.get("total_size", 0)
            total_storage += size
            
            storage_by_client.append({
                "client_id": workspace["client_id"],
                "client_name": workspace["client_name"],
                "storage_bytes": size,
                "storage_mb": round(size / (1024 * 1024), 2),
                "file_count": stats.get("file_count", 0),
                "documents": stats.get("documents", 0),
                "opinions": stats.get("opinions", 0)
            })
        
        # Sort by storage size
        storage_by_client.sort(key=lambda x: x["storage_bytes"], reverse=True)
        
        return {
            "total_storage_bytes": total_storage,
            "total_storage_mb": round(total_storage / (1024 * 1024), 2),
            "total_storage_gb": round(total_storage / (1024 * 1024 * 1024), 3),
            "total_clients": len(storage_by_client),
            "storage_by_client": storage_by_client
        }
        
    except Exception as e:
        logger.error(f"Failed to generate storage report: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/activity-timeline")
async def get_activity_timeline(
    limit: int = 50,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Get recent activity across all workspaces
    Shows latest uploads, opinions, validations
    """
    workspace_mgr = get_workspace_manager()
    
    try:
        all_workspaces = workspace_mgr.list_all_workspaces()
        
        # Sort by last_updated
        all_workspaces.sort(
            key=lambda x: x.get("last_updated", ""), 
            reverse=True
        )
        
        return {
            "recent_activity": all_workspaces[:limit],
            "total_workspaces": len(all_workspaces)
        }
        
    except Exception as e:
        logger.error(f"Failed to get activity timeline: {e}")
        raise HTTPException(status_code=500, detail=str(e))



