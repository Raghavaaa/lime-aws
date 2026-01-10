"""
Case Discussion Kernel - V4.2 TCRE Implementation
The kernel decides: side, domain, posture, layer, question, synthesis readiness
"""

import re
import logging
from typing import Optional, List, Tuple
from datetime import datetime

from .models import (
    KernelState,
    KernelOutput,
    TypedSignals,
    DateSignal,
    EvidenceSignals,
    UrgencySignal,
    PartySignal,
    ReliefSignal,
    SideResult,
    SynthesisCheck,
    Side,
    Domain,
    Layer,
    Posture,
    Action,
)
from .patterns import (
    DOMAIN_PATTERNS,
    DEFENDER_PATTERNS,
    ASSERTER_PATTERNS,
    LAYER_INTENTS,
    QUESTION_TEXTS,
    LAW_POINTS,
    DEFAULT_LAW_POINT,
)

logger = logging.getLogger(__name__)


class CaseDiscussionKernel:
    """
    V4.2 Kernel - Pure decision logic.

    Responsibilities:
    - G0 side determination (hard gate)
    - Signal extraction (typed, cumulative)
    - Posture classification (one-time, immutable)
    - Domain detection (one-time, immutable)
    - Layer rotation logic
    - Question selection
    - Synthesis readiness check
    - Law point lookup

    Does NOT:
    - Format output text
    - Enforce word limits
    - Block drift terms
    - Count iterations
    """

    def __init__(self, state: Optional[KernelState] = None):
        self.state = state or KernelState()

    def process(self, user_input: str, iteration: int) -> KernelOutput:
        """
        Main processing function.
        Returns structured output for Shell to format.
        """
        logger.info(f"Kernel processing iteration {iteration}")

        # ═══════════════════════════════════════════════════════════
        # STEP 1: EXTRACT SIGNALS (Always, even if G0 blocked)
        # ═══════════════════════════════════════════════════════════
        new_signals = self.extract_signals(user_input, iteration)
        self.state.signals.merge(new_signals)
        logger.debug(f"Extracted signals: {new_signals}")

        # ═══════════════════════════════════════════════════════════
        # STEP 2: DOMAIN DETECTION (Before G0 - needed for context)
        # ═══════════════════════════════════════════════════════════
        if not self.state.domain_locked:
            domain = self.detect_domain(user_input)
            if domain:
                self.state.domain = domain
                self.state.domain_locked = True
                logger.info(f"Domain locked: {domain}")

        # ═══════════════════════════════════════════════════════════
        # STEP 3: G0 HARD GATE (Side determination)
        # ═══════════════════════════════════════════════════════════
        if not self.state.side_locked:
            side_result = self.determine_side(user_input, new_signals)

            if side_result.determined:
                self.state.side = side_result.side
                self.state.side_locked = True
                logger.info(f"G0 satisfied: side={self.state.side}")
            else:
                # HARD BLOCK - Return immediately
                logger.info("G0 BLOCKED - side not determined")
                return KernelOutput(
                    action=Action.BLOCKED_G0,
                    layer=None,
                    question_intent="side_determination",
                    suggested_question=side_result.question or QUESTION_TEXTS["side_determination"],
                    state=self.state,
                )

        # ═══════════════════════════════════════════════════════════
        # STEP 4: POSTURE LOCK (One-time, immediately after G0)
        # ═══════════════════════════════════════════════════════════
        if not self.state.posture_locked:
            self.state.posture = self.classify_posture()
            self.state.posture_locked = True
            logger.info(f"Posture locked: {self.state.posture}")

        # ═══════════════════════════════════════════════════════════
        # STEP 5: SYNTHESIS READINESS CHECK
        # ═══════════════════════════════════════════════════════════
        synth_check = self.check_synthesis_readiness(iteration)
        if synth_check.ready:
            logger.info(f"Synthesis ready: {synth_check.reason}")
            return KernelOutput(
                action=Action.SYNTHESIS,
                layer=None,
                synthesis_reason=synth_check.reason,
                state=self.state,
            )

        # ═══════════════════════════════════════════════════════════
        # STEP 6: MANDATORY ITERATION INTERCEPTS
        # ═══════════════════════════════════════════════════════════
        if iteration == 5 and not self.state.concern_asked:
            self.state.concern_asked = True
            logger.info("Mandatory CONCERN question at iter 5")
            return KernelOutput(
                action=Action.QUESTION,
                layer=Layer.CONCERN,
                question_intent="biggest_concern",
                suggested_question=QUESTION_TEXTS["biggest_concern"],
                mandatory=True,
                state=self.state,
            )

        if iteration == 6 and not self.state.timeline_asked:
            self.state.timeline_asked = True
            logger.info("Mandatory TIMELINE question at iter 6")
            return KernelOutput(
                action=Action.QUESTION,
                layer=Layer.TIMELINE,
                question_intent="immediate_vs_longterm",
                suggested_question=QUESTION_TEXTS["immediate_vs_longterm"],
                mandatory=True,
                state=self.state,
            )

        # ═══════════════════════════════════════════════════════════
        # STEP 7: LAYER ROTATION QUESTION
        # ═══════════════════════════════════════════════════════════
        next_layer = self.get_next_layer()
        question_intent = self.get_unsatisfied_question(next_layer)

        # If all questions in this layer satisfied, try next layer
        if question_intent is None:
            next_layer = self.get_next_layer(skip=next_layer)
            question_intent = self.get_unsatisfied_question(next_layer)

        # If still no question, use default
        if question_intent is None:
            question_intent = LAYER_INTENTS.get(next_layer, ["what_triggered"])[0]

        self.state.last_layer = next_layer
        self.state.layer_history.append(next_layer)

        logger.info(f"Layer rotation: {next_layer}, intent: {question_intent}")

        # Get base question and enhance with signals
        base_question = QUESTION_TEXTS.get(question_intent, "Please provide more details.")
        enhanced_question = self._enhance_question_with_signals(base_question, question_intent)

        return KernelOutput(
            action=Action.QUESTION,
            layer=next_layer,
            question_intent=question_intent,
            suggested_question=enhanced_question,
            state=self.state,
        )

    def _enhance_question_with_signals(self, base_question: str, intent: str) -> str:
        """
        Enhance question with extracted signals for specificity.
        Makes questions contextual based on what we've learned.
        """
        signals = self.state.signals
        domain = self.state.domain
        side = self.state.side

        # If no signals, return base question
        if not signals or not signals.raw_extractions:
            return base_question

        # Extract key dates
        user_dates = []
        for d in signals.dates:
            if d.precision == 'year':
                user_dates.append(d.value)

        # Trademark prior user - enhance with dates
        if domain == Domain.TRADEMARK and side == Side.DEFENDER:
            if intent == "what_documents" and len(user_dates) >= 2:
                return f"For the period between {user_dates[0]} and {user_dates[1]}, what documentary evidence can you produce - invoices, advertisements, trade records?"

            if intent == "evidence_gaps" and len(user_dates) >= 2:
                return f"Between {user_dates[0]} and {user_dates[1]}, for which specific years do you lack documentary proof?"

            if intent == "proof_available" and len(user_dates) >= 1:
                return f"Starting from {user_dates[0]}, can you produce at least one dated commercial document for each year up to registration?"

        # Property - enhance with possession context
        if domain == Domain.PROPERTY:
            if intent == "evidence_gaps" and len(user_dates) >= 1:
                return f"Since {user_dates[0]}, which elements are missing - written agreement, payment receipts, or possession proof?"

        # Contract - enhance with timeline
        if domain == Domain.CONTRACT:
            if intent == "what_triggered" and len(user_dates) >= 1:
                return f"What specifically happened around {user_dates[0]} that led to the breach claim?"

        # If we have evidence types mentioned, reference them
        if signals.evidence and signals.evidence.types:
            evidence_str = ", ".join(signals.evidence.types[:3])
            if intent == "proof_available":
                return f"Besides the {evidence_str} you mentioned, what other evidence is available?"
            if intent == "evidence_gaps":
                return f"You have {evidence_str}. For which periods or elements do you lack documentation?"

        return base_question

    # ═══════════════════════════════════════════════════════════════════
    # SIGNAL EXTRACTION
    # ═══════════════════════════════════════════════════════════════════

    def extract_signals(self, text: str, iteration: int) -> TypedSignals:
        """Extract typed, structured signals from user input."""
        signals = TypedSignals()
        text_lower = text.lower()

        # Extract dates
        date_patterns = [
            (r'\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b', 'day'),
            (r'\b(\d{4})[/-](\d{1,2})[/-](\d{1,2})\b', 'day'),
            (r'\b(january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{4})\b', 'month'),
            (r'\b(\d{4})\b', 'year'),
            (r'\bsince\s+(\d{4})\b', 'year'),
            (r'\bfrom\s+(\d{4})\b', 'year'),
        ]

        for pattern, precision in date_patterns:
            matches = re.findall(pattern, text_lower)
            for match in matches:
                if isinstance(match, tuple):
                    value = "-".join(str(m) for m in match)
                else:
                    value = match
                signals.dates.append(DateSignal(
                    value=value,
                    precision=precision,
                    extraction_turn=iteration,
                ))

        # Extract evidence types
        evidence_keywords = {
            "invoice": ["invoice", "bill", "receipt"],
            "deed": ["deed", "sale deed", "title deed", "registration"],
            "contract": ["contract", "agreement", "mou"],
            "notice": ["notice", "legal notice", "cease and desist"],
            "letter": ["letter", "correspondence", "email"],
            "certificate": ["certificate", "registration certificate"],
            "record": ["record", "bank statement", "account"],
            "photograph": ["photo", "photograph", "picture"],
        }

        for evidence_type, keywords in evidence_keywords.items():
            for kw in keywords:
                if kw in text_lower:
                    if evidence_type not in signals.evidence.types:
                        signals.evidence.types.append(evidence_type)
                    break

        # Extract urgency
        urgency_patterns = [
            (r'(\d+)\s*days?\s*(to\s+respond|notice\s+period|deadline)', 'notice_period'),
            (r'next\s+hearing\s+on', 'court_date'),
            (r'urgent', 'urgent'),
            (r'immediately', 'immediate'),
        ]

        for pattern, urgency_type in urgency_patterns:
            match = re.search(pattern, text_lower)
            if match:
                days = None
                if match.groups():
                    try:
                        days = int(match.group(1))
                    except (ValueError, IndexError):
                        pass
                signals.urgency = UrgencySignal(
                    days=days,
                    type=urgency_type,
                    source=match.group(0),
                    extraction_turn=iteration,
                )
                break

        # Extract relief/outcome signals
        relief_patterns = {
            "injunction": ["injunction", "stop them", "prevent them"],
            "damages": ["damages", "compensation", "money"],
            "declaration": ["declaration", "declare", "ownership"],
            "possession": ["possession", "evict", "remove"],
            "divorce": ["divorce", "separate", "dissolution"],
            "maintenance": ["maintenance", "alimony", "support"],
        }

        for relief_type, keywords in relief_patterns.items():
            for kw in keywords:
                if kw in text_lower:
                    signals.relief = ReliefSignal(
                        type=relief_type,
                        extraction_turn=iteration,
                    )
                    break
            if signals.relief:
                break

        # Store raw extraction
        signals.raw_extractions[iteration] = [text]

        return signals

    # ═══════════════════════════════════════════════════════════════════
    # SIDE DETERMINATION
    # ═══════════════════════════════════════════════════════════════════

    def determine_side(self, text: str, signals: TypedSignals) -> SideResult:
        """Determine side using universal patterns."""
        text_lower = text.lower()

        # Check defender patterns
        for pattern in DEFENDER_PATTERNS:
            if re.search(pattern, text_lower):
                logger.debug(f"Defender pattern matched: {pattern}")
                return SideResult(determined=True, side=Side.DEFENDER)

        # Check asserter patterns
        for pattern in ASSERTER_PATTERNS:
            if re.search(pattern, text_lower):
                logger.debug(f"Asserter pattern matched: {pattern}")
                return SideResult(determined=True, side=Side.ASSERTER)

        # Build context-aware question
        question = self._build_side_question(signals)
        return SideResult(
            determined=False,
            question=question,
        )

    def _build_side_question(self, signals: TypedSignals) -> str:
        """Build context-aware side question."""
        if signals.urgency and signals.urgency.type == "notice_period":
            return "You mentioned a notice period. Are you defending against a claim made against you, or are you planning to assert a claim?"

        if len(signals.evidence.types) > 0:
            return "Are you using this evidence to defend against an accusation or to assert your own claim?"

        return QUESTION_TEXTS["side_determination"]

    # ═══════════════════════════════════════════════════════════════════
    # DOMAIN DETECTION
    # ═══════════════════════════════════════════════════════════════════

    def detect_domain(self, text: str) -> Optional[Domain]:
        """Detect domain from text using patterns with scoring - V4.2 improved."""
        text_lower = text.lower()

        # Score each domain by number of pattern matches
        domain_scores = {}
        for domain, patterns in DOMAIN_PATTERNS.items():
            score = 0
            for pattern in patterns:
                matches = re.findall(pattern, text_lower)
                if matches:
                    score += len(matches)
            if score > 0:
                domain_scores[domain] = score
                logger.debug(f"Domain {domain} scored {score}")

        # Return highest scoring domain if any matches found
        if domain_scores:
            best_domain = max(domain_scores, key=domain_scores.get)
            logger.info(f"Domain detected: {best_domain} (score: {domain_scores[best_domain]})")
            return best_domain

        return None

    # ═══════════════════════════════════════════════════════════════════
    # POSTURE CLASSIFICATION
    # ═══════════════════════════════════════════════════════════════════

    def classify_posture(self) -> Posture:
        """One-time posture classification."""
        side = self.state.side
        signals = self.state.signals

        # Urgency check
        is_urgent = (
            signals.urgency is not None
            and signals.urgency.days is not None
            and signals.urgency.days <= 30
        )

        # Evidence check
        has_evidence = len(signals.evidence.types) > 0

        # Classification
        if side == Side.DEFENDER:
            return Posture.DEFEND_URGENT if is_urgent else Posture.DEFEND_STRATEGIC

        if side == Side.ASSERTER:
            return Posture.ATTACK_READY if has_evidence else Posture.ATTACK_BUILDING

        return Posture.ANTICIPATE

    # ═══════════════════════════════════════════════════════════════════
    # SYNTHESIS READINESS
    # ═══════════════════════════════════════════════════════════════════

    def check_synthesis_readiness(self, iteration: int) -> SynthesisCheck:
        """Check if ready to synthesize."""

        # Iteration ceiling (iteration 8+)
        if iteration >= 8:
            return SynthesisCheck(ready=True, reason="iteration_ceiling")

        # User completion signal (only if iteration >= 7)
        if self.state.user_completion_signal and iteration >= 7:
            return SynthesisCheck(ready=True, reason="user_signal")

        return SynthesisCheck(ready=False)

    # ═══════════════════════════════════════════════════════════════════
    # LAYER ROTATION
    # ═══════════════════════════════════════════════════════════════════

    def get_next_layer(self, skip: Optional[Layer] = None) -> Layer:
        """Get next layer in rotation - posture-driven per V4.2 spec."""
        # Posture-specific rotations
        POSTURE_ROTATIONS = {
            Posture.DEFEND_URGENT: [Layer.TRIGGER, Layer.EVIDENCE, Layer.POSITION, Layer.OPPONENT],
            Posture.DEFEND_STRATEGIC: [Layer.EVIDENCE, Layer.POSITION, Layer.OPPONENT, Layer.TRIGGER],
            Posture.ATTACK_READY: [Layer.OPPONENT, Layer.POSITION, Layer.EVIDENCE, Layer.TRIGGER],
            Posture.ATTACK_BUILDING: [Layer.EVIDENCE, Layer.TRIGGER, Layer.POSITION, Layer.OPPONENT],
            Posture.ANTICIPATE: [Layer.TRIGGER, Layer.POSITION, Layer.EVIDENCE, Layer.OPPONENT],
        }

        # Get rotation based on posture
        posture = self.state.posture or Posture.ANTICIPATE
        rotation = POSTURE_ROTATIONS.get(posture, POSTURE_ROTATIONS[Posture.ANTICIPATE])

        if self.state.last_layer is None:
            return rotation[0]

        try:
            current_idx = rotation.index(self.state.last_layer)
        except ValueError:
            return rotation[0]

        next_idx = (current_idx + 1) % len(rotation)

        if rotation[next_idx] == skip:
            next_idx = (next_idx + 1) % len(rotation)

        return rotation[next_idx]

    def get_unsatisfied_question(self, layer: Layer) -> Optional[str]:
        """Get question intent not yet satisfied by signals."""
        intents = LAYER_INTENTS.get(layer, [])

        for intent in intents:
            if intent not in self.state.satisfied_intents:
                if not self._intent_satisfied(intent):
                    return intent
                else:
                    self.state.satisfied_intents.append(intent)

        return None

    def _intent_satisfied(self, intent: str) -> bool:
        """Check if question intent is satisfied by signals - distinct conditions per V4.2."""
        signals = self.state.signals
        raw = signals.raw_extractions  # Check what user actually said

        def raw_contains(keywords: list) -> bool:
            """Check if any raw extraction contains any of the keywords."""
            for extractions in raw.values():
                for text in extractions:
                    text_lower = text.lower()
                    for kw in keywords:
                        if kw in text_lower:
                            return True
            return False

        satisfaction_checks = {
            # Trigger layer - each has distinct condition
            "when_it_started": lambda: len(signals.dates) > 0,
            "what_triggered": lambda: raw_contains(["trigger", "started", "began", "noticed", "discovered"]),
            "first_incident": lambda: raw_contains(["first", "initially", "original", "incident"]),

            # Evidence layer - distinct conditions
            "what_documents": lambda: len(signals.evidence.types) > 0,
            "proof_available": lambda: len(signals.evidence.types) >= 2,  # Need 2+ types for "available"
            "evidence_gaps": lambda: len(signals.evidence.gaps) > 0 or raw_contains(["missing", "don't have", "no proof"]),

            # Position layer
            "client_standing": lambda: self.state.side_locked,
            "legal_basis": lambda: self.state.domain_locked,
            "what_relief": lambda: signals.relief is not None,

            # Opponent layer
            "opponent_identity": lambda: len(signals.parties) > 0 or raw_contains(["company", "person", "they", "him", "her", "plaintiff", "defendant"]),
            "opponent_strength": lambda: raw_contains(["strong", "weak", "evidence", "proof", "case"]),
            "opponent_weakness": lambda: raw_contains(["weakness", "problem", "issue", "flaw"]),

            # Hinge questions
            "biggest_concern": lambda: self.state.concern_asked,
            "immediate_vs_longterm": lambda: self.state.timeline_asked,
        }

        checker = satisfaction_checks.get(intent)
        if checker:
            return checker()

        return False

    # ═══════════════════════════════════════════════════════════════════
    # LAW POINT LOOKUP
    # ═══════════════════════════════════════════════════════════════════

    def get_law_point(self):
        """Get law point for synthesis."""
        domain = self.state.domain or Domain.GENERAL
        side = self.state.side or Side.DEFENDER

        key = (domain, side)
        return LAW_POINTS.get(key, DEFAULT_LAW_POINT)
