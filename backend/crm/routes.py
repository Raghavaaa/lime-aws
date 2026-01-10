"""
CRM Routes - Lawyer Profile Management
Authentication handled by Clerk
"""
import os
import io
import uuid
import logging
from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Depends, File, UploadFile, Query
from pydantic import BaseModel

from auth.clerk import verify_clerk_token
from crm.database import (
    get_or_create_lawyer,
    get_lawyer_by_clerk_id,
    update_lawyer_profile,
    update_public_profile,
    generate_slug,
    get_available_slug,
    check_slug_availability,
)
from crm.models import ProfileUpdate, PublicProfileUpdate

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/crm", tags=["CRM"])


# ============================================================================
# Response Models
# ============================================================================

class LawyerProfileResponse(BaseModel):
    clerk_user_id: str
    email: str
    full_name: str
    phone: Optional[str] = None
    bar_council_number: Optional[str] = None
    law_firm: Optional[str] = None
    profile_complete: bool
    is_active: bool
    created_at: Optional[datetime] = None


class SlugGenerateRequest(BaseModel):
    full_name: str
    city: str


# ============================================================================
# Profile Routes
# ============================================================================

@router.get("/me", response_model=LawyerProfileResponse)
async def get_current_lawyer_profile(
    current_user: dict = Depends(verify_clerk_token)
):
    """Get current lawyer's profile. Creates profile if first login."""
    clerk_user_id = current_user["clerk_user_id"]
    email = current_user.get("email", "")
    name = current_user.get("name", "")

    lawyer = await get_or_create_lawyer(clerk_user_id, email, name)

    if not lawyer:
        raise HTTPException(status_code=404, detail="Failed to get lawyer profile")

    profile_complete = bool(lawyer.get("full_name") and lawyer.get("phone"))

    return LawyerProfileResponse(
        clerk_user_id=clerk_user_id,
        email=lawyer.get("email", email),
        full_name=lawyer.get("full_name", ""),
        phone=lawyer.get("phone"),
        bar_council_number=lawyer.get("bar_council_number"),
        law_firm=lawyer.get("law_firm"),
        profile_complete=profile_complete,
        is_active=lawyer.get("is_active", True),
        created_at=lawyer.get("created_at")
    )


@router.post("/complete-profile", response_model=LawyerProfileResponse)
async def complete_lawyer_profile(
    profile_data: ProfileUpdate,
    current_user: dict = Depends(verify_clerk_token)
):
    """Complete lawyer profile with required information."""
    clerk_user_id = current_user["clerk_user_id"]

    updated_lawyer = await update_lawyer_profile(
        clerk_user_id=clerk_user_id,
        full_name=profile_data.full_name,
        phone=profile_data.phone,
        bar_council_number=profile_data.bar_council_number,
        law_firm=profile_data.law_firm
    )

    if not updated_lawyer:
        raise HTTPException(status_code=404, detail="Lawyer not found")

    profile_complete = bool(updated_lawyer.get("full_name") and updated_lawyer.get("phone"))

    return LawyerProfileResponse(
        clerk_user_id=clerk_user_id,
        email=updated_lawyer.get("email", ""),
        full_name=updated_lawyer.get("full_name", ""),
        phone=updated_lawyer.get("phone"),
        bar_council_number=updated_lawyer.get("bar_council_number"),
        law_firm=updated_lawyer.get("law_firm"),
        profile_complete=profile_complete,
        is_active=updated_lawyer.get("is_active", True),
        created_at=updated_lawyer.get("created_at")
    )


@router.post("/update_profile", response_model=LawyerProfileResponse)
async def update_lawyer_profile_endpoint(
    profile_data: ProfileUpdate,
    current_user: dict = Depends(verify_clerk_token)
):
    """Update lawyer profile information."""
    clerk_user_id = current_user["clerk_user_id"]

    updated_lawyer = await update_lawyer_profile(
        clerk_user_id=clerk_user_id,
        full_name=profile_data.full_name,
        phone=profile_data.phone,
        bar_council_number=profile_data.bar_council_number,
        law_firm=profile_data.law_firm
    )

    if not updated_lawyer:
        raise HTTPException(status_code=404, detail="Lawyer not found")

    profile_complete = bool(updated_lawyer.get("full_name") and updated_lawyer.get("phone"))

    return LawyerProfileResponse(
        clerk_user_id=clerk_user_id,
        email=updated_lawyer.get("email", ""),
        full_name=updated_lawyer.get("full_name", ""),
        phone=updated_lawyer.get("phone"),
        bar_council_number=updated_lawyer.get("bar_council_number"),
        law_firm=updated_lawyer.get("law_firm"),
        profile_complete=profile_complete,
        is_active=updated_lawyer.get("is_active", True),
        created_at=updated_lawyer.get("created_at")
    )


# ============================================================================
# Public Profile Routes
# ============================================================================

@router.get("/profile/public")
async def get_own_public_profile(
    current_user: dict = Depends(verify_clerk_token)
):
    """Get own public profile data (for editing)."""
    clerk_user_id = current_user["clerk_user_id"]
    lawyer = await get_lawyer_by_clerk_id(clerk_user_id)

    if not lawyer:
        raise HTTPException(status_code=404, detail="Lawyer not found")

    profile = lawyer.get("profile", {})

    return {
        "clerk_user_id": clerk_user_id,
        "public": profile.get("public", False),
        "slug": profile.get("slug"),
        "photo_url": profile.get("photo_url"),
        "bio": profile.get("bio"),
        "practice_areas": profile.get("practice_areas", []),
        "expertise": profile.get("expertise", []),
        "courts": profile.get("courts", []),
        "languages": profile.get("languages", []),
        "years_of_experience": profile.get("years_of_experience"),
        "designation": profile.get("designation", "Advocate"),
        "show_phone": profile.get("show_phone", True),
        "show_email": profile.get("show_email", False),
        "address": profile.get("address", {}),
        "google_maps_link": profile.get("google_maps_link"),
        "views": profile.get("views", 0),
        "profile_url": f"https://legalindia.ai/lawyer/{profile.get('slug')}" if profile.get("slug") else None
    }


@router.put("/profile/public")
async def update_own_public_profile(
    profile_data: PublicProfileUpdate,
    current_user: dict = Depends(verify_clerk_token)
):
    """Update own public profile."""
    clerk_user_id = current_user["clerk_user_id"]

    updated_lawyer = await update_public_profile(
        clerk_user_id=clerk_user_id,
        public=profile_data.public,
        slug=profile_data.slug,
        bio=profile_data.bio,
        practice_areas=profile_data.practice_areas,
        expertise=profile_data.expertise,
        courts=profile_data.courts,
        languages=profile_data.languages,
        years_of_experience=profile_data.years_of_experience,
        designation=profile_data.designation,
        show_phone=profile_data.show_phone,
        show_email=profile_data.show_email,
        address=profile_data.address,
        google_maps_link=profile_data.google_maps_link
    )

    if not updated_lawyer:
        raise HTTPException(status_code=404, detail="Lawyer not found")

    profile = updated_lawyer.get("profile", {})

    return {
        "success": True,
        "message": "Profile updated successfully",
        "profile_url": f"https://legalindia.ai/lawyer/{profile.get('slug')}" if profile.get("slug") else None
    }


@router.post("/profile/generate-slug")
async def generate_profile_slug(
    request: SlugGenerateRequest,
    current_user: dict = Depends(verify_clerk_token)
):
    """Generate available slug from name and city."""
    clerk_user_id = current_user["clerk_user_id"]

    base_slug = await generate_slug(request.full_name, request.city)
    available_slug = await get_available_slug(base_slug, exclude_clerk_id=clerk_user_id)

    return {"slug": available_slug, "available": True}


@router.post("/profile/check-slug")
async def check_slug(
    slug: str = Query(..., description="Slug to check"),
    current_user: dict = Depends(verify_clerk_token)
):
    """Check if slug is available."""
    clerk_user_id = current_user["clerk_user_id"]
    available = await check_slug_availability(slug, exclude_clerk_id=clerk_user_id)

    return {"slug": slug, "available": available}


@router.post("/profile/photo")
async def upload_profile_photo(
    file: UploadFile = File(...),
    current_user: dict = Depends(verify_clerk_token)
):
    """Upload profile photo."""
    from PIL import Image

    clerk_user_id = current_user["clerk_user_id"]

    if not file.content_type or file.content_type not in ["image/jpeg", "image/jpg", "image/png"]:
        raise HTTPException(status_code=400, detail="Only JPG and PNG images are allowed")

    file_content = await file.read()

    if len(file_content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File size exceeds 5MB limit")

    try:
        image = Image.open(io.BytesIO(file_content))
        if image.mode != "RGB":
            image = image.convert("RGB")

        image.thumbnail((400, 400), Image.Resampling.LANCZOS)

        square_image = Image.new("RGB", (400, 400), (255, 255, 255))
        x_offset = (400 - image.width) // 2
        y_offset = (400 - image.height) // 2
        square_image.paste(image, (x_offset, y_offset))

        upload_dir = os.path.join(os.getcwd(), "uploads", "profiles", clerk_user_id)
        os.makedirs(upload_dir, exist_ok=True)

        photo_filename = f"photo_{uuid.uuid4().hex[:8]}.jpg"
        photo_path = os.path.join(upload_dir, photo_filename)
        square_image.save(photo_path, "JPEG", quality=85)

        photo_url = f"/uploads/profiles/{clerk_user_id}/{photo_filename}"
        await update_public_profile(clerk_user_id=clerk_user_id, photo_url=photo_url)

        return {"success": True, "photo_url": photo_url}

    except Exception as e:
        logger.error(f"Error uploading photo: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to upload photo: {str(e)}")


# ============================================================================
# Prompt Routes (Custom AI Prompt for Lawyer)
# ============================================================================

class PromptUpdate(BaseModel):
    content: str


@router.get("/prompt")
async def get_lawyer_prompt(
    current_user: dict = Depends(verify_clerk_token)
):
    """Get lawyer's custom AI prompt."""
    clerk_user_id = current_user["clerk_user_id"]
    lawyer = await get_lawyer_by_clerk_id(clerk_user_id)

    if not lawyer:
        raise HTTPException(status_code=404, detail="Lawyer not found")

    return {
        "success": True,
        "content": lawyer.get("prompt", "")
    }


@router.post("/prompt")
async def update_lawyer_prompt(
    prompt_data: PromptUpdate,
    current_user: dict = Depends(verify_clerk_token)
):
    """Update lawyer's custom AI prompt."""
    from crm.database import db

    clerk_user_id = current_user["clerk_user_id"]

    try:
        result = await db.lawyers.update_one(
            {"clerk_user_id": clerk_user_id},
            {
                "$set": {
                    "prompt": prompt_data.content,
                    "updated_at": datetime.utcnow()
                }
            }
        )

        if result.matched_count == 0:
            raise HTTPException(status_code=404, detail="Lawyer not found")

        return {
            "success": True,
            "message": "Prompt saved successfully"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error saving prompt: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to save prompt: {str(e)}")
