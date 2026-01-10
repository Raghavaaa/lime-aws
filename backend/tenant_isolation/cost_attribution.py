"""
Cost Attribution - Per-Tenant LLM Usage Tracking
=================================================

Tracks every LLM call with:
- tenant_id
- model
- tokens_in / tokens_out
- cost_usd

Stores in MongoDB for billing and analytics.

Usage:
    from tenant_isolation import get_cost_tracker

    tracker = get_cost_tracker()
    await tracker.record_llm_usage(
        model="gpt-4",
        tokens_in=1000,
        tokens_out=500,
        operation="legal_opinion"
    )
"""

import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field, asdict
from decimal import Decimal
from enum import Enum

from .tenant_context import get_current_tenant, TenantContext

# Try to import motor for MongoDB
try:
    from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
    MOTOR_AVAILABLE = True
except ImportError:
    MOTOR_AVAILABLE = False

logger = logging.getLogger(__name__)


class LLMModel(str, Enum):
    """Supported LLM models with pricing."""
    GPT4 = "gpt-4"
    GPT4_TURBO = "gpt-4-turbo"
    GPT35_TURBO = "gpt-3.5-turbo"
    # Claude 4.5 models (latest)
    CLAUDE_SONNET_4_5 = "claude-sonnet-4-5-20241022"
    CLAUDE_HAIKU_4 = "claude-haiku-4-20250514"
    # Claude 3.5 models
    CLAUDE_3_5_SONNET = "claude-3-5-sonnet-20241022"
    CLAUDE_3_5_HAIKU = "claude-3-5-haiku-20241022"
    # DeepSeek models
    DEEPSEEK = "deepseek-chat"
    DEEPSEEK_CODER = "deepseek-coder"


# Pricing per 1M tokens (input/output)
MODEL_PRICING = {
    LLMModel.GPT4: {"input": 30.00, "output": 60.00},
    LLMModel.GPT4_TURBO: {"input": 10.00, "output": 30.00},
    LLMModel.GPT35_TURBO: {"input": 0.50, "output": 1.50},
    # Claude 4.5 pricing
    LLMModel.CLAUDE_SONNET_4_5: {"input": 3.00, "output": 15.00},
    LLMModel.CLAUDE_HAIKU_4: {"input": 0.80, "output": 4.00},
    # Claude 3.5 pricing
    LLMModel.CLAUDE_3_5_SONNET: {"input": 3.00, "output": 15.00},
    LLMModel.CLAUDE_3_5_HAIKU: {"input": 0.80, "output": 4.00},
    # DeepSeek pricing
    LLMModel.DEEPSEEK: {"input": 0.14, "output": 0.28},
    LLMModel.DEEPSEEK_CODER: {"input": 0.14, "output": 0.28},
}


@dataclass
class LLMUsageRecord:
    """Record of a single LLM API call."""
    tenant_id: str
    model: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    operation: str  # e.g., "legal_opinion", "research", "drafting"
    timestamp: datetime = field(default_factory=datetime.utcnow)

    # Optional metadata
    request_id: Optional[str] = None
    session_id: Optional[str] = None
    client_id: Optional[str] = None
    matter_id: Optional[str] = None

    # Latency
    latency_ms: Optional[int] = None

    # Error tracking
    error: Optional[str] = None
    success: bool = True

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for MongoDB storage."""
        return {
            "tenant_id": self.tenant_id,
            "model": self.model,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "cost_usd": self.cost_usd,
            "operation": self.operation,
            "timestamp": self.timestamp,
            "request_id": self.request_id,
            "session_id": self.session_id,
            "client_id": self.client_id,
            "matter_id": self.matter_id,
            "latency_ms": self.latency_ms,
            "error": self.error,
            "success": self.success,
        }


@dataclass
class TenantUsageSummary:
    """Summary of tenant's LLM usage."""
    tenant_id: str
    period_start: datetime
    period_end: datetime
    total_tokens_in: int = 0
    total_tokens_out: int = 0
    total_cost_usd: float = 0.0
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    by_model: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    by_operation: Dict[str, Dict[str, Any]] = field(default_factory=dict)


class CostTracker:
    """
    Per-tenant LLM cost tracking.

    Stores usage records in MongoDB for billing and analytics.
    """

    COLLECTION_NAME = "llm_usage"

    def __init__(
        self,
        tenant: TenantContext,
        db: Optional['AsyncIOMotorDatabase'] = None
    ):
        """
        Initialize cost tracker.

        Args:
            tenant: Tenant context
            db: MongoDB database instance
        """
        self.tenant = tenant
        self.db = db
        self._collection = db[self.COLLECTION_NAME] if db else None

    @staticmethod
    def calculate_cost(
        model: str,
        tokens_in: int,
        tokens_out: int
    ) -> float:
        """
        Calculate cost for an LLM call.

        Args:
            model: Model name
            tokens_in: Input tokens
            tokens_out: Output tokens

        Returns:
            Cost in USD
        """
        # Try to get pricing for model
        try:
            model_enum = LLMModel(model)
            pricing = MODEL_PRICING.get(model_enum)
        except ValueError:
            pricing = None

        if pricing is None:
            # Default pricing for unknown models
            pricing = {"input": 1.00, "output": 2.00}
            logger.warning(f"Unknown model pricing for {model}, using default")

        input_cost = (tokens_in / 1_000_000) * pricing["input"]
        output_cost = (tokens_out / 1_000_000) * pricing["output"]

        return round(input_cost + output_cost, 6)

    async def record_llm_usage(
        self,
        model: str,
        tokens_in: int,
        tokens_out: int,
        operation: str,
        **kwargs
    ) -> LLMUsageRecord:
        """
        Record an LLM API call.

        Args:
            model: Model name
            tokens_in: Input tokens
            tokens_out: Output tokens
            operation: Operation type
            **kwargs: Additional metadata

        Returns:
            Created usage record
        """
        cost = self.calculate_cost(model, tokens_in, tokens_out)

        record = LLMUsageRecord(
            tenant_id=self.tenant.clerk_user_id,
            model=model,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=cost,
            operation=operation,
            **kwargs
        )

        # Store in MongoDB
        if self._collection:
            await self._collection.insert_one(record.to_dict())

        # Log for observability
        logger.info(
            f"LLM usage: tenant={self.tenant.clerk_user_id} model={model} "
            f"tokens={tokens_in}+{tokens_out} cost=${cost:.4f} operation={operation}"
        )

        return record

    async def record_error(
        self,
        model: str,
        operation: str,
        error: str,
        tokens_in: int = 0,
        **kwargs
    ) -> LLMUsageRecord:
        """
        Record a failed LLM API call.

        Args:
            model: Model name
            operation: Operation type
            error: Error message
            tokens_in: Input tokens (may have been charged)
            **kwargs: Additional metadata

        Returns:
            Created usage record
        """
        # May still incur input token cost on failure
        cost = self.calculate_cost(model, tokens_in, 0) if tokens_in > 0 else 0

        record = LLMUsageRecord(
            tenant_id=self.tenant.clerk_user_id,
            model=model,
            tokens_in=tokens_in,
            tokens_out=0,
            cost_usd=cost,
            operation=operation,
            error=error,
            success=False,
            **kwargs
        )

        if self._collection:
            await self._collection.insert_one(record.to_dict())

        logger.warning(
            f"LLM usage error: tenant={self.tenant.clerk_user_id} "
            f"model={model} operation={operation} error={error}"
        )

        return record

    async def get_usage_summary(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> TenantUsageSummary:
        """
        Get usage summary for this tenant.

        Args:
            start_date: Start of period (default: 30 days ago)
            end_date: End of period (default: now)

        Returns:
            Usage summary
        """
        if start_date is None:
            start_date = datetime.utcnow() - timedelta(days=30)
        if end_date is None:
            end_date = datetime.utcnow()

        summary = TenantUsageSummary(
            tenant_id=self.tenant.clerk_user_id,
            period_start=start_date,
            period_end=end_date
        )

        if not self._collection:
            return summary

        # Query MongoDB
        cursor = self._collection.find({
            "tenant_id": self.tenant.clerk_user_id,
            "timestamp": {"$gte": start_date, "$lte": end_date}
        })

        async for record in cursor:
            summary.total_tokens_in += record["tokens_in"]
            summary.total_tokens_out += record["tokens_out"]
            summary.total_cost_usd += record["cost_usd"]
            summary.total_requests += 1

            if record.get("success", True):
                summary.successful_requests += 1
            else:
                summary.failed_requests += 1

            # Aggregate by model
            model = record["model"]
            if model not in summary.by_model:
                summary.by_model[model] = {
                    "tokens_in": 0,
                    "tokens_out": 0,
                    "cost_usd": 0,
                    "requests": 0
                }
            summary.by_model[model]["tokens_in"] += record["tokens_in"]
            summary.by_model[model]["tokens_out"] += record["tokens_out"]
            summary.by_model[model]["cost_usd"] += record["cost_usd"]
            summary.by_model[model]["requests"] += 1

            # Aggregate by operation
            operation = record["operation"]
            if operation not in summary.by_operation:
                summary.by_operation[operation] = {
                    "tokens_in": 0,
                    "tokens_out": 0,
                    "cost_usd": 0,
                    "requests": 0
                }
            summary.by_operation[operation]["tokens_in"] += record["tokens_in"]
            summary.by_operation[operation]["tokens_out"] += record["tokens_out"]
            summary.by_operation[operation]["cost_usd"] += record["cost_usd"]
            summary.by_operation[operation]["requests"] += 1

        return summary

    async def get_daily_costs(
        self,
        days: int = 30
    ) -> List[Dict[str, Any]]:
        """
        Get daily cost breakdown.

        Args:
            days: Number of days to include

        Returns:
            List of daily cost records
        """
        if not self._collection:
            return []

        start_date = datetime.utcnow() - timedelta(days=days)

        pipeline = [
            {
                "$match": {
                    "tenant_id": self.tenant.clerk_user_id,
                    "timestamp": {"$gte": start_date}
                }
            },
            {
                "$group": {
                    "_id": {
                        "$dateToString": {
                            "format": "%Y-%m-%d",
                            "date": "$timestamp"
                        }
                    },
                    "cost_usd": {"$sum": "$cost_usd"},
                    "tokens_in": {"$sum": "$tokens_in"},
                    "tokens_out": {"$sum": "$tokens_out"},
                    "requests": {"$sum": 1}
                }
            },
            {"$sort": {"_id": 1}}
        ]

        results = []
        async for doc in self._collection.aggregate(pipeline):
            results.append({
                "date": doc["_id"],
                "cost_usd": round(doc["cost_usd"], 4),
                "tokens_in": doc["tokens_in"],
                "tokens_out": doc["tokens_out"],
                "requests": doc["requests"]
            })

        return results

    async def check_cost_cap(
        self,
        cap_usd: float,
        period_days: int = 30
    ) -> Dict[str, Any]:
        """
        Check if tenant is approaching cost cap.

        Args:
            cap_usd: Maximum allowed cost
            period_days: Period for cap

        Returns:
            Cap status
        """
        summary = await self.get_usage_summary(
            start_date=datetime.utcnow() - timedelta(days=period_days)
        )

        return {
            "current_cost": summary.total_cost_usd,
            "cap": cap_usd,
            "remaining": cap_usd - summary.total_cost_usd,
            "percent_used": (summary.total_cost_usd / cap_usd * 100) if cap_usd > 0 else 0,
            "exceeded": summary.total_cost_usd >= cap_usd
        }


# Database connection singleton
_db: Optional['AsyncIOMotorDatabase'] = None


async def get_cost_tracker(
    tenant: Optional[TenantContext] = None
) -> CostTracker:
    """
    Get a CostTracker instance.

    Args:
        tenant: Optional tenant context

    Returns:
        CostTracker instance
    """
    global _db

    if tenant is None:
        tenant = get_current_tenant()

    if tenant is None:
        raise ValueError("No tenant context available")

    # Initialize MongoDB connection if needed
    if _db is None and MOTOR_AVAILABLE:
        import os
        mongo_url = os.getenv("MONGODB_URL", "mongodb://localhost:27017")
        db_name = os.getenv("MONGODB_DATABASE", "legalindia")

        client = AsyncIOMotorClient(mongo_url)
        _db = client[db_name]

        # Create indexes
        await _db[CostTracker.COLLECTION_NAME].create_index("tenant_id")
        await _db[CostTracker.COLLECTION_NAME].create_index("timestamp")
        await _db[CostTracker.COLLECTION_NAME].create_index(
            [("tenant_id", 1), ("timestamp", -1)]
        )

    return CostTracker(tenant, _db)
