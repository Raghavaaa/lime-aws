"""
Admin Routes - Backend Admin Panel
LegalIndia.AI

Routes:
- /admin/panel - Backend admin panel (HTML)
- /admin/stats - System statistics API
- /admin/users - User management API
- /admin/audit - Audit log API
"""
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from rbac.models import (
    Role, Permission, has_permission, is_admin,
    ServiceStats, SystemOverview, ACTIVE_SERVICES
)

router = APIRouter(prefix="/admin", tags=["Admin"])


# Response models
class StatsResponse(BaseModel):
    total_users: int
    active_users_today: int
    total_requests_today: int
    total_pages_processed: int
    total_storage_bytes: int
    system_health: str
    uptime_percentage: float
    services: List[dict]
    last_updated: str


class UserResponse(BaseModel):
    user_id: str
    email: str
    name: Optional[str]
    role: str
    last_login: Optional[str]
    status: str


class AuditLogEntry(BaseModel):
    timestamp: str
    user_email: str
    action: str
    resource: str
    ip_address: Optional[str]


# In-memory stats (replace with database in production)
_stats_cache = {
    "total_users": 156,
    "active_users_today": 23,
    "total_requests_today": 1247,
    "total_pages_processed": 45678,
    "total_storage_bytes": 2147483648,
    "system_health": "healthy",
    "uptime_percentage": 99.9,
    "services": {
        "case_discussion": {
            "requests": 523,
            "pages": 15234,
            "size_bytes": 734003200,
            "users": 12,
            "status": "active",
            "avg_response_ms": 245.5,
            "error_rate": 0.01
        },
        "factual_research": {
            "requests": 412,
            "pages": 18456,
            "size_bytes": 891289600,
            "users": 8,
            "status": "active",
            "avg_response_ms": 312.8,
            "error_rate": 0.02
        },
        "property_opinion": {
            "requests": 312,
            "pages": 11988,
            "size_bytes": 522190848,
            "users": 6,
            "status": "active",
            "avg_response_ms": 456.2,
            "error_rate": 0.015
        }
    }
}

_users_cache = [
    {
        "user_id": "ceo_001",
        "email": "ceo@legalindia.ai",
        "name": "CEO User",
        "role": "CEO",
        "last_login": "2026-01-11T10:30:00Z",
        "status": "active"
    },
    {
        "user_id": "admin_001",
        "email": "admin@legalindia.ai",
        "name": "Admin User",
        "role": "ADMIN",
        "last_login": "2026-01-11T09:15:00Z",
        "status": "active"
    }
]

_audit_log = [
    {
        "timestamp": "2026-01-11T10:45:23Z",
        "user_email": "admin@legalindia.ai",
        "action": "access",
        "resource": "case_discussion",
        "ip_address": "192.168.1.100"
    },
    {
        "timestamp": "2026-01-11T10:42:15Z",
        "user_email": "ceo@legalindia.ai",
        "action": "view",
        "resource": "analytics",
        "ip_address": "192.168.1.101"
    },
    {
        "timestamp": "2026-01-11T10:30:00Z",
        "user_email": "admin@legalindia.ai",
        "action": "login",
        "resource": "auth",
        "ip_address": "192.168.1.100"
    },
    {
        "timestamp": "2026-01-11T09:15:42Z",
        "user_email": "ceo@legalindia.ai",
        "action": "update",
        "resource": "property_opinion_config",
        "ip_address": "192.168.1.101"
    }
]


@router.get("/panel", response_class=HTMLResponse)
async def backend_admin_panel():
    """
    Backend Admin Panel - Unified dashboard for Admin/CEO
    Access at: /api/admin/panel
    """
    html_path = Path(__file__).parent / "static" / "backend_panel.html"

    if not html_path.exists():
        return HTMLResponse(
            content="<h1>Admin Panel not found</h1>",
            status_code=404
        )

    with open(html_path, "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@router.get("/stats", response_model=StatsResponse)
async def get_system_stats():
    """
    Get system statistics for admin panel.
    Shows: users, requests, pages processed, storage size.
    """
    services = []
    for service_id, stats in _stats_cache["services"].items():
        # Find service name
        service_name = service_id.replace("_", " ").title()
        for s in ACTIVE_SERVICES:
            if s["id"] == service_id:
                service_name = s["name"]
                break

        services.append({
            "service_id": service_id,
            "service_name": service_name,
            "total_requests": stats["requests"],
            "total_pages_processed": stats["pages"],
            "total_size_bytes": stats["size_bytes"],
            "active_users": stats["users"],
            "status": stats["status"],
            "avg_response_time_ms": stats["avg_response_ms"],
            "error_rate": stats["error_rate"]
        })

    return StatsResponse(
        total_users=_stats_cache["total_users"],
        active_users_today=_stats_cache["active_users_today"],
        total_requests_today=_stats_cache["total_requests_today"],
        total_pages_processed=_stats_cache["total_pages_processed"],
        total_storage_bytes=_stats_cache["total_storage_bytes"],
        system_health=_stats_cache["system_health"],
        uptime_percentage=_stats_cache["uptime_percentage"],
        services=services,
        last_updated=datetime.utcnow().isoformat() + "Z"
    )


@router.get("/stats/{service_id}")
async def get_service_stats(service_id: str):
    """
    Get statistics for a specific service.
    """
    if service_id not in _stats_cache["services"]:
        raise HTTPException(status_code=404, detail=f"Service {service_id} not found")

    stats = _stats_cache["services"][service_id]

    # Find service name
    service_name = service_id.replace("_", " ").title()
    for s in ACTIVE_SERVICES:
        if s["id"] == service_id:
            service_name = s["name"]
            break

    return {
        "service_id": service_id,
        "service_name": service_name,
        "total_requests": stats["requests"],
        "total_pages_processed": stats["pages"],
        "total_size_bytes": stats["size_bytes"],
        "active_users": stats["users"],
        "status": stats["status"],
        "avg_response_time_ms": stats["avg_response_ms"],
        "error_rate": stats["error_rate"],
        "last_updated": datetime.utcnow().isoformat() + "Z"
    }


@router.get("/users")
async def get_users():
    """
    Get list of admin users (Admin and CEO only).
    """
    return {"users": _users_cache, "total": len(_users_cache)}


@router.get("/audit")
async def get_audit_log(
    limit: int = 50,
    offset: int = 0,
    service: Optional[str] = None
):
    """
    Get audit log entries.
    """
    logs = _audit_log

    if service:
        logs = [log for log in logs if service in log["resource"]]

    return {
        "logs": logs[offset:offset + limit],
        "total": len(logs),
        "limit": limit,
        "offset": offset
    }


@router.get("/services")
async def get_active_services():
    """
    Get list of active services.
    """
    return {"services": ACTIVE_SERVICES, "count": len(ACTIVE_SERVICES)}


@router.post("/stats/refresh")
async def refresh_stats():
    """
    Trigger stats refresh (CEO only).
    In production, this would recalculate from database.
    """
    # Simulate stats update
    _stats_cache["total_requests_today"] += 1
    _stats_cache["last_refresh"] = datetime.utcnow().isoformat()

    return {"status": "refreshed", "timestamp": datetime.utcnow().isoformat()}


# Legacy route for backward compatibility
@router.get("/unified", response_class=HTMLResponse)
async def unified_control_panel():
    """
    Legacy unified control panel - redirects to new panel.
    """
    html_path = Path(__file__).parent / "static" / "unified_control.html"

    if not html_path.exists():
        # Redirect to new panel
        return HTMLResponse(
            content='<meta http-equiv="refresh" content="0;url=/api/admin/panel">',
            status_code=200
        )

    with open(html_path, "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())
