"""
MongoDB Database Connection - Optimized for 10K+ users
"""
import os
import logging
from typing import Optional
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

logger = logging.getLogger(__name__)

_client: Optional[AsyncIOMotorClient] = None
_db: Optional[AsyncIOMotorDatabase] = None

# Connection pool settings for 10K users
MONGO_SETTINGS = {
    "maxPoolSize": 100,          # Max connections in pool
    "minPoolSize": 10,           # Keep minimum connections ready
    "maxIdleTimeMS": 30000,      # Close idle connections after 30s
    "connectTimeoutMS": 5000,    # Connection timeout 5s
    "serverSelectionTimeoutMS": 5000,  # Server selection timeout
    "retryWrites": True,         # Auto-retry failed writes
    "retryReads": True,          # Auto-retry failed reads
    "w": "majority",             # Write concern for durability
}


def get_client() -> AsyncIOMotorClient:
    """Get MongoDB client (singleton with connection pooling)."""
    global _client
    if _client is None:
        mongodb_url = os.getenv("DB_URL", os.getenv("MONGODB_URL", "mongodb://localhost:27017/legalindia"))
        _client = AsyncIOMotorClient(mongodb_url, **MONGO_SETTINGS)
        logger.info(f"MongoDB client initialized with pool size: {MONGO_SETTINGS['maxPoolSize']}")
    return _client


def get_database() -> AsyncIOMotorDatabase:
    """Get the default database."""
    global _db
    if _db is None:
        client = get_client()
        db_name = os.getenv("MONGODB_DB_NAME", "legalindia")
        _db = client[db_name]
    return _db


async def close_client():
    """Close MongoDB client connection gracefully."""
    global _client, _db
    if _client:
        _client.close()
        _client = None
        _db = None
        logger.info("MongoDB client closed")


async def health_check() -> dict:
    """Check MongoDB connection health."""
    try:
        client = get_client()
        await client.admin.command('ping')
        return {"status": "healthy", "pool_size": MONGO_SETTINGS["maxPoolSize"]}
    except Exception as e:
        logger.error(f"MongoDB health check failed: {e}")
        return {"status": "unhealthy", "error": str(e)}


async def create_indexes():
    """Create indexes for optimal query performance."""
    db = get_database()

    indexes = [
        # Lawyers collection
        ("lawyers", [("email", 1)], {"unique": True}),

        # Uploads collection
        ("uploads", [("lawyer_id", 1), ("created_at", -1)], {}),
        ("uploads", [("file_id", 1)], {"unique": True}),
        ("uploads", [("lawyer_id", 1), ("ocr_status", 1)], {}),

        # Property opinions collection
        ("property_opinions", [("lawyer_id", 1), ("created_at", -1)], {}),
        ("property_opinions", [("lawyer_id", 1), ("status", 1)], {}),

        # History collection
        ("history", [("lawyer_id", 1), ("timestamp", -1)], {}),
        ("history", [("lawyer_id", 1), ("type", 1)], {}),
        ("history", [("user_id", 1), ("type", 1)], {}),

        # Clients collection
        ("clients", [("lawyer_id", 1)], {}),
        ("clients", [("lawyer_id", 1), ("created_at", -1)], {}),

        # Research collection
        ("research", [("lawyer_id", 1), ("created_at", -1)], {}),
        ("research", [("lawyer_id", 1), ("type", 1)], {}),
    ]

    for collection_name, keys, options in indexes:
        try:
            collection = db[collection_name]
            index_name = await collection.create_index(keys, **options)
            logger.info(f"Created index {index_name} on {collection_name}")
        except Exception as e:
            # Index might already exist
            logger.debug(f"Index on {collection_name}: {e}")
