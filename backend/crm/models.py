"""
CRM Models - Lawyer Management
Uses Clerk for authentication (clerk_user_id)
"""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, EmailStr


class Lawyer(BaseModel):
    """Lawyer user model - linked to Clerk user."""
    clerk_user_id: str  # Primary key - from Clerk
    email: EmailStr
    full_name: str
    bar_council_number: Optional[str] = None
    law_firm: Optional[str] = None
    phone: Optional[str] = None
    is_active: bool = True
    is_verified: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    last_login: Optional[datetime] = None
    profile: Optional[dict] = None

    class Config:
        json_schema_extra = {
            "example": {
                "clerk_user_id": "user_2abc123",
                "email": "lawyer@example.com",
                "full_name": "John Doe",
                "bar_council_number": "BC123456",
                "law_firm": "Doe & Associates"
            }
        }


class ProfileUpdate(BaseModel):
    """Profile update request model."""
    full_name: Optional[str] = None
    phone: Optional[str] = None
    bar_council_number: Optional[str] = None
    law_firm: Optional[str] = None


class PublicProfileUpdate(BaseModel):
    """Public profile update model."""
    public: Optional[bool] = None
    slug: Optional[str] = None
    bio: Optional[str] = None
    practice_areas: Optional[List[str]] = None
    expertise: Optional[List[str]] = None
    courts: Optional[List[str]] = None
    languages: Optional[List[str]] = None
    years_of_experience: Optional[int] = None
    designation: Optional[str] = None
    show_phone: Optional[bool] = None
    show_email: Optional[bool] = None
    address: Optional[dict] = None
    google_maps_link: Optional[str] = None
