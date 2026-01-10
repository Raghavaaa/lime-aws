"""
Factual Legal Research V3 - Algorithm Implementations

9 Core Algorithms:
1. Query Intent Classification
2. Answer Frame Lock
3. Source Verification Protocol
4. Length & Transition Governor
5. Abstention & Conflict Resolution
6. Domain Router
7. Query Scope Boundary
8. Conversation Carryover (30-point logic)
9. Three Follow-Up Generator
"""

import re
from typing import List, Dict, Tuple, Optional
from .models import (
    QueryType, LegalDomain, FollowUpType,
    ConversationAnchor, FollowUp, ValidationResult
)


# ============================================================================
# ALGORITHM CONSTANTS
# ============================================================================

QUERY_MARKERS = {
    "binary": ["does", "can", "is", "whether", "eligible", "maintainable",
               "allowed", "permitted", "valid", "possible"],
    "factual": ["what", "which", "who", "where", "threshold", "limit", "amount"],
    "process": ["how", "steps", "procedure", "process", "method"],
    "temporal": ["when", "timeline", "deadline", "limitation", "period"]
}

CONTINUATION_MARKERS = [
    "what to do", "what next", "then", "then what",
    "if denied", "if rejected", "if granted",
    "it's", "its", "that", "this", "the same",
    "and", "but", "however", "also"
]

STAGE_MARKERS = {
    "denied": "rejected",
    "rejected": "rejected",
    "granted": "granted",
    "filed": "pending",
    "HC": "HC_level",
    "High Court": "HC_level",
    "SC": "SC_level",
    "Supreme Court": "SC_level",
    "SLP": "SLP_filed",
    "appeal": "appeal_pending"
}

DOMAINS = {
    "IBC": ["insolvency", "CIRP", "NCLT", "creditor", "Section 7", "Section 9", "resolution"],
    "TRADEMARK": ["trademark", "passing off", "mark", "brand", "infringement", "TM"],
    "CRIMINAL": ["IPC", "CrPC", "bail", "FIR", "arrest", "custody", "498A", "criminal"],
    "FAMILY": ["divorce", "maintenance", "custody", "HMA", "dowry", "matrimonial"],
    "CIVIL": ["suit", "CPC", "decree", "injunction", "damages", "civil"],
    "CONSTITUTIONAL": ["Article", "writ", "fundamental right", "PIL", "constitution"],
    "PROPERTY": ["land", "title", "deed", "possession", "mutation", "property"],
    "CORPORATE": ["company", "director", "shareholder", "Companies Act", "ROC"],
    "LABOUR": ["termination", "gratuity", "PF", "Industrial Disputes", "labour"],
    "TAXATION": ["GST", "Income Tax", "assessment", "demand", "tax"]
}

BANNED_PHRASES = [
    # Jargon
    "procedural posture", "substantive framework", "hinge issue",
    "jurisdictional pathway", "determinative factor", "strategic implication",
    # Preambles
    "Thank you", "I understand", "Let me help", "To answer your query",
    "Based on my analysis", "In conclusion", "Feel free to",
    "It's important to note", "First, we must understand",
    "provides a comprehensive framework", "crucial to understand",
    # Abstract filler
    "significant insolvency", "substantive matters", "dynamic tool",
    "policy calibration", "stakeholders should"
]

WRONG_STARTERS = {
    "BINARY": ["To understand", "The framework", "Historically", "The background"],
    "FACTUAL": ["Let's discuss", "The doctrine", "Strategically", "The context"],
    "PROCESS": ["Before we begin", "The theory", "In principle", "Fundamentally"]
}

WORD_LIMITS = {
    "BINARY": {"target": 200, "max": 300},
    "FACTUAL": {"target": 100, "max": 150},
    "PROCESS": {"target": 250, "max": 350},
    "TEMPORAL": {"target": 200, "max": 300},
    "IMPLICIT_BINARY": {"target": 250, "max": 350}
}

ADJACENT_MAP = {
    "bail": ["anticipatory bail", "regular bail", "default bail", "interim bail"],
    "CIRP": ["pre-pack", "liquidation", "settlement", "OTS"],
    "threshold": ["calculation method", "aggregation", "exemptions"],
    "trademark": ["passing off", "rectification", "infringement", "opposition"],
    "divorce": ["maintenance", "custody", "property division", "alimony"],
    "limitation": ["condonation", "acknowledgment", "fresh accrual", "Section 5"],
    "FIR": ["quashing", "anticipatory bail", "chargesheet", "closure report"],
    "appeal": ["SLP", "review", "curative", "recall"],
    "injunction": ["temporary", "permanent", "mandatory", "prohibitory"],
    "498A": ["quashing", "bail", "compromise", "mediation"]
}

SOLUTION_TEMPLATES = {
    "rejected": "What are the options after rejection?",
    "HC_rejected": "How to approach Supreme Court after HC rejection?",
    "HC_level": "What are the next steps at High Court level?",
    "granted": "What conditions typically apply?",
    "pending": "How to expedite the pending matter?",
    "filed": "What is the expected timeline?",
    "default": "What is the immediate next step?"
}

EXTENDED_TEMPLATES = {
    "BINARY": "What are the exceptions to this?",
    "FACTUAL": "How has this changed recently?",
    "PROCESS": "What if a step is missed or delayed?",
    "TEMPORAL": "Can the deadline be extended?",
    "IMPLICIT_BINARY": "What factors affect this determination?"
}


# ============================================================================
# ALGORITHM 1: Query Intent Classification
# ============================================================================

def classify_query_intent(query: str) -> QueryType:
    """
    Detect answer structure from vocabulary patterns.

    Returns:
        QueryType enum indicating the type of query
    """
    lower_query = query.lower()

    # Check markers in order of specificity
    for marker in QUERY_MARKERS["binary"]:
        if marker in lower_query:
            return QueryType.BINARY

    for marker in QUERY_MARKERS["factual"]:
        if marker in lower_query:
            return QueryType.FACTUAL

    for marker in QUERY_MARKERS["process"]:
        if marker in lower_query:
            return QueryType.PROCESS

    for marker in QUERY_MARKERS["temporal"]:
        if marker in lower_query:
            return QueryType.TEMPORAL

    # Implicit binary if contains numbers/amounts
    if re.search(r'\d+', query):
        return QueryType.IMPLICIT_BINARY

    return QueryType.FACTUAL


def extract_specific_points(query: str) -> Dict[str, List[str]]:
    """Extract numbers, dates, sections, parties from query."""
    return {
        "numbers": re.findall(r'\b\d+(?:,\d+)*(?:\.\d+)?\b', query),
        "dates": re.findall(r'\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b', query),
        "sections": re.findall(r'\bSection\s+\d+[A-Z]?\b', query, re.IGNORECASE),
        "parties": re.findall(r'\b(?:plaintiff|defendant|petitioner|respondent|appellant)\b', query, re.IGNORECASE),
        "documents": re.findall(r'\b(?:FIR|chargesheet|plaint|written statement|affidavit)\b', query, re.IGNORECASE)
    }


# ============================================================================
# ALGORITHM 2: Answer Frame Lock
# ============================================================================

def validate_first_token(response: str, query_type: QueryType) -> Tuple[bool, str]:
    """
    Validate that response starts with correct token based on query type.

    Returns:
        Tuple of (is_valid, issue_message)
    """
    first_word = response.split()[0] if response.split() else ""

    if query_type in [QueryType.BINARY, QueryType.IMPLICIT_BINARY]:
        valid_starters = ["Yes.", "Yes,", "No.", "No,", "Depends.", "Depends,"]
        if not any(first_word.startswith(s.rstrip('.,')) for s in valid_starters):
            return False, f"Binary query should start with Yes/No/Depends, got: {first_word}"

    if query_type == QueryType.FACTUAL:
        invalid_starters = ["The", "A", "To", "In", "It", "This"]
        if first_word in invalid_starters:
            return False, f"Factual query should not start with: {first_word}"

    return True, ""


def validate_no_jargon(response: str) -> ValidationResult:
    """
    Check response for banned jargon phrases.

    Returns:
        ValidationResult with issues found
    """
    issues = []
    for phrase in BANNED_PHRASES:
        if phrase.lower() in response.lower():
            issues.append(f"Contains banned phrase: '{phrase}'")

    return ValidationResult(
        is_valid=len(issues) == 0,
        issues=issues,
        cleaned_content=response
    )


def validate_transitions(response: str, query_type: QueryType) -> Tuple[bool, List[str]]:
    """
    Validate paragraph transitions are appropriate.

    Returns:
        Tuple of (is_valid, list of issues)
    """
    issues = []
    wrong_starts = WRONG_STARTERS.get(query_type.value, [])

    paragraphs = response.split('\n\n')
    for i, para in enumerate(paragraphs):
        for wrong in wrong_starts:
            if para.strip().startswith(wrong):
                issues.append(f"Paragraph {i+1} starts with wrong transition: '{wrong}'")

    return len(issues) == 0, issues


def clean_response(response: str, query_type: QueryType) -> str:
    """
    Clean response by removing jargon and fixing issues.

    Returns:
        Cleaned response string
    """
    cleaned = response

    # Remove banned phrases
    for phrase in BANNED_PHRASES:
        cleaned = re.sub(re.escape(phrase), '', cleaned, flags=re.IGNORECASE)

    # Clean up extra whitespace
    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned)
    cleaned = re.sub(r'  +', ' ', cleaned)
    cleaned = cleaned.strip()

    return cleaned


# ============================================================================
# ALGORITHM 3: Source Verification Protocol
# ============================================================================

def citation_required(query_count: int) -> bool:
    """
    Determine if citation is required based on query count.
    Rule: Odd queries (1,3,5...) require citation.

    Returns:
        True if citation required
    """
    return query_count % 2 == 1


def format_citation(case_name: str, court: str, year: int, ratio: str) -> str:
    """Format a judgment citation in standard form."""
    return f"{ratio} - {case_name} ({court}, {year})"


# ============================================================================
# ALGORITHM 4: Length & Transition Governor
# ============================================================================

def get_word_limits(query_type: QueryType) -> Dict[str, int]:
    """Get word limits for query type."""
    return WORD_LIMITS.get(query_type.value, WORD_LIMITS["FACTUAL"])


def enforce_length(response: str, query_type: QueryType) -> str:
    """
    Enforce word length limits.

    Returns:
        Potentially truncated response
    """
    limits = get_word_limits(query_type)
    words = response.split()

    if len(words) > limits["max"]:
        # Truncate at sentence boundary near limit
        truncated_words = words[:limits["max"]]
        truncated = ' '.join(truncated_words)

        # Find last sentence end
        last_period = max(
            truncated.rfind('.'),
            truncated.rfind('?'),
            truncated.rfind('!')
        )

        if last_period > len(truncated) * 0.7:
            return truncated[:last_period + 1]
        return truncated + "..."

    return response


# ============================================================================
# ALGORITHM 5: Abstention & Conflict Resolution
# ============================================================================

def check_abstention(
    query: str,
    has_holdings: bool,
    holdings_conflict: bool
) -> Tuple[bool, Optional[str]]:
    """
    Check if abstention is required.

    Returns:
        Tuple of (should_abstain, abstention_message)
    """
    if not has_holdings:
        return True, "Unable to verify with authoritative sources. Please provide more specific details."

    if holdings_conflict:
        return False, None  # Don't abstain, present split view

    return False, None


def format_split_view(holdings: List[Dict]) -> str:
    """Format conflicting holdings as split view."""
    if len(holdings) < 2:
        return ""

    parts = ["Depends. Authorities conflict:\n"]
    for i, h in enumerate(holdings[:2]):
        view = "A" if i == 0 else "B"
        parts.append(f"\nView {view}: {h.get('case_name')} ({h.get('court')}, {h.get('year')}): {h.get('ratio')}")

    parts.append("\n\nOutcome depends on: [specific factual circumstances]")
    return "".join(parts)


# ============================================================================
# ALGORITHM 6: Domain Router
# ============================================================================

def detect_domain(query: str) -> LegalDomain:
    """
    Detect legal domain from query.

    Returns:
        LegalDomain enum
    """
    lower_query = query.lower()
    max_score = 0
    detected_domain = LegalDomain.GENERAL

    for domain, keywords in DOMAINS.items():
        score = sum(1 for k in keywords if k.lower() in lower_query)
        if score > max_score:
            max_score = score
            detected_domain = LegalDomain(domain)

    return detected_domain


def check_domain_drift(response: str, primary_domain: LegalDomain) -> List[str]:
    """
    Check if response drifts into other domains.

    Returns:
        List of drift warnings
    """
    warnings = []
    lower_response = response.lower()

    for domain, keywords in DOMAINS.items():
        if domain != primary_domain.value and domain != "GENERAL":
            for keyword in keywords:
                if keyword.lower() in lower_response:
                    warnings.append(f"Response mentions {domain} keyword: {keyword}")
                    break

    return warnings


# ============================================================================
# ALGORITHM 7: Query Scope Boundary
# ============================================================================

EXTENDED_MARKERS = [
    "aimed at", "goal is", "purpose", "to prevent", "to ensure",
    "may be revised", "discussion about", "future", "indexing",
    "underscores", "significant", "dynamic tool", "calibration"
]

def enforce_scope(response: str, explicitly_asks_extended: bool = False) -> str:
    """
    Remove extended scope content unless explicitly requested.

    Returns:
        Scoped response
    """
    if explicitly_asks_extended:
        return response

    sentences = re.split(r'(?<=[.!?])\s+', response)
    filtered = []

    for sentence in sentences:
        has_extended = any(marker in sentence.lower() for marker in EXTENDED_MARKERS)
        if not has_extended:
            filtered.append(sentence)

    return ' '.join(filtered)


# ============================================================================
# ALGORITHM 8: Conversation Carryover (30-point logic)
# ============================================================================

def is_continuation(query: str, has_anchor: bool) -> bool:
    """
    Detect if query is a continuation of previous topic.

    Points 6-12: Continuation detection logic
    """
    if not has_anchor:
        return False

    lower_query = query.lower()
    marker_count = sum(1 for m in CONTINUATION_MARKERS if m in lower_query)

    # Check if query has complete legal subject
    has_full_subject = any(
        keyword.lower() in lower_query
        for keywords in DOMAINS.values()
        for keyword in keywords
    )

    # Point 11: Confidence threshold
    if marker_count >= 2:
        return True  # Definitely continuation
    elif marker_count == 1 and not has_full_subject:
        return True  # Probable continuation

    return False


def resolve_query(query: str, anchor: ConversationAnchor) -> str:
    """
    Resolve pronouns and inject context from anchor.

    Points 13-18: Resolution logic
    """
    if not anchor.topic:
        return query

    resolved = query

    # Point 13: Pronoun replacement
    resolved = re.sub(r"\bit's\b", anchor.topic, resolved, flags=re.IGNORECASE)
    resolved = re.sub(r"\bits\b", f"{anchor.topic}'s", resolved, flags=re.IGNORECASE)
    resolved = re.sub(r"\bthat\b", anchor.topic, resolved, flags=re.IGNORECASE)

    # Point 14: Subject injection
    lacks_subject = not any(
        keyword.lower() in resolved.lower()
        for keywords in DOMAINS.values()
        for keyword in keywords
    )

    if lacks_subject and anchor.topic:
        resolved = f"{resolved} regarding {anchor.topic}"

    # Point 15: Stage append
    if anchor.stage:
        resolved = f"{resolved} at {anchor.stage} stage"

    return resolved


def update_anchor(
    query: str,
    prev_anchor: ConversationAnchor,
    is_continuation_query: bool
) -> ConversationAnchor:
    """
    Update conversation anchor with new information.

    Points 19-24: Update rules
    """
    new_anchor = ConversationAnchor(
        topic=prev_anchor.topic,
        stage=prev_anchor.stage,
        key_facts=list(prev_anchor.key_facts),
        absent=list(prev_anchor.absent),
        query_count=prev_anchor.query_count + 1
    )

    # Point 19: Topic update
    if not is_continuation_query:
        words = query.lower().split()
        legal_terms = [t.lower() for keywords in DOMAINS.values() for t in keywords]
        topic_words = [w for w in words if w in legal_terms or len(w) > 4]
        if topic_words:
            new_anchor.topic = " ".join(topic_words[:4])

    # Point 20: Stage update
    for marker, stage in STAGE_MARKERS.items():
        if marker.lower() in query.lower():
            new_anchor.stage = stage
            break

    # Point 21: Facts update (append-only)
    new_facts = re.findall(r'\b(Section \d+[A-Z]?|Article \d+|Rs\.? [\d,]+|[A-Z]{2,})\b', query)
    new_anchor.key_facts = list(set(new_anchor.key_facts + new_facts))

    return new_anchor


def check_reset_triggers(query: str) -> bool:
    """
    Check if query contains reset triggers.

    Point 23: Reset triggers
    """
    reset_phrases = ["new question", "different topic", "forget previous", "start fresh"]
    lower_query = query.lower()
    return any(phrase in lower_query for phrase in reset_phrases)


# ============================================================================
# ALGORITHM 9: Three Follow-Up Generator
# ============================================================================

def generate_followups(
    query: str,
    query_type: QueryType,
    anchor: ConversationAnchor
) -> List[FollowUp]:
    """
    Generate three contextual follow-up questions.

    Types:
    1. EXTENDED - Goes deeper into current topic
    2. ADJACENT - Related legal provision
    3. SOLUTION - Actionable next step
    """
    followups = []

    # Follow-up 1: Extended Scope
    extended_q = EXTENDED_TEMPLATES.get(query_type.value, "What are the exceptions?")
    followups.append(FollowUp(type=FollowUpType.EXTENDED, question=extended_q))

    # Follow-up 2: Adjacent Concept
    adjacent_q = "What related provisions should be considered?"
    if anchor.topic:
        for topic_key, adjacent_concepts in ADJACENT_MAP.items():
            if topic_key.lower() in anchor.topic.lower():
                # Pick first adjacent not in key_facts
                for concept in adjacent_concepts:
                    if concept not in anchor.key_facts:
                        adjacent_q = f"What about {concept} in this context?"
                        break
                break
    followups.append(FollowUp(type=FollowUpType.ADJACENT, question=adjacent_q))

    # Follow-up 3: Solution Oriented
    stage = anchor.stage or "default"
    solution_q = SOLUTION_TEMPLATES.get(stage, SOLUTION_TEMPLATES["default"])
    if anchor.topic and "rejection" in solution_q:
        solution_q = solution_q.replace("rejection", f"{anchor.topic} rejection")
    followups.append(FollowUp(type=FollowUpType.SOLUTION, question=solution_q))

    return followups
