"""
Factual Legal Research V3 - Service Layer
Main service class orchestrating the 9 algorithms.
"""

import os
import time
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from uuid import uuid4

from .models import (
    QueryType, LegalDomain, ConversationAnchor, Citation,
    FollowUp, FactualResearchRequest, FactualResearchResponse
)
from .algorithms import (
    classify_query_intent, detect_domain,
    is_continuation, resolve_query, update_anchor,
    citation_required, generate_followups,
    clean_response, enforce_length,
)
from .llm import get_llm_service, FactualResearchLLM

logger = logging.getLogger(__name__)


class FactualResearchService:
    """
    Main service for Factual Legal Research V3.
    Implements the 9-algorithm pipeline.
    """

    def __init__(self):
        """Initialize service."""
        self._sessions: Dict[str, Dict] = {}
        self._llm: Optional[FactualResearchLLM] = None

    @property
    def llm(self) -> FactualResearchLLM:
        """Get LLM service instance."""
        if self._llm is None:
            self._llm = get_llm_service()
        return self._llm

    async def process_query(
        self,
        request: FactualResearchRequest,
        lawyer_id: str
    ) -> FactualResearchResponse:
        """
        Process a factual legal research query through the 9-algorithm pipeline.

        Pipeline:
        1. Query Intent Classification
        2. Answer Frame Lock (validation)
        3. Source Verification (citation check)
        4. Length Governor
        5. Abstention Logic
        6. Domain Router
        7. Scope Boundary
        8. Conversation Carryover
        9. Follow-up Generator
        """
        start_time = time.time()

        try:
            # Get or create anchor
            prev_anchor = request.anchor or ConversationAnchor()

            # Algorithm 8: Conversation Carryover
            is_continuation_query = is_continuation(
                request.query,
                bool(prev_anchor.topic)
            )

            # Resolve query with context
            resolved_query = request.resolved_query
            if not resolved_query:
                resolved_query = (
                    resolve_query(request.query, prev_anchor)
                    if is_continuation_query
                    else request.query
                )

            # Update anchor
            new_anchor = update_anchor(
                request.query,
                prev_anchor,
                is_continuation_query
            )

            # Algorithm 1: Query Intent Classification
            query_type = QueryType(request.query_type) if request.query_type else \
                         classify_query_intent(resolved_query)

            # Algorithm 6: Domain Detection
            domain = LegalDomain(request.domain) if request.domain else \
                     detect_domain(resolved_query)

            # Algorithm 3: Citation Required
            needs_citation = (
                request.citation_required
                if request.citation_required is not None
                else citation_required(new_anchor.query_count)
            )

            # Call LLM for research (using DeepSeek)
            logger.info(f"[FactualResearch] Calling DeepSeek LLM for query: {request.query[:50]}...")
            llm_result = await self.llm.generate_response(
                query=request.query,
                resolved_query=resolved_query,
                query_type=query_type,
                domain=domain,
                anchor=new_anchor,
                citation_required=needs_citation
            )

            answer = llm_result.get("answer", "")
            logger.info(f"[FactualResearch] LLM response received: {len(answer)} chars, model: {llm_result.get('model')}")

            # Algorithm 2: Validate and clean response
            answer = clean_response(answer, query_type)

            # Algorithm 4: Enforce length limits
            answer = enforce_length(answer, query_type)

            # Algorithm 9: Generate follow-ups
            followups = generate_followups(
                request.query,
                query_type,
                new_anchor
            )

            # Calculate latency
            latency_ms = int((time.time() - start_time) * 1000)

            # Parse citations from LLM result
            citations = self._parse_citations(llm_result.get("citations", []))

            return FactualResearchResponse(
                id=str(uuid4()),
                query=request.query,
                resolved_query=resolved_query,
                answer=answer,
                result=answer,
                query_type=query_type.value,
                domain=domain.value,
                citation_required=needs_citation,
                citations=citations,
                followups=followups,
                followup_questions=[f.question for f in followups],
                anchor=new_anchor,
                is_continuation=is_continuation_query,
                model=llm_result.get("model", "unknown"),
                latency_ms=latency_ms,
                timestamp=datetime.utcnow().isoformat(),
                status="complete",
                algorithm_version="V3"
            )

        except Exception as e:
            logger.error(f"[FactualResearch] Error: {e}", exc_info=True)
            raise

    def _parse_citations(self, raw_citations: List[Any]) -> List[Citation]:
        """Parse raw citation data into Citation models."""
        citations = []
        for c in raw_citations:
            if isinstance(c, dict):
                citations.append(Citation(
                    case_name=c.get("case_name", "Unknown"),
                    court=c.get("court", "Unknown"),
                    year=c.get("year", 0),
                    ratio=c.get("ratio", ""),
                    citation_string=c.get("citation_string"),
                    para_number=c.get("para_number")
                ))
        return citations

    def get_health(self) -> Dict[str, Any]:
        """Return health status of the service."""
        llm_status = self.llm.get_status()
        return {
            "status": "healthy",
            "module": "factual_legal_research",
            "version": "V3",
            "llm": llm_status,
            "algorithms": [
                "Query Intent Classification",
                "Answer Frame Lock",
                "Source Verification Protocol",
                "Length & Transition Governor",
                "Abstention & Conflict Resolution",
                "Domain Router",
                "Query Scope Boundary",
                "Conversation Carryover (30-point)",
                "Three Follow-Up Generator"
            ],
            "features": {
                "citation_on_odd_queries": True,
                "pronoun_resolution": True,
                "stage_tracking": True,
                "three_followups": True,
                "zero_jargon": True,
                "scope_enforcement": True
            }
        }


# Global service instance
_service_instance: Optional[FactualResearchService] = None


def get_factual_research_service() -> FactualResearchService:
    """Get or create the global service instance."""
    global _service_instance
    if _service_instance is None:
        _service_instance = FactualResearchService()
    return _service_instance
