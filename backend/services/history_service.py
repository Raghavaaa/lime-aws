"""
History Service - Sprint 2
Scope filtering, restore functionality, tenant-scoped pagination
"""
import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class HistoryItemType(str, Enum):
    RESEARCH = "research"
    OPINION = "opinion"
    OPINION_V2 = "opinion_v2"
    CASE = "case"
    JUNIOR = "junior"


class HistoryItem(BaseModel):
    """History item entry."""
    id: str
    type: HistoryItemType
    title: str
    scope: str  # "general" or "client:<id>"
    timestamp: datetime
    data: Dict[str, Any]  # Full state data for restoration
    preview: Optional[str] = None  # Short preview text
    lawyer_id: str
    correlation_id: Optional[str] = None


class HistoryService:
    """Service for managing history with scope filtering and restore."""
    
    def __init__(self):
        self.history: Dict[str, List[HistoryItem]] = {}  # lawyer_id -> items
    
    async def add_item(self, item: HistoryItem):
        """Add item to history (in-memory + MongoDB persistence)."""
        if item.lawyer_id not in self.history:
            self.history[item.lawyer_id] = []
        
        self.history[item.lawyer_id].append(item)
        
        # Keep only last 1000 items per lawyer
        if len(self.history[item.lawyer_id]) > 1000:
            self.history[item.lawyer_id] = self.history[item.lawyer_id][-1000:]
        
        # Persist to MongoDB
        try:
            from db import get_client
            client = get_client()
            db = client.legalindia
            collection = db.history
            
            # Insert into MongoDB (async)
            await collection.insert_one({
                "user_id": item.lawyer_id,
                "lawyer_id": item.lawyer_id,  # Also store as lawyer_id for compatibility
                "module": item.type.value if hasattr(item.type, 'value') else str(item.type),
                "type": item.type.value if hasattr(item.type, 'value') else str(item.type),
                "query": item.data.get("query", item.title) if isinstance(item.data, dict) else item.title,
                "response": item.data.get("answer") or item.preview or "",
                "timestamp": item.timestamp,
                "scope": item.scope,
                "title": item.title,
                "preview": item.preview,
                "id": item.id,
            })
        except Exception as e:
            logger.warning(f"Failed to persist history to MongoDB: {e}")
            # Continue anyway - in-memory history still works
    
    async def list_by_scope(
        self,
        lawyer_id: str,
        scope: Optional[str] = None,
        page: int = 1,
        page_size: int = 50
    ) -> Dict[str, Any]:
        """
        List history items by scope with pagination.

        Args:
            lawyer_id: Lawyer ID (clerk_user_id)
            scope: "general", "client:<id>", or None for all
            page: Page number (1-indexed)
            page_size: Items per page

        Returns:
            {
                "items": [...],
                "total": int,
                "page": int,
                "page_size": int,
                "total_pages": int
            }
        """
        # Load from MongoDB first, then merge with in-memory
        items = []
        try:
            from db import get_client
            client = get_client()
            db = client.legalindia
            collection = db.history
            lawyers_collection = db.lawyers

            # Get user's MongoDB _id for backwards compatibility
            lawyer_doc = await lawyers_collection.find_one({"clerk_user_id": lawyer_id})
            mongo_id = str(lawyer_doc["_id"]) if lawyer_doc else None

            # Query MongoDB - match by clerk_user_id OR legacy MongoDB _id
            id_conditions = [{"lawyer_id": lawyer_id}, {"user_id": lawyer_id}]
            if mongo_id:
                id_conditions.extend([{"lawyer_id": mongo_id}, {"user_id": mongo_id}])

            query = {"$or": id_conditions}
            if scope:
                query["scope"] = scope
            
            cursor = collection.find(query).sort("timestamp", -1).limit(page_size * 10)
            mongodb_items = await cursor.to_list(length=page_size * 10)
            
            # Convert MongoDB items to HistoryItem format
            for doc in mongodb_items:
                try:
                    # Get the data field from MongoDB, or construct it
                    data_field = doc.get("data", {})
                    if not data_field:
                        data_field = {"query": doc.get("query", ""), "answer": doc.get("response", "")}
                    # Ensure query and answer are in data for backwards compatibility
                    if "query" not in data_field:
                        data_field["query"] = doc.get("query", "")
                    if "answer" not in data_field:
                        # Check for full_content (from PO2) or response field
                        data_field["answer"] = data_field.get("full_content") or doc.get("response", "")
                    
                    # Ensure timestamp has UTC timezone
                    ts = doc.get("timestamp")
                    if ts and isinstance(ts, datetime) and ts.tzinfo is None:
                        from datetime import timezone
                        ts = ts.replace(tzinfo=timezone.utc)

                    items.append(HistoryItem(
                        id=doc.get("id", str(doc.get("_id"))),
                        type=HistoryItemType(doc.get("type", doc.get("module", "research"))),
                        title=doc.get("title", ""),
                        scope=doc.get("scope", "general"),
                        timestamp=ts,
                        data=data_field,
                        preview=doc.get("preview"),
                        lawyer_id=doc.get("lawyer_id", lawyer_id),
                    ))
                except Exception as e:
                    logger.warning(f"Failed to convert MongoDB history item: {e}")
                    continue
        except Exception as e:
            logger.warning(f"Failed to load history from MongoDB: {e}")
            # Fall back to in-memory
            items = self.history.get(lawyer_id, [])
        
        # Also merge in-memory items
        in_memory_items = self.history.get(lawyer_id, [])
        for im_item in in_memory_items:
            if not any(item.id == im_item.id for item in items):
                items.append(im_item)
        
        # Filter by scope if needed (already filtered in MongoDB query, but double-check)
        if scope:
            items = [item for item in items if item.scope == scope]
        
        # Sort by timestamp (newest first)
        items.sort(key=lambda x: x.timestamp, reverse=True)
        
        # Paginate
        total = len(items)
        total_pages = (total + page_size - 1) // page_size
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        paginated_items = items[start_idx:end_idx]
        
        return {
            "items": [item.dict() for item in paginated_items],
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages
        }
    
    async def search(
        self,
        lawyer_id: str,
        query: str,
        scope: Optional[str] = None,
        page: int = 1,
        page_size: int = 50
    ) -> Dict[str, Any]:
        """Search history with tenant-scoped results."""
        items = self.history.get(lawyer_id, [])
        
        # Filter by scope
        if scope:
            items = [item for item in items if item.scope == scope]
        
        # Search in title and preview
        query_lower = query.lower()
        matching_items = [
            item for item in items
            if query_lower in item.title.lower() or
            (item.preview and query_lower in item.preview.lower())
        ]
        
        # Sort and paginate
        matching_items.sort(key=lambda x: x.timestamp, reverse=True)
        total = len(matching_items)
        total_pages = (total + page_size - 1) // page_size
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        paginated_items = matching_items[start_idx:end_idx]
        
        return {
            "items": [item.dict() for item in paginated_items],
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "query": query
        }
    
    def get_item(self, lawyer_id: str, item_id: str) -> Optional[HistoryItem]:
        """Get history item by ID."""
        items = self.history.get(lawyer_id, [])
        for item in items:
            if item.id == item_id:
                return item
        return None
    
    def restore_state(
        self,
        lawyer_id: str,
        item_id: str
    ) -> Dict[str, Any]:
        """
        Restore past state from history item.
        
        Returns full state data without mutating current unsaved drafts.
        """
        item = self.get_item(lawyer_id, item_id)
        
        if not item:
            raise ValueError(f"History item {item_id} not found")
        
        # Verify tenant access
        if item.lawyer_id != lawyer_id:
            raise ValueError("History item does not belong to this lawyer")
        
        # Return full state data for restoration
        # This does NOT modify current unsaved drafts - that's frontend responsibility
        return {
            "id": item.id,
            "type": item.type,
            "scope": item.scope,
            "timestamp": item.timestamp,
            "state": item.data,  # Full state data
            "restore_metadata": {
                "restored_at": datetime.utcnow(),
                "original_timestamp": item.timestamp
            }
        }


# Global history service
history_service = HistoryService()

