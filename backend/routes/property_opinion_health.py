"""
Property Opinion Health Check Endpoint
Monitors the frozen module without modifying it
"""
import logging
from fastapi import APIRouter
from modules.property_opinion_interface import health_check, get_module_info, get_template_info

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/property-opinion", tags=["Property Opinion Health"])


@router.get("/health")
async def property_opinion_health():
    """
    Health check endpoint for Property Opinion module.
    Returns status, version, and operational metrics.
    
    This endpoint should be called after deployments to verify
    the frozen module is still functioning correctly.
    """
    health_status = await health_check()
    module_info = get_module_info()
    
    return {
        **health_status,
        **module_info,
        "endpoint": "/api/property-opinion/health"
    }


@router.get("/info")
async def property_opinion_info():
    """
    Get information about the Property Opinion module.
    Template structure, formatting rules, etc.
    """
    return {
        "module_info": get_module_info(),
        "template_info": get_template_info()
    }


@router.get("/version")
async def property_opinion_version():
    """Quick version check"""
    info = get_module_info()
    return {
        "version": info["version"],
        "status": info["status"],
        "frozen": info["frozen"]
    }


