"""
Migration Script for RBAC System
Adds role and tier fields to existing users

Run this script to migrate existing lawyers to the new RBAC system:
    python -m rbac.migration

Or import and call migrate_existing_users() from your startup code.
"""
import os
import asyncio
import logging
from datetime import datetime
from typing import Optional

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def migrate_existing_users(
    head_email: Optional[str] = None,
    system_admin_email: Optional[str] = None
):
    """
    Migrate existing users to the RBAC system.

    1. Adds role="LAWYER_FREE" to all existing lawyers without a role
    2. Adds tier="FREE" to all existing lawyers without a tier
    3. Optionally sets HEAD and SYSTEM_ADMIN roles by email

    Args:
        head_email: Email address to assign HEAD role
        system_admin_email: Email address to assign SYSTEM_ADMIN role
    """
    from db import get_client

    logger.info("Starting RBAC migration...")

    client = get_client()
    db = client.legalindia
    lawyers = db.lawyers

    # Count users without role
    users_without_role = await lawyers.count_documents({"role": {"$exists": False}})
    users_without_tier = await lawyers.count_documents({"tier": {"$exists": False}})

    logger.info(f"Found {users_without_role} users without role field")
    logger.info(f"Found {users_without_tier} users without tier field")

    # Add default role to all users without one
    if users_without_role > 0:
        result = await lawyers.update_many(
            {"role": {"$exists": False}},
            {
                "$set": {
                    "role": "LAWYER_FREE",
                    "tier": "FREE",
                    "usage": {},
                    "usage_reset_date": datetime.utcnow(),
                    "updated_at": datetime.utcnow()
                }
            }
        )
        logger.info(f"Updated {result.modified_count} users with default LAWYER_FREE role")

    # Add tier to users with role but no tier
    users_with_role_no_tier = await lawyers.count_documents({
        "role": {"$exists": True},
        "tier": {"$exists": False}
    })
    if users_with_role_no_tier > 0:
        result = await lawyers.update_many(
            {"role": {"$exists": True}, "tier": {"$exists": False}},
            {"$set": {"tier": "FREE", "updated_at": datetime.utcnow()}}
        )
        logger.info(f"Updated {result.modified_count} users with FREE tier")

    # Set HEAD admin
    if head_email:
        head_result = await lawyers.update_one(
            {"email": head_email},
            {
                "$set": {
                    "role": "HEAD",
                    "tier": "PREMIUM",  # HEAD gets premium features
                    "updated_at": datetime.utcnow()
                }
            }
        )
        if head_result.modified_count > 0:
            logger.info(f"Set {head_email} as HEAD admin")
        else:
            logger.warning(f"Could not find user with email {head_email} for HEAD role")

    # Set SYSTEM_ADMIN
    if system_admin_email:
        admin_result = await lawyers.update_one(
            {"email": system_admin_email},
            {
                "$set": {
                    "role": "SYSTEM_ADMIN",
                    "tier": "PREMIUM",  # SYSTEM_ADMIN gets premium features
                    "updated_at": datetime.utcnow()
                }
            }
        )
        if admin_result.modified_count > 0:
            logger.info(f"Set {system_admin_email} as SYSTEM_ADMIN")
        else:
            logger.warning(f"Could not find user with email {system_admin_email} for SYSTEM_ADMIN role")

    # Create indexes
    from db import create_indexes
    await create_indexes()
    logger.info("Created database indexes")

    # Summary
    total_users = await lawyers.count_documents({})
    role_counts = {}
    for role in ["HEAD", "SYSTEM_ADMIN", "LAWYER_FREE", "LAWYER_PREMIUM"]:
        count = await lawyers.count_documents({"role": role})
        role_counts[role] = count

    logger.info("Migration complete!")
    logger.info(f"Total users: {total_users}")
    logger.info(f"Role distribution: {role_counts}")


async def set_admin_role(email: str, role: str):
    """
    Set admin role for a specific email.

    Args:
        email: User email
        role: "HEAD" or "SYSTEM_ADMIN"
    """
    if role not in ["HEAD", "SYSTEM_ADMIN"]:
        raise ValueError("Role must be HEAD or SYSTEM_ADMIN")

    from db import get_client

    client = get_client()
    db = client.legalindia
    lawyers = db.lawyers

    result = await lawyers.update_one(
        {"email": email},
        {
            "$set": {
                "role": role,
                "tier": "PREMIUM",
                "updated_at": datetime.utcnow()
            }
        }
    )

    if result.modified_count > 0:
        logger.info(f"Set {email} as {role}")
        return True
    else:
        logger.warning(f"Could not find user with email {email}")
        return False


async def upgrade_to_premium(clerk_user_id: str):
    """Upgrade a user to LAWYER_PREMIUM tier."""
    from db import get_client

    client = get_client()
    db = client.legalindia
    lawyers = db.lawyers

    result = await lawyers.update_one(
        {"clerk_user_id": clerk_user_id},
        {
            "$set": {
                "role": "LAWYER_PREMIUM",
                "tier": "PREMIUM",
                "updated_at": datetime.utcnow()
            }
        }
    )

    if result.modified_count > 0:
        logger.info(f"Upgraded user {clerk_user_id} to PREMIUM")
        return True
    return False


async def downgrade_to_free(clerk_user_id: str):
    """Downgrade a user to LAWYER_FREE tier."""
    from db import get_client

    client = get_client()
    db = client.legalindia
    lawyers = db.lawyers

    result = await lawyers.update_one(
        {"clerk_user_id": clerk_user_id},
        {
            "$set": {
                "role": "LAWYER_FREE",
                "tier": "FREE",
                "updated_at": datetime.utcnow()
            }
        }
    )

    if result.modified_count > 0:
        logger.info(f"Downgraded user {clerk_user_id} to FREE")
        return True
    return False


def main():
    """Run migration from command line."""
    import argparse

    parser = argparse.ArgumentParser(description="RBAC Migration Script")
    parser.add_argument("--head-email", help="Email for HEAD admin")
    parser.add_argument("--sysadmin-email", help="Email for SYSTEM_ADMIN")
    args = parser.parse_args()

    # Get from environment if not provided
    head_email = args.head_email or os.getenv("HEAD_ADMIN_EMAIL")
    sysadmin_email = args.sysadmin_email or os.getenv("SYSTEM_ADMIN_EMAIL")

    asyncio.run(migrate_existing_users(
        head_email=head_email,
        system_admin_email=sysadmin_email
    ))


if __name__ == "__main__":
    main()
