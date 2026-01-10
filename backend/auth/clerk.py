"""
Clerk JWT Verification for FastAPI
Simple auth - just verify JWT, get clerk_user_id
"""

import os
import httpx
from fastapi import HTTPException, Depends, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt
from jwt import PyJWKClient
from typing import Optional
import logging

# Load dotenv early
try:
    from dotenv import load_dotenv
    from pathlib import Path
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path)
except ImportError:
    pass

logger = logging.getLogger(__name__)

security = HTTPBearer(auto_error=False)

# Cache JWKS client
_jwks_client: Optional[PyJWKClient] = None


def get_clerk_config():
    """Get Clerk configuration from environment."""
    return {
        "publishable_key": os.getenv("CLERK_PUBLISHABLE_KEY", ""),
        "secret_key": os.getenv("CLERK_SECRET_KEY", ""),
        "jwks_url": os.getenv("CLERK_JWKS_URL", ""),
    }


def get_jwks_client() -> PyJWKClient:
    """Get or create JWKS client for Clerk."""
    global _jwks_client
    if _jwks_client is None:
        jwks_url = os.getenv("CLERK_JWKS_URL", "")
        if not jwks_url:
            raise HTTPException(status_code=500, detail="Clerk JWKS URL not configured")
        _jwks_client = PyJWKClient(jwks_url)
    return _jwks_client


async def get_clerk_user_details(clerk_user_id: str) -> Optional[dict]:
    """Fetch full user details from Clerk API."""
    secret_key = os.getenv("CLERK_SECRET_KEY", "")
    if not secret_key:
        return None

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"https://api.clerk.com/v1/users/{clerk_user_id}",
                headers={"Authorization": f"Bearer {secret_key}"}
            )
            if response.status_code == 200:
                data = response.json()
                # Extract primary email
                email_addresses = data.get("email_addresses", [])
                primary_email = ""
                for addr in email_addresses:
                    if addr.get("id") == data.get("primary_email_address_id"):
                        primary_email = addr.get("email_address", "")
                        break
                if not primary_email and email_addresses:
                    primary_email = email_addresses[0].get("email_address", "")

                return {
                    "clerk_user_id": clerk_user_id,
                    "email": primary_email,
                    "first_name": data.get("first_name", ""),
                    "last_name": data.get("last_name", ""),
                    "name": f"{data.get('first_name', '')} {data.get('last_name', '')}".strip(),
                }
    except Exception as e:
        logger.error(f"Failed to fetch Clerk user: {e}")

    return None


async def verify_clerk_token(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    request: Request = None
) -> dict:
    """
    Verify Clerk JWT and return user info.

    Returns:
        {
            "clerk_user_id": "user_xxx",
            "email": "user@example.com",
            "name": "User Name"
        }
    """
    # Allow bypass for development
    if os.getenv("AUTH_BYPASS") == "true":
        return {
            "clerk_user_id": "dev_user_001",
            "email": "dev@test.com",
            "name": "Dev User"
        }

    if not credentials:
        raise HTTPException(status_code=401, detail="No authorization token provided")

    token = credentials.credentials

    # Debug: Log token header
    try:
        import base64
        header_b64 = token.split('.')[0]
        # Add padding if needed
        padding = 4 - len(header_b64) % 4
        if padding != 4:
            header_b64 += '=' * padding
        header = base64.urlsafe_b64decode(header_b64)
        logger.info(f"Token header: {header}")
    except Exception as e:
        logger.warning(f"Could not decode token header: {e}")

    try:
        # Get signing key from Clerk's JWKS
        jwks_client = get_jwks_client()
        signing_key = jwks_client.get_signing_key_from_jwt(token)

        # Verify and decode the token
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            options={"verify_aud": False}  # Clerk doesn't always set audience
        )

        # Extract user info
        clerk_user_id = payload.get("sub")
        if not clerk_user_id:
            raise HTTPException(status_code=401, detail="Invalid token: no user ID")

        email = payload.get("email", "")
        name = payload.get("name", "")

        # If email is missing from JWT, fetch from Clerk API
        if not email:
            logger.info(f"Email not in JWT for user {clerk_user_id}, fetching from Clerk API")
            user_details = await get_clerk_user_details(clerk_user_id)
            if user_details:
                email = user_details.get("email", "")
                name = name or user_details.get("name", "")
                logger.info(f"Got email from Clerk API: {email}")

        return {
            "clerk_user_id": clerk_user_id,
            "email": email,
            "name": name,
            "session_id": payload.get("sid", ""),
            "org_id": payload.get("org_id"),
        }

    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError as e:
        logger.error(f"Invalid token: {e}")
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        logger.error(f"Auth error: {e}")
        raise HTTPException(status_code=401, detail="Authentication failed")


# Alias for easier imports
get_current_user = verify_clerk_token
