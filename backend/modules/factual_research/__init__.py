"""
Factual Legal Research Module - V3 Algorithm Implementation

9-algorithm system for zero-jargon, source-verified legal research:
1. Query Intent Classification
2. Answer Frame Lock
3. Source Verification Protocol (citation on odd queries)
4. Length & Transition Governor
5. Abstention & Conflict Resolution
6. Domain Router
7. Query Scope Boundary
8. Conversation Carryover (30-point logic)
9. Three Follow-Up Generator
"""

from .models import (
    # Enums
    QueryType,
    LegalDomain,
    StageType,
    FollowUpType,
    # Models
    ConversationAnchor,
    Citation,
    FollowUp,
    FactualResearchRequest,
    FactualResearchResponse,
    ResearchSession,
    ValidationResult,
)

from .algorithms import (
    # Algorithm 1: Query Intent Classification
    classify_query_intent,
    extract_specific_points,
    # Algorithm 2: Answer Frame Lock
    validate_first_token,
    validate_no_jargon,
    validate_transitions,
    clean_response,
    # Algorithm 3: Source Verification
    citation_required,
    format_citation,
    # Algorithm 4: Length Governor
    get_word_limits,
    enforce_length,
    # Algorithm 5: Abstention
    check_abstention,
    format_split_view,
    # Algorithm 6: Domain Router
    detect_domain,
    check_domain_drift,
    # Algorithm 7: Scope Boundary
    enforce_scope,
    # Algorithm 8: Conversation Carryover
    is_continuation,
    resolve_query,
    update_anchor,
    check_reset_triggers,
    # Algorithm 9: Follow-ups
    generate_followups,
    # Constants
    QUERY_MARKERS,
    CONTINUATION_MARKERS,
    STAGE_MARKERS,
    DOMAINS,
    BANNED_PHRASES,
    WORD_LIMITS,
    ADJACENT_MAP,
)

from .service import (
    FactualResearchService,
    get_factual_research_service,
)

from .llm import (
    FactualResearchLLM,
    get_llm_service,
)

__all__ = [
    # Enums
    "QueryType",
    "LegalDomain",
    "StageType",
    "FollowUpType",
    # Models
    "ConversationAnchor",
    "Citation",
    "FollowUp",
    "FactualResearchRequest",
    "FactualResearchResponse",
    "ResearchSession",
    "ValidationResult",
    # Algorithm Functions
    "classify_query_intent",
    "extract_specific_points",
    "validate_first_token",
    "validate_no_jargon",
    "validate_transitions",
    "clean_response",
    "citation_required",
    "format_citation",
    "get_word_limits",
    "enforce_length",
    "check_abstention",
    "format_split_view",
    "detect_domain",
    "check_domain_drift",
    "enforce_scope",
    "is_continuation",
    "resolve_query",
    "update_anchor",
    "check_reset_triggers",
    "generate_followups",
    # Constants
    "QUERY_MARKERS",
    "CONTINUATION_MARKERS",
    "STAGE_MARKERS",
    "DOMAINS",
    "BANNED_PHRASES",
    "WORD_LIMITS",
    "ADJACENT_MAP",
    # Service
    "FactualResearchService",
    "get_factual_research_service",
    # LLM
    "FactualResearchLLM",
    "get_llm_service",
]
