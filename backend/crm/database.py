"""
CRM Database Operations - Lawyer Management with Clerk
"""
import os
import sys
from pathlib import Path
from typing import List, Optional
from datetime import datetime
import logging
import re

PARENT_DIR = Path(__file__).resolve().parents[1]
if str(PARENT_DIR) not in sys.path:
    sys.path.insert(0, str(PARENT_DIR))

from db import get_client

logger = logging.getLogger(__name__)


# ============================================================================
# Lawyer Operations
# ============================================================================

async def get_or_create_lawyer(clerk_user_id: str, email: str, name: str = "") -> dict:
    """Get existing lawyer or create new one from Clerk user.

    Links legacy users (without clerk_user_id) by email match.
    """
    client = get_client()
    db = client.legalindia
    collection = db.lawyers

    # First, try to find by clerk_user_id (already linked)
    lawyer = await collection.find_one({"clerk_user_id": clerk_user_id})

    if lawyer:
        await collection.update_one(
            {"clerk_user_id": clerk_user_id},
            {"$set": {"last_login": datetime.utcnow(), "updated_at": datetime.utcnow()}}
        )
        lawyer["_id"] = str(lawyer["_id"])
        return lawyer

    # Check for legacy user by email (users without clerk_user_id)
    if email:
        legacy_lawyer = await collection.find_one({
            "email": email,
            "$or": [
                {"clerk_user_id": {"$exists": False}},
                {"clerk_user_id": None},
                {"clerk_user_id": ""}
            ]
        })

        if legacy_lawyer:
            # Link legacy user to Clerk account
            logger.info(f"Linking legacy user {legacy_lawyer['_id']} to Clerk user {clerk_user_id}")
            await collection.update_one(
                {"_id": legacy_lawyer["_id"]},
                {"$set": {
                    "clerk_user_id": clerk_user_id,
                    "last_login": datetime.utcnow(),
                    "updated_at": datetime.utcnow(),
                    "full_name": name if name else legacy_lawyer.get("full_name", email.split("@")[0])
                }}
            )
            legacy_lawyer["clerk_user_id"] = clerk_user_id
            legacy_lawyer["_id"] = str(legacy_lawyer["_id"])
            return legacy_lawyer

    # Create new lawyer if no existing account found
    lawyer_doc = {
        "clerk_user_id": clerk_user_id,
        "email": email,
        "full_name": name or email.split("@")[0],
        "phone": None,
        "bar_council_number": None,
        "law_firm": None,
        "is_active": True,
        "is_verified": False,
        "profile": {"public": False},
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "last_login": datetime.utcnow(),
    }

    result = await collection.insert_one(lawyer_doc)
    lawyer_doc["_id"] = str(result.inserted_id)
    return lawyer_doc


async def get_lawyer_by_clerk_id(clerk_user_id: str) -> Optional[dict]:
    """Get lawyer by Clerk user ID."""
    client = get_client()
    db = client.legalindia
    collection = db.lawyers

    lawyer = await collection.find_one({"clerk_user_id": clerk_user_id})
    if lawyer:
        lawyer["_id"] = str(lawyer["_id"])
    return lawyer


async def get_lawyer_by_email(email: str) -> Optional[dict]:
    """Get lawyer by email."""
    client = get_client()
    db = client.legalindia
    collection = db.lawyers

    lawyer = await collection.find_one({"email": email})
    if lawyer:
        lawyer["_id"] = str(lawyer["_id"])
    return lawyer


async def update_lawyer_profile(
    clerk_user_id: str,
    full_name: Optional[str] = None,
    phone: Optional[str] = None,
    bar_council_number: Optional[str] = None,
    law_firm: Optional[str] = None
) -> Optional[dict]:
    """Update lawyer profile."""
    client = get_client()
    db = client.legalindia
    collection = db.lawyers

    update_data = {"updated_at": datetime.utcnow()}
    if full_name is not None:
        update_data["full_name"] = full_name
    if phone is not None:
        update_data["phone"] = phone
    if bar_council_number is not None:
        update_data["bar_council_number"] = bar_council_number
    if law_firm is not None:
        update_data["law_firm"] = law_firm

    result = await collection.update_one(
        {"clerk_user_id": clerk_user_id},
        {"$set": update_data}
    )

    if result.modified_count > 0 or result.matched_count > 0:
        return await get_lawyer_by_clerk_id(clerk_user_id)
    return None


# ============================================================================
# Public Profile Operations
# ============================================================================

async def get_lawyer_by_slug(slug: str) -> Optional[dict]:
    """Get lawyer by public profile slug."""
    client = get_client()
    db = client.legalindia
    collection = db.lawyers

    lawyer = await collection.find_one({"profile.slug": slug})
    if lawyer:
        lawyer["_id"] = str(lawyer["_id"])
    return lawyer


async def get_public_lawyer_profile(slug: str) -> Optional[dict]:
    """Get public lawyer profile by slug."""
    lawyer = await get_lawyer_by_slug(slug)
    if not lawyer:
        return None

    profile = lawyer.get("profile", {})
    if not profile.get("public", False):
        return None

    return {
        "clerk_user_id": lawyer.get("clerk_user_id"),
        "slug": profile.get("slug", ""),
        "full_name": lawyer.get("full_name", ""),
        "photo_url": profile.get("photo_url"),
        "designation": profile.get("designation", "Advocate"),
        "bar_council_number": lawyer.get("bar_council_number"),
        "law_firm": lawyer.get("law_firm") or profile.get("law_firm"),
        "bio": profile.get("bio"),
        "practice_areas": profile.get("practice_areas", []),
        "expertise": profile.get("expertise", []),
        "courts": profile.get("courts", []),
        "languages": profile.get("languages", []),
        "years_of_experience": profile.get("years_of_experience"),
        "address": profile.get("address", {}),
        "phone": lawyer.get("phone") if profile.get("show_phone", True) else None,
        "email": lawyer.get("email") if profile.get("show_email", False) else None,
        "verified": profile.get("verified", False),
        "views": profile.get("views", 0),
    }


async def increment_profile_views(clerk_user_id: str):
    """Increment profile view counter."""
    client = get_client()
    db = client.legalindia
    collection = db.lawyers

    await collection.update_one(
        {"clerk_user_id": clerk_user_id},
        {"$inc": {"profile.views": 1}, "$set": {"profile.last_viewed": datetime.utcnow()}}
    )


async def generate_slug(full_name: str, city: str) -> str:
    """Generate SEO-friendly slug from name and city."""
    slug = f"{full_name.lower()} {city.lower()}"
    slug = re.sub(r'[^a-z0-9\s-]', '', slug)
    slug = re.sub(r'\s+', '-', slug)
    slug = re.sub(r'-+', '-', slug)
    return slug.strip('-')


async def check_slug_availability(slug: str, exclude_clerk_id: Optional[str] = None) -> bool:
    """Check if slug is available."""
    client = get_client()
    db = client.legalindia
    collection = db.lawyers

    query = {"profile.slug": slug}
    if exclude_clerk_id:
        query["clerk_user_id"] = {"$ne": exclude_clerk_id}

    existing = await collection.find_one(query)
    return existing is None


async def get_available_slug(base_slug: str, exclude_clerk_id: Optional[str] = None) -> str:
    """Get available slug, appending number if needed."""
    import uuid

    slug = base_slug
    counter = 1

    while not await check_slug_availability(slug, exclude_clerk_id):
        slug = f"{base_slug}-{counter}"
        counter += 1
        if counter > 100:
            slug = f"{base_slug}-{uuid.uuid4().hex[:8]}"
            break

    return slug


async def update_public_profile(
    clerk_user_id: str,
    public: Optional[bool] = None,
    slug: Optional[str] = None,
    photo_url: Optional[str] = None,
    address: Optional[dict] = None,
    bio: Optional[str] = None,
    practice_areas: Optional[List[str]] = None,
    languages: Optional[List[str]] = None,
    years_of_experience: Optional[int] = None,
    designation: Optional[str] = None,
    show_phone: Optional[bool] = None,
    show_email: Optional[bool] = None,
    google_maps_link: Optional[str] = None,
    expertise: Optional[List[str]] = None,
    courts: Optional[List[str]] = None
) -> Optional[dict]:
    """Update lawyer's public profile."""
    client = get_client()
    db = client.legalindia
    collection = db.lawyers

    lawyer = await get_lawyer_by_clerk_id(clerk_user_id)
    if not lawyer:
        return None

    if "profile" not in lawyer or lawyer["profile"] is None:
        await collection.update_one(
            {"clerk_user_id": clerk_user_id},
            {"$set": {"profile": {"public": False}}}
        )

    update_data = {"profile.updated_at": datetime.utcnow(), "updated_at": datetime.utcnow()}

    if public is not None:
        update_data["profile.public"] = public
    if slug is not None:
        if not await check_slug_availability(slug, exclude_clerk_id=clerk_user_id):
            slug = await get_available_slug(slug, exclude_clerk_id=clerk_user_id)
        update_data["profile.slug"] = slug
    if photo_url is not None:
        update_data["profile.photo_url"] = photo_url
    if address is not None:
        update_data["profile.address"] = address
    if bio is not None:
        update_data["profile.bio"] = bio
    if practice_areas is not None:
        update_data["profile.practice_areas"] = practice_areas
    if languages is not None:
        update_data["profile.languages"] = languages
    if years_of_experience is not None:
        update_data["profile.years_of_experience"] = years_of_experience
    if designation is not None:
        update_data["profile.designation"] = designation
    if show_phone is not None:
        update_data["profile.show_phone"] = show_phone
    if show_email is not None:
        update_data["profile.show_email"] = show_email
    if google_maps_link is not None:
        update_data["profile.google_maps_link"] = google_maps_link
    if expertise is not None:
        update_data["profile.expertise"] = expertise
    if courts is not None:
        update_data["profile.courts"] = courts

    await collection.update_one({"clerk_user_id": clerk_user_id}, {"$set": update_data})
    return await get_lawyer_by_clerk_id(clerk_user_id)


async def search_public_lawyers(
    city: Optional[str] = None,
    state: Optional[str] = None,
    practice_area: Optional[str] = None,
    limit: int = 20,
    offset: int = 0
) -> List[dict]:
    """Search public lawyer profiles."""
    client = get_client()
    db = client.legalindia
    collection = db.lawyers

    query = {"profile.public": True}

    if city:
        query["profile.address.city"] = {"$regex": city, "$options": "i"}
    if state:
        query["profile.address.state"] = {"$regex": state, "$options": "i"}
    if practice_area:
        query["profile.practice_areas"] = {"$in": [practice_area]}

    lawyers = await collection.find(query).skip(offset).limit(limit).to_list(length=limit)

    results = []
    for lawyer in lawyers:
        profile = lawyer.get("profile", {})
        results.append({
            "slug": profile.get("slug"),
            "full_name": lawyer.get("full_name"),
            "photo_url": profile.get("photo_url"),
            "designation": profile.get("designation", "Advocate"),
            "law_firm": lawyer.get("law_firm") or profile.get("law_firm"),
            "bio": (profile.get("bio", "")[:200] + "...") if len(profile.get("bio", "")) > 200 else profile.get("bio", ""),
            "practice_areas": profile.get("practice_areas", []),
            "city": profile.get("address", {}).get("city"),
            "state": profile.get("address", {}).get("state"),
        })

    return results
