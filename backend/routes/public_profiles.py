"""
Public Lawyer Profile Routes - No authentication required
"""
import sys
import logging
from pathlib import Path
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel

# Add parent directory to path
PARENT_DIR = Path(__file__).resolve().parents[1]
if str(PARENT_DIR) not in sys.path:
    sys.path.insert(0, str(PARENT_DIR))

from crm.database import (
    get_public_lawyer_profile,
    search_public_lawyers,
    increment_profile_views
)

router = APIRouter(prefix="/public", tags=["Public Profiles"])
logger = logging.getLogger(__name__)


class PublicLawyerProfile(BaseModel):
    """Public lawyer profile response model."""
    slug: str
    full_name: str
    photo_url: Optional[str] = None
    designation: str = "Advocate"
    bar_council_number: Optional[str] = None
    law_firm: Optional[str] = None
    bio: Optional[str] = None
    practice_areas: List[str] = []
    expertise: List[str] = []
    courts: List[str] = []
    languages: List[str] = []
    years_of_experience: Optional[int] = None
    address: dict = {}
    phone: Optional[str] = None
    email: Optional[str] = None
    verified: bool = False
    views: int = 0


class LawyerSearchResult(BaseModel):
    """Lawyer search result model."""
    slug: str
    full_name: str
    photo_url: Optional[str] = None
    designation: str = "Advocate"
    law_firm: Optional[str] = None
    bio: Optional[str] = None
    practice_areas: List[str] = []
    city: Optional[str] = None
    state: Optional[str] = None


@router.get("/lawyer/{slug}", response_model=PublicLawyerProfile)
async def get_lawyer_profile(slug: str, background_tasks: BackgroundTasks):
    """
    Get public lawyer profile by slug.
    No authentication required.
    Returns 404 if profile is not public or doesn't exist.
    """
    logger.info(f"Fetching public profile for slug: {slug}")
    try:
        profile_data = await get_public_lawyer_profile(slug, increment_views=False)
        logger.info(f"Profile fetched: {profile_data is not None}")
        
        if not profile_data:
            logger.warning(f"Profile not found or not public for slug: {slug}")
            raise HTTPException(
                status_code=404,
                detail="Lawyer profile not found or not publicly available"
            )
        
        # Increment views in background (non-blocking)
        lawyer_id = profile_data.pop("_id", None)  # Remove _id from response
        if lawyer_id:
            background_tasks.add_task(increment_profile_views, lawyer_id)
        
        logger.info(f"Returning profile for {slug}")
        return PublicLawyerProfile(**profile_data)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching lawyer profile {slug}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/lawyers/search", response_model=List[LawyerSearchResult])
async def search_lawyers(
    city: Optional[str] = Query(None, description="Filter by city"),
    state: Optional[str] = Query(None, description="Filter by state"),
    practice_area: Optional[str] = Query(None, description="Filter by practice area"),
    limit: int = Query(20, ge=1, le=100, description="Number of results"),
    offset: int = Query(0, ge=0, description="Pagination offset")
):
    """
    Search public lawyer profiles.
    No authentication required.
    """
    try:
        results = await search_public_lawyers(
            city=city,
            state=state,
            practice_area=practice_area,
            limit=limit,
            offset=offset
        )
        
        return [LawyerSearchResult(**result) for result in results]
    except Exception as e:
        logger.error(f"Error searching lawyers: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error")

