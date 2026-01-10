"""
Marker Service - Text Highlighting and Annotation

Allows lawyers to mark/highlight text in judgments and documents.
Markers persist forever in the database.

Features:
- Toggle markers with 'm' key
- Yellow highlight color
- Position-based storage (start, end offsets)
- Support for judgment text, documents, research results
- Per-lawyer isolation
"""

import logging
from typing import List, Dict, Any, Optional
from datetime import datetime
from motor.motor_asyncio import AsyncIOMotorClient
from bson import ObjectId
import os

logger = logging.getLogger(__name__)


class MarkerService:
    """Service for managing text markers/highlights."""

    def __init__(self):
        self.mongo_url = os.getenv("MONGODB_URL") or os.getenv("MONGO_URL") or "mongodb://localhost:27017"
        self.db_name = "legalindia"
        self.collection_name = "text_markers"
        self._client = None
        self._db = None
        self._collection = None

    async def _get_collection(self):
        """Get MongoDB collection with indexes."""
        if self._collection is None:
            self._client = AsyncIOMotorClient(self.mongo_url)
            self._db = self._client[self.db_name]
            self._collection = self._db[self.collection_name]

            # Create indexes
            await self._collection.create_index([
                ("lawyer_id", 1),
                ("document_id", 1),
                ("document_type", 1)
            ])
            await self._collection.create_index("created_at")

        return self._collection

    async def add_marker(
        self,
        lawyer_id: str,
        document_id: str,
        document_type: str,  # "judgment", "research", "document", "consultation"
        text: str,
        start_offset: int,
        end_offset: int,
        context: Optional[str] = None,  # Surrounding text for display
        color: str = "yellow",
        note: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Add a new marker/highlight.

        Args:
            lawyer_id: Lawyer ID
            document_id: Document/Judgment ID
            document_type: Type of document
            text: The highlighted text
            start_offset: Start character position
            end_offset: End character position
            context: Surrounding text (optional)
            color: Highlight color (default: yellow)
            note: Optional note/annotation

        Returns:
            Created marker with ID
        """
        collection = await self._get_collection()

        marker = {
            "lawyer_id": lawyer_id,
            "document_id": document_id,
            "document_type": document_type,
            "text": text,
            "start_offset": start_offset,
            "end_offset": end_offset,
            "context": context or text[:100],
            "color": color,
            "note": note,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow()
        }

        result = await collection.insert_one(marker)
        marker["_id"] = str(result.inserted_id)
        marker["created_at"] = marker["created_at"].isoformat()
        marker["updated_at"] = marker["updated_at"].isoformat()

        logger.info(f"Added marker for lawyer {lawyer_id} on {document_type}:{document_id}")
        return marker

    async def remove_marker(
        self,
        lawyer_id: str,
        marker_id: str
    ) -> bool:
        """
        Remove a marker by ID.

        Args:
            lawyer_id: Lawyer ID (for authorization)
            marker_id: Marker ObjectId

        Returns:
            True if deleted, False if not found
        """
        collection = await self._get_collection()

        result = await collection.delete_one({
            "_id": ObjectId(marker_id),
            "lawyer_id": lawyer_id
        })

        if result.deleted_count > 0:
            logger.info(f"Removed marker {marker_id}")
            return True
        return False

    async def toggle_marker(
        self,
        lawyer_id: str,
        document_id: str,
        document_type: str,
        text: str,
        start_offset: int,
        end_offset: int,
        context: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Toggle marker on/off. If exists, remove it. If not, add it.

        Args:
            lawyer_id: Lawyer ID
            document_id: Document ID
            document_type: Document type
            text: Highlighted text
            start_offset: Start position
            end_offset: End position
            context: Surrounding text

        Returns:
            {"action": "added" | "removed", "marker": {...}}
        """
        collection = await self._get_collection()

        # Check if marker exists at this position
        existing = await collection.find_one({
            "lawyer_id": lawyer_id,
            "document_id": document_id,
            "document_type": document_type,
            "start_offset": start_offset,
            "end_offset": end_offset
        })

        if existing:
            # Remove existing marker
            await collection.delete_one({"_id": existing["_id"]})
            return {
                "action": "removed",
                "marker_id": str(existing["_id"])
            }
        else:
            # Add new marker
            marker = await self.add_marker(
                lawyer_id=lawyer_id,
                document_id=document_id,
                document_type=document_type,
                text=text,
                start_offset=start_offset,
                end_offset=end_offset,
                context=context
            )
            return {
                "action": "added",
                "marker": marker
            }

    async def get_markers_for_document(
        self,
        lawyer_id: str,
        document_id: str,
        document_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Get all markers for a specific document.

        Args:
            lawyer_id: Lawyer ID
            document_id: Document ID
            document_type: Optional type filter

        Returns:
            List of markers sorted by position
        """
        collection = await self._get_collection()

        query = {
            "lawyer_id": lawyer_id,
            "document_id": document_id
        }
        if document_type:
            query["document_type"] = document_type

        cursor = collection.find(query).sort("start_offset", 1)
        markers = await cursor.to_list(length=1000)

        # Convert ObjectId and datetime
        for m in markers:
            m["_id"] = str(m["_id"])
            m["created_at"] = m["created_at"].isoformat() if m.get("created_at") else None
            m["updated_at"] = m["updated_at"].isoformat() if m.get("updated_at") else None

        return markers

    async def get_all_markers(
        self,
        lawyer_id: str,
        document_type: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> Dict[str, Any]:
        """
        Get all markers for a lawyer across all documents.

        Args:
            lawyer_id: Lawyer ID
            document_type: Optional type filter
            limit: Max results
            offset: Skip count

        Returns:
            {"markers": [...], "total": N}
        """
        collection = await self._get_collection()

        query = {"lawyer_id": lawyer_id}
        if document_type:
            query["document_type"] = document_type

        total = await collection.count_documents(query)
        cursor = collection.find(query).sort("created_at", -1).skip(offset).limit(limit)
        markers = await cursor.to_list(length=limit)

        for m in markers:
            m["_id"] = str(m["_id"])
            m["created_at"] = m["created_at"].isoformat() if m.get("created_at") else None
            m["updated_at"] = m["updated_at"].isoformat() if m.get("updated_at") else None

        return {
            "markers": markers,
            "total": total,
            "limit": limit,
            "offset": offset
        }

    async def update_marker_note(
        self,
        lawyer_id: str,
        marker_id: str,
        note: str
    ) -> bool:
        """
        Update the note on a marker.

        Args:
            lawyer_id: Lawyer ID
            marker_id: Marker ID
            note: New note text

        Returns:
            True if updated
        """
        collection = await self._get_collection()

        result = await collection.update_one(
            {"_id": ObjectId(marker_id), "lawyer_id": lawyer_id},
            {"$set": {"note": note, "updated_at": datetime.utcnow()}}
        )

        return result.modified_count > 0

    async def update_marker_color(
        self,
        lawyer_id: str,
        marker_id: str,
        color: str
    ) -> bool:
        """
        Update marker color.

        Args:
            lawyer_id: Lawyer ID
            marker_id: Marker ID
            color: New color (yellow, green, blue, red, orange)

        Returns:
            True if updated
        """
        valid_colors = ["yellow", "green", "blue", "red", "orange", "pink", "purple"]
        if color not in valid_colors:
            color = "yellow"

        collection = await self._get_collection()

        result = await collection.update_one(
            {"_id": ObjectId(marker_id), "lawyer_id": lawyer_id},
            {"$set": {"color": color, "updated_at": datetime.utcnow()}}
        )

        return result.modified_count > 0

    async def search_markers(
        self,
        lawyer_id: str,
        search_text: str,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Search markers by text content.

        Args:
            lawyer_id: Lawyer ID
            search_text: Text to search for
            limit: Max results

        Returns:
            Matching markers
        """
        collection = await self._get_collection()

        cursor = collection.find({
            "lawyer_id": lawyer_id,
            "$or": [
                {"text": {"$regex": search_text, "$options": "i"}},
                {"note": {"$regex": search_text, "$options": "i"}}
            ]
        }).sort("created_at", -1).limit(limit)

        markers = await cursor.to_list(length=limit)

        for m in markers:
            m["_id"] = str(m["_id"])
            m["created_at"] = m["created_at"].isoformat() if m.get("created_at") else None

        return markers

    async def get_marker_stats(
        self,
        lawyer_id: str
    ) -> Dict[str, Any]:
        """
        Get marker statistics for a lawyer.

        Returns:
            {"total": N, "by_type": {...}, "by_color": {...}}
        """
        collection = await self._get_collection()

        # Total count
        total = await collection.count_documents({"lawyer_id": lawyer_id})

        # Group by document type
        type_pipeline = [
            {"$match": {"lawyer_id": lawyer_id}},
            {"$group": {"_id": "$document_type", "count": {"$sum": 1}}}
        ]
        type_cursor = collection.aggregate(type_pipeline)
        type_results = await type_cursor.to_list(length=100)
        by_type = {r["_id"]: r["count"] for r in type_results}

        # Group by color
        color_pipeline = [
            {"$match": {"lawyer_id": lawyer_id}},
            {"$group": {"_id": "$color", "count": {"$sum": 1}}}
        ]
        color_cursor = collection.aggregate(color_pipeline)
        color_results = await color_cursor.to_list(length=100)
        by_color = {r["_id"]: r["count"] for r in color_results}

        return {
            "total": total,
            "by_type": by_type,
            "by_color": by_color
        }


# Singleton instance
_marker_service: Optional[MarkerService] = None


def get_marker_service() -> MarkerService:
    """Get singleton MarkerService instance."""
    global _marker_service
    if _marker_service is None:
        _marker_service = MarkerService()
    return _marker_service
