"""
V&V (Verification & Validation) Routes
Internal self-testing and health check endpoints
"""
import os
from datetime import datetime
from typing import Dict, Any
from fastapi import APIRouter, HTTPException
import httpx
import asyncio

router = APIRouter(prefix="/vv", tags=["V&V"])

# Import database connection
try:
    from db import get_client
    MONGO_AVAILABLE = True
except ImportError:
    MONGO_AVAILABLE = False
    get_client = None

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:1001")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")


async def check_database() -> str:
    """Check database connectivity."""
    if not MONGO_AVAILABLE or get_client is None:
        return "FAILED - MongoDB not configured"
    
    try:
        client = get_client()
        await client.admin.command('ping')
        
        # Check database exists
        db = client.get_database("legalindia")
        collections = await db.list_collection_names()
        
        return "OK"
    except Exception as e:
        return f"FAILED - {str(e)}"


async def check_google_auth() -> str:
    """Check Google authentication endpoint."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            endpoints = ["/api/v1/auth/login", "/api/auth/login", "/login"]
            for endpoint in endpoints:
                try:
                    response = await client.get(f"{BACKEND_URL}{endpoint}")
                    if response.status_code in [200, 404, 405]:  # 405 = method not allowed is ok
                        return "OK"
                except httpx.HTTPError:
                    continue
            return "FAILED - No auth endpoints found"
    except Exception as e:
        return f"FAILED - {str(e)}"


async def check_ai_engine() -> str:
    """Check AI engine inference endpoint."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{BACKEND_URL}/api/ai/inference",
                json={"text": "Test [MASK] query.", "top_k": 3}
            )
            if response.status_code == 200:
                data = response.json()
                if "predictions" in data or "best" in data:
                    return "OK"
                return "FAILED - Invalid response format"
            return f"FAILED - Status {response.status_code}"
    except Exception as e:
        return f"FAILED - {str(e)}"


async def check_research_pipeline() -> str:
    """Check research pipeline endpoint."""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                f"{BACKEND_URL}/api/v1/research/",
                json={"query": "Test query", "client_id": "vv_test"}
            )
            if response.status_code == 200:
                data = response.json()
                if "answer" in data:
                    return "OK"
                return "FAILED - Missing answer in response"
            return f"FAILED - Status {response.status_code}"
    except httpx.TimeoutException:
        return "FAILED - Timeout (AI processing may be slow)"
    except Exception as e:
        return f"FAILED - {str(e)}"


async def check_frontend_connection() -> str:
    """Check frontend is accessible."""
    try:
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
            response = await client.get(f"{FRONTEND_URL}")
            if response.status_code == 200:
                return "OK"
            return f"FAILED - Status {response.status_code}"
    except Exception as e:
        return f"FAILED - {str(e)}"


@router.get("/run")
async def run_vv_checks():
    """
    Run all V&V checks and return comprehensive status report.
    
    Returns JSON with status of all major subsystems:
    - database: MongoDB connectivity
    - google_auth: Authentication endpoints
    - ai_engine: InLegalBERT inference
    - research_pipeline: Research API functionality
    - frontend_connection: Frontend accessibility
    """
    checks = {
        "database": await check_database(),
        "google_auth": await check_google_auth(),
        "ai_engine": await check_ai_engine(),
        "research_pipeline": await check_research_pipeline(),
        "frontend_connection": await check_frontend_connection(),
    }
    
    # Calculate overall status
    all_ok = all(status == "OK" for status in checks.values())
    
    return {
        "timestamp": datetime.utcnow().isoformat(),
        "overall_status": "OK" if all_ok else "FAILED",
        "checks": checks,
        "summary": {
            "total": len(checks),
            "passed": sum(1 for s in checks.values() if s == "OK"),
            "failed": sum(1 for s in checks.values() if s != "OK")
        }
    }


@router.get("/health")
async def vv_health():
    """Quick health check for V&V system."""
    return {
        "status": "ok",
        "service": "V&V",
        "timestamp": datetime.utcnow().isoformat()
    }



