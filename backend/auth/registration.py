"""
Registration & Phone Uniqueness Handler
Validates phone number uniqueness before allowing registration
"""
import logging
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from datetime import datetime

from auth.clerk import verify_clerk_token
from db import get_client

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])


class PhoneCheckRequest(BaseModel):
    phone: str


class PhoneCheckResponse(BaseModel):
    available: bool
    message: str


class RegistrationCompleteRequest(BaseModel):
    phone: str
    state: str
    city: str


# ============================================================================
# Phone Uniqueness Validation
# ============================================================================

async def check_phone_exists(phone: str) -> bool:
    """Check if phone number already exists in database."""
    client = get_client()
    db = client.legalindia
    lawyers = db.lawyers
    
    # Normalize phone number (remove spaces, dashes, etc.)
    normalized_phone = ''.join(filter(str.isdigit, phone))
    
    # Check if phone exists
    existing = await lawyers.find_one({"phone": phone})
    
    # Also check normalized version to catch variations like "+91 1234567890" vs "911234567890"
    if not existing and normalized_phone:
        existing = await lawyers.find_one({
            "$expr": {
                "$eq": [
                    {"$replaceAll": {"input": "$phone", "find": " ", "replacement": ""}},
                    phone.replace(" ", "")
                ]
            }
        })
    
    return existing is not None


@router.post("/check-phone", response_model=PhoneCheckResponse)
async def check_phone_availability(request: PhoneCheckRequest):
    """
    Check if phone number is available for registration.
    PUBLIC endpoint - no auth required (called during registration).
    """
    try:
        exists = await check_phone_exists(request.phone)
        
        if exists:
            return PhoneCheckResponse(
                available=False,
                message="This phone number is already registered."
            )
        
        return PhoneCheckResponse(
            available=True,
            message="Phone number is available."
        )
    
    except Exception as e:
        logger.error(f"Error checking phone availability: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="Failed to check phone availability"
        )


@router.post("/complete-registration")
async def complete_registration(
    request: RegistrationCompleteRequest,
    current_user: dict = Depends(verify_clerk_token)
):
    """
    Complete user registration with phone, state, city.
    Validates phone uniqueness and stores in lawyers collection.

    This endpoint is called AFTER Clerk creates the user (via OAuth or email),
    when the frontend needs to complete onboarding.
    """
    clerk_user_id = current_user["clerk_user_id"]
    email = current_user.get("email", "")
    name = current_user.get("name", "")

    try:
        client = get_client()
        db = client.legalindia
        lawyers = db.lawyers

        # Check if user already has onboarding complete
        existing_lawyer = await lawyers.find_one({"clerk_user_id": clerk_user_id})

        if existing_lawyer and existing_lawyer.get("onboarding_complete"):
            return {
                "success": True,
                "message": "Registration already completed",
                "lawyer_id": clerk_user_id
            }

        # If user already has this phone in their record, skip uniqueness check
        user_owns_phone = existing_lawyer and existing_lawyer.get("phone") == request.phone

        if not user_owns_phone:
            # Check phone uniqueness (exclude current user)
            existing_with_phone = await lawyers.find_one({
                "phone": request.phone,
                "clerk_user_id": {"$ne": clerk_user_id}
            })

            if existing_with_phone:
                raise HTTPException(
                    status_code=400,
                    detail="This phone number is already registered. Please use a different number."
                )
        
        # Update or create lawyer record
        update_data = {
            "phone": request.phone,
            "state": request.state,
            "city": request.city,
            "onboarding_complete": True,
            "updated_at": datetime.utcnow(),
        }
        
        if existing_lawyer:
            # Update existing record
            await lawyers.update_one(
                {"clerk_user_id": clerk_user_id},
                {"$set": update_data}
            )
        else:
            # Create new lawyer record (shouldn't happen if auth flow is correct, but safe fallback)
            update_data.update({
                "clerk_user_id": clerk_user_id,
                "email": email,
                "full_name": name or email.split("@")[0],
                "is_active": True,
                "is_verified": False,
                "profile": {"public": False},
                "created_at": datetime.utcnow(),
                "last_login": datetime.utcnow(),
            })
            await lawyers.insert_one(update_data)
        
        logger.info(f"Registration completed for user {clerk_user_id} with phone {request.phone}")
        
        return {
            "success": True,
            "message": "Registration completed successfully",
            "lawyer_id": clerk_user_id
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error completing registration: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to complete registration: {str(e)}"
        )


@router.get("/registration-status")
async def get_registration_status(current_user: dict = Depends(verify_clerk_token)):
    """
    Check if user has completed onboarding.
    Also links existing users (by email) to their Clerk ID.
    Used by frontend to determine if user needs to complete registration.
    """
    clerk_user_id = current_user["clerk_user_id"]
    email = current_user.get("email", "")
    name = current_user.get("name", "")

    try:
        client = get_client()
        db = client.legalindia
        lawyers = db.lawyers

        # First check if user already linked by clerk_user_id
        lawyer = await lawyers.find_one({"clerk_user_id": clerk_user_id})

        if lawyer:
            # Already linked - check onboarding status
            has_phone = bool(lawyer.get("phone"))
            has_location = bool(lawyer.get("state") and lawyer.get("city"))

            # If has phone and location, mark as complete
            if has_phone and has_location and not lawyer.get("onboarding_complete"):
                await lawyers.update_one(
                    {"_id": lawyer["_id"]},
                    {"$set": {"onboarding_complete": True, "updated_at": datetime.utcnow()}}
                )
                return {
                    "onboarding_complete": True,
                    "has_phone": True,
                    "has_location": True,
                    "existing_user": True
                }

            return {
                "onboarding_complete": lawyer.get("onboarding_complete", False),
                "has_phone": has_phone,
                "has_location": has_location,
                "existing_user": True
            }

        # Check if user exists by email (legacy user without clerk_user_id)
        if email:
            existing_by_email = await lawyers.find_one({"email": email})

            if existing_by_email:
                # Link Clerk ID to existing user
                logger.info(f"Linking Clerk user {clerk_user_id} to existing user with email {email}")

                await lawyers.update_one(
                    {"_id": existing_by_email["_id"]},
                    {
                        "$set": {
                            "clerk_user_id": clerk_user_id,
                            "onboarding_complete": True,
                            "updated_at": datetime.utcnow(),
                            "last_login": datetime.utcnow()
                        }
                    }
                )

                return {
                    "onboarding_complete": True,
                    "has_phone": bool(existing_by_email.get("phone")),
                    "has_location": bool(existing_by_email.get("state") and existing_by_email.get("city")),
                    "existing_user": True,
                    "linked": True
                }

        # New user - needs registration
        return {
            "onboarding_complete": False,
            "has_phone": False,
            "has_location": False,
            "existing_user": False
        }

    except Exception as e:
        logger.error(f"Error checking registration status: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="Failed to check registration status"
        )
