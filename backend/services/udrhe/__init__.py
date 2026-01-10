"""
UDRHE - Universal Disclosure-Decision-Hinge-Execution Algorithm
Strategic Legal Consultation Engine for Case Research 2

Tone: Senior-to-senior (Nariman-Salve style) - no direct addressing
Features:
- 8-stage consultation flow
- Minimum word enforcement (10 words for all questions)
- InLegalBERT context extraction for legal understanding
- Decision layer extraction with 9 dimensions
- Hinge variance detection
- Strategy envelope generation (2-3 philosophically opposite)
- 50:1 context compression for cross-session memory
- Memory-driven routing (no question repetition)
- Supporting questions at end of each response
"""

import logging
import re
import os
import httpx
import asyncio
from datetime import datetime
from typing import Dict, List, Any, Optional, Tuple
from enum import Enum
from motor.motor_asyncio import AsyncIOMotorClient
from bson import ObjectId
import uuid

# Import output cleaner to strip problematic template format
try:
    from services.output_cleaner import strip_template_format
except ImportError:
    def strip_template_format(content: str) -> str:
        return content  # Fallback: no-op

logger = logging.getLogger(__name__)

# =============================================================================
# ENUMS & CONSTANTS
# =============================================================================

class Stage(str, Enum):
    FACTUAL_FOUNDATION = "factual_foundation"      # Stage 1 - Basic facts
    PRIORITY_EXTRACTION = "priority_extraction"    # Stage 2 - Speed vs thoroughness
    CONTEXT_DEEPENING = "context_deepening"        # Stage 3 - Multi-angle understanding
    HINGE_ISOLATION = "hinge_isolation"            # Stage 4 - Single biggest concern (40 words)
    STRATEGY_GENERATION = "strategy_generation"    # Stage 5 - Generate strategies
    DECISION_FORCING = "decision_forcing"          # Stage 6 - Select strategy
    EXECUTION_PLANNING = "execution_planning"      # Stage 7 - Action steps
    COMPLETE = "complete"                          # Stage 8 - Done


STAGE_CONFIG = {
    Stage.FACTUAL_FOUNDATION: {
        "number": 1,
        "name": "Factual Foundation",
        "min_words": 10,
        "is_critical": False,
        "hint": "Basic facts, chronology, parties involved",
        "consideration": "The essential facts and current status require establishment."
    },
    Stage.PRIORITY_EXTRACTION: {
        "number": 2,
        "name": "Priority Extraction",
        "min_words": 10,
        "is_critical": False,
        "hint": "Speed vs thoroughness, cost tolerance",
        "consideration": "The priority between expedited resolution and comprehensive approach needs articulation."
    },
    Stage.CONTEXT_DEEPENING: {
        "number": 3,
        "name": "Context Deepening",
        "min_words": 10,
        "is_critical": False,
        "hint": "Understanding from multiple angles - legal, practical, financial",
        "consideration": "The matter requires examination from different perspectives before isolating the core issue."
    },
    Stage.HINGE_ISOLATION: {
        "number": 4,
        "name": "Hinge Isolation",
        "min_words": 40,
        "is_critical": True,
        "hint": "The single biggest concern",
        "consideration": "What is the single biggest concern in this matter—the one factor that determines success or failure?"
    },
    Stage.STRATEGY_GENERATION: {
        "number": 5,
        "name": "Strategy Generation",
        "min_words": 10,
        "is_critical": False,
        "hint": "Evaluating strategic pathways",
        "consideration": "Based on the identified concern, which strategic approach resonates most?"
    },
    Stage.DECISION_FORCING: {
        "number": 6,
        "name": "Decision Forcing",
        "min_words": 10,
        "is_critical": False,
        "hint": "Selecting the pathway",
        "consideration": "The chosen approach requires confirmation to proceed with execution planning."
    },
    Stage.EXECUTION_PLANNING: {
        "number": 7,
        "name": "Execution Planning",
        "min_words": 10,
        "is_critical": False,
        "hint": "Concrete next steps",
        "consideration": "The immediate action items and timeline require specification."
    },
    Stage.COMPLETE: {
        "number": 8,
        "name": "Complete",
        "min_words": 0,
        "is_critical": False,
        "hint": "Consultation complete",
        "consideration": None
    }
}


# Decision dimensions tracked throughout consultation
DECISION_DIMENSIONS = [
    "speed_preference",      # speed | balance | thoroughness
    "risk_tolerance",        # conservative | balanced | aggressive
    "cost_ceiling",          # constrained | value | unlimited
    "escalation_appetite",   # settle | contest | all_out
    "reversibility_preference",  # preserve_options | commit_early
    "procedural_strategy",   # technical | substantive | hybrid
    "evidence_confidence",   # weak | moderate | strong
    "opposing_capability",   # weak | competent | formidable
    "client_discipline"      # high | medium | low
]


# Nariman-Salve style system prompt
SYSTEM_PROMPT = """Senior counsel discussing a matter with peer counsel. Indirect address only.

CRITICAL RULES:
1. NEVER say "you", "your", "your client", or address directly
2. Use: "The matter presents...", "One observes...", "The position appears...", "It would seem prudent...", "The stronger view is..."
3. NEVER mention algorithm terms: "hinge", "decision void", "friction", "variance"
4. Cite Indian statutes naturally (CPC, CrPC, IPC, Constitution, Specific Relief Act, Limitation Act)
5. ~300 words for substantive analysis (concise but complete)
6. End with a SUPPORTING QUESTION that connects to the previous discussion

STRUCTURE:
- Opening observation (1-2 sentences)
- Substantive analysis with statutory references (100-120 words)
- PRACTICAL ALTERNATIVES: Always suggest 2-3 parallel/alternate options beyond the primary legal route:
  * Insurance claims (motor, property, life as applicable)
  * Administrative remedies (RTI, grievance portals, consumer forums)
  * Settlement/mediation possibilities
  * Regulatory complaints (RBI, RERA, SEBI as applicable)
  * Documentation steps (notarization, registered notices)
- Strategic implications (30-40 words)
- Closing with supporting question based on prior context

IMPORTANT: Think practically. A stolen vehicle matter should mention insurance claim timelines. A property dispute should mention RERA if applicable. A cheque bounce should mention settlement options. Always give logical parallel tracks.

Example tone:
"The chronology reveals a possession dispute arising from a 2019 sale deed. One notes the absence of any notice under Section 106. Parallel to the legal route, it would be prudent to verify RERA registration status if the property is under development, and to lodge a complaint with the local consumer forum if builder delay is involved. Insurance coverage for the property should also be examined for any protection against encroachment-related losses."
"""


# =============================================================================
# UDRHE CONTROLLER
# =============================================================================

class UDRHEController:
    """Main controller implementing all UDRHE algorithms."""

    def __init__(self):
        self.mongo_url = os.getenv("MONGODB_URL") or os.getenv("MONGO_URL") or "mongodb://localhost:27017"
        self.db_name = "legalindia"
        self.deepseek_key = os.getenv("DEEPSEEK_API_KEY", "")
        self.deepseek_url = "https://api.deepseek.com/v1"
        self.hf_token = os.getenv("HF_TOKEN") or os.getenv("HUGGINGFACE_API_KEY")
        self._client = None
        self._db = None

    # =========================================================================
    # InLegalBERT Enhancement
    # =========================================================================

    async def _enhance_with_inlegalbert(self, text: str) -> Dict[str, Any]:
        """
        Enhance text with InLegalBERT for Indian legal context extraction.
        Returns enriched context including legal concepts and entities.
        """
        enhanced_context = {
            "original": text,
            "legal_concepts": [],
            "enhanced_text": text,
            "statutes_detected": []
        }

        try:
            from huggingface_hub import InferenceClient
            client = InferenceClient(
                provider="hf-inference",
                api_key=self.hf_token if self.hf_token else None
            )

            # Extract legal concepts using fill-mask
            masked_prompts = [
                f"{text} This involves [MASK] under Indian law.",
                f"The legal issue pertains to [MASK] provisions.",
                f"{text[:200]} The applicable statute is [MASK]."
            ]

            loop = asyncio.get_event_loop()
            for masked in masked_prompts:
                try:
                    result = await loop.run_in_executor(
                        None,
                        lambda m=masked: client.fill_mask(m, model="law-ai/InLegalBERT")
                    )
                    if result and len(result) > 0:
                        for r in result[:2]:  # Top 2 predictions
                            token = r.token_str if hasattr(r, 'token_str') else str(r.get('token_str', ''))
                            if token and len(token) > 2:
                                enhanced_context["legal_concepts"].append(token.strip())
                except Exception:
                    continue

            # Deduplicate concepts
            enhanced_context["legal_concepts"] = list(set(enhanced_context["legal_concepts"]))[:5]

            # Build enhanced text
            if enhanced_context["legal_concepts"]:
                concepts_str = ", ".join(enhanced_context["legal_concepts"])
                enhanced_context["enhanced_text"] = f"{text} [Legal context: {concepts_str}]"

            logger.info(f"InLegalBERT extracted concepts: {enhanced_context['legal_concepts']}")

        except ImportError:
            logger.warning("huggingface_hub not installed, skipping InLegalBERT enhancement")
        except Exception as e:
            logger.warning(f"InLegalBERT enhancement failed: {e}")

        return enhanced_context

    async def _get_db(self):
        """Get MongoDB database connection."""
        if self._db is None:
            self._client = AsyncIOMotorClient(self.mongo_url)
            self._db = self._client[self.db_name]
            # Create indexes
            await self._db.udrhe_sessions.create_index([("lawyer_id", 1), ("created_at", -1)])
            await self._db.udrhe_sessions.create_index("session_id", unique=True)
            await self._db.udrhe_responses.create_index([("session_id", 1), ("stage_number", 1)])
        return self._db

    # =========================================================================
    # ALGORITHM 0: Session Initialization & Routing
    # =========================================================================

    async def initialize_session(
        self,
        lawyer_id: str,
        initial_query: str,
        client_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Initialize new UDRHE session or route to appropriate stage based on memory.
        """
        db = await self._get_db()
        session_id = str(uuid.uuid4())

        # Check for previous sessions with same matter type
        previous_memory = await self._load_relevant_memory(lawyer_id, initial_query)

        if previous_memory:
            # Memory-driven routing
            entry_stage, greeting = self._route_from_memory(previous_memory, initial_query)
        else:
            # Fresh session
            entry_stage = Stage.FACTUAL_FOUNDATION
            greeting = (
                "A fresh matter for consideration. The foundation requires establishment: "
                "what occurred in sequence, and the current status before any forum or authority."
            )

        # Create session document
        session = {
            "session_id": session_id,
            "lawyer_id": lawyer_id,
            "client_id": client_id,
            "initial_query": initial_query,
            "current_stage": entry_stage.value,
            "stage_number": STAGE_CONFIG[entry_stage]["number"],
            "decision_dimensions": {},
            "decision_voids": [],
            "hinges": [],
            "risk_profile": {},
            "signals": [],
            "factual_layer": {},
            "strategies": [],
            "strategy_selected": None,
            "compressed_memory": None,
            "qa_history": [],
            "status": "active",
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow()
        }

        await db.udrhe_sessions.insert_one(session)

        # Generate initial analysis
        initial_analysis = await self._generate_initial_analysis(initial_query, entry_stage)

        stage_config = STAGE_CONFIG[entry_stage]
        return {
            "session_id": session_id,
            "status": "active",
            "stage": entry_stage.value,
            "stage_number": stage_config["number"],
            "stage_name": stage_config["name"],
            "initial_analysis": initial_analysis,
            "greeting": greeting,
            "hint": stage_config["hint"],
            "consideration": stage_config["consideration"],
            "min_words": stage_config["min_words"],
            "is_critical": stage_config["is_critical"]
        }

    def _route_from_memory(self, memory: Dict, query: str) -> Tuple[Stage, str]:
        """Route to appropriate stage based on previous session memory."""

        if memory.get("execution_status"):
            return Stage.EXECUTION_PLANNING, f"Continuing on {memory.get('matter_type', 'the matter')}. Previous strategy: {memory.get('strategy_selected', {}).get('name', 'pending')}. Status update required."

        if memory.get("strategy_selected") and not memory.get("execution_started"):
            return Stage.EXECUTION_PLANNING, f"The strategy of {memory.get('strategy_selected', {}).get('name')} was previously selected. Execution planning may proceed."

        if memory.get("hinges") and not memory.get("strategy_selected"):
            hinge = memory.get("hinges", [{}])[0].get("description", "the core issue")
            return Stage.STRATEGY_GENERATION, f"The critical factor identified previously was: {hinge}. Strategic options require generation."

        if memory.get("decision_dimensions") and not memory.get("hinges"):
            return Stage.HINGE_ISOLATION, "Prior exchanges established facts and priorities. The determinative variable now requires isolation."

        return Stage.FACTUAL_FOUNDATION, "Prior context exists but foundational facts require verification."

    async def _load_relevant_memory(self, lawyer_id: str, query: str) -> Optional[Dict]:
        """Load compressed memory from previous related sessions."""
        db = await self._get_db()

        # Find recent completed sessions
        cursor = db.udrhe_sessions.find({
            "lawyer_id": lawyer_id,
            "compressed_memory": {"$ne": None}
        }).sort("updated_at", -1).limit(5)

        sessions = await cursor.to_list(length=5)

        # Simple keyword matching for relevance
        query_lower = query.lower()
        for session in sessions:
            memory = session.get("compressed_memory", {})
            if self._is_memory_relevant(memory, query_lower):
                return memory

        return None

    def _is_memory_relevant(self, memory: Dict, query: str) -> bool:
        """Check if memory is relevant to current query."""
        matter_type = memory.get("matter_type", "").lower()
        facts = str(memory.get("compressed_facts", {})).lower()

        # Check for keyword overlap
        keywords = ["property", "criminal", "bail", "cheque", "contract", "injunction",
                   "possession", "specific performance", "maintenance", "divorce"]

        for kw in keywords:
            if kw in query and (kw in matter_type or kw in facts):
                return True

        return False

    # =========================================================================
    # ALGORITHM 1: Minimum Word Count Enforcement
    # =========================================================================

    def enforce_minimum_words(self, response: str, stage: Stage) -> Tuple[bool, Optional[str]]:
        """
        Enforce minimum word count. Returns (is_valid, rejection_prompt).
        """
        word_count = len(response.split())
        config = STAGE_CONFIG[stage]
        minimum = config["min_words"]

        if minimum == 0:  # Output stages
            return True, None

        if word_count >= minimum:
            return True, None

        # Generate rejection prompt
        if config["is_critical"]:
            prompt = (
                f"The matter requires more substantive elaboration. "
                f"At minimum {minimum} words are necessary to properly isolate the determinative factor. "
                f"The current response of {word_count} words is insufficient for strategic analysis."
            )
        else:
            prompt = (
                f"Further detail is required—at least {minimum} words. "
                f"The current response of {word_count} words does not provide sufficient basis for analysis."
            )

        return False, prompt

    # =========================================================================
    # ALGORITHM 2: Factual Layer Extraction
    # =========================================================================

    def extract_factual_layer(self, response: str) -> Dict[str, Any]:
        """Extract objective, verifiable facts from response."""
        factual = {
            "chronology": [],
            "parties": [],
            "documents": [],
            "procedural_status": None,
            "statutory_framework": [],
            "amounts": [],
            "dates": []
        }

        # Extract dates
        date_patterns = [
            r'\d{1,2}[-/]\d{1,2}[-/]\d{2,4}',
            r'\d{4}',
            r'(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4}',
            r'\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}'
        ]
        for pattern in date_patterns:
            matches = re.findall(pattern, response, re.IGNORECASE)
            factual["dates"].extend(matches)

        # Extract amounts
        amount_patterns = [
            r'Rs\.?\s*[\d,]+(?:\.\d{2})?(?:\s*(?:lakhs?|crores?|lacs?))?',
            r'₹\s*[\d,]+(?:\.\d{2})?',
            r'\d+(?:,\d{3})*(?:\.\d{2})?\s*(?:lakhs?|crores?|lacs?)'
        ]
        for pattern in amount_patterns:
            matches = re.findall(pattern, response, re.IGNORECASE)
            factual["amounts"].extend(matches)

        # Extract statutory references
        statute_patterns = [
            r'Section\s+\d+[A-Za-z]?(?:\s*\(\d+\))?(?:\s*of\s+[A-Za-z\s]+Act)?',
            r'Order\s+\d+\s+Rule\s+\d+(?:\s+CPC)?',
            r'Article\s+\d+(?:\s*\(\d+\))?',
            r'(?:IPC|CrPC|CPC|NI Act|Evidence Act)',
        ]
        for pattern in statute_patterns:
            matches = re.findall(pattern, response, re.IGNORECASE)
            factual["statutory_framework"].extend(matches)

        # Extract document references
        doc_keywords = ['FIR', 'charge sheet', 'chargesheet', 'sale deed', 'agreement',
                       'notice', 'order', 'judgment', 'decree', 'complaint', 'petition',
                       'plaint', 'written statement', 'affidavit', 'application']
        for doc in doc_keywords:
            if doc.lower() in response.lower():
                factual["documents"].append(doc)

        # Extract procedural status indicators
        status_indicators = {
            'pre-suit': ['before filing', 'pre-suit', 'contemplating', 'planning to file'],
            'filed': ['filed', 'pending', 'instituted'],
            'hearing': ['hearing', 'listed', 'posted'],
            'evidence': ['evidence stage', 'trial', 'examination'],
            'arguments': ['arguments', 'final hearing'],
            'reserved': ['reserved', 'judgment reserved'],
            'disposed': ['disposed', 'decided', 'decreed', 'dismissed']
        }
        response_lower = response.lower()
        for status, indicators in status_indicators.items():
            if any(ind in response_lower for ind in indicators):
                factual["procedural_status"] = status
                break

        return factual

    # =========================================================================
    # ALGORITHM 3: Signal Detection
    # =========================================================================

    def detect_signals(self, response: str, history: List[Dict]) -> List[Dict[str, Any]]:
        """Detect implicit signals from communication patterns."""
        signals = []
        response_lower = response.lower()

        # SIGNAL 1: Repetition Detection
        for prev in history:
            prev_response = prev.get("user_response", "").lower()
            # Find repeated phrases (3+ words)
            words = response_lower.split()
            for i in range(len(words) - 2):
                phrase = " ".join(words[i:i+3])
                if phrase in prev_response and len(phrase) > 10:
                    signals.append({
                        "type": "repetition",
                        "content": phrase,
                        "weight": 0.6,
                        "interpretation": "anxiety_marker"
                    })
                    break

        # SIGNAL 2: Delay/Uncertainty Patterns
        delay_phrases = ['let me check', 'need to verify', 'not sure', 'i think',
                        'probably', 'maybe', 'might be', 'could be', 'uncertain']
        for phrase in delay_phrases:
            if phrase in response_lower:
                signals.append({
                    "type": "delay",
                    "content": phrase,
                    "weight": 0.5,
                    "interpretation": "uncertainty_or_avoidance"
                })

        # SIGNAL 3: Over-Precision (verbose on specific topic)
        word_count = len(response.split())
        if word_count > 100:
            signals.append({
                "type": "over_precision",
                "content": f"{word_count} words",
                "weight": 0.4,
                "interpretation": "defensive_elaboration"
            })

        # SIGNAL 4: Avoidance of cost/timeline
        cost_avoidance = not any(w in response_lower for w in ['cost', 'fee', 'expense', 'budget', 'afford'])
        timeline_avoidance = not any(w in response_lower for w in ['urgent', 'time', 'quick', 'deadline', 'delay'])

        if cost_avoidance and len(history) >= 2:
            signals.append({
                "type": "avoidance",
                "content": "cost discussion",
                "weight": 0.7,
                "interpretation": "cost_sensitivity"
            })

        if timeline_avoidance and len(history) >= 2:
            signals.append({
                "type": "avoidance",
                "content": "timeline discussion",
                "weight": 0.5,
                "interpretation": "timeline_flexibility"
            })

        return signals

    # =========================================================================
    # ALGORITHM 4: Decision Layer Extraction
    # =========================================================================

    def extract_decision_layer(
        self,
        response: str,
        signals: List[Dict],
        previous_decisions: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Track decisions across 9 dimensions, infer from behavior."""
        decisions = {"dimensions": {}, "decision_voids": []}
        response_lower = response.lower()

        # DIMENSION 1: Speed Preference
        speed_indicators = ['quickly', 'urgent', 'asap', 'fast', 'immediate', 'expedite']
        thorough_indicators = ['thorough', 'complete', 'detailed', 'comprehensive', 'proper']

        speed_count = sum(1 for w in speed_indicators if w in response_lower)
        thorough_count = sum(1 for w in thorough_indicators if w in response_lower)

        if speed_count > thorough_count * 2:
            decisions["dimensions"]["speed_preference"] = {"value": "speed", "source": "explicit", "confidence": 0.8}
        elif thorough_count > speed_count * 2:
            decisions["dimensions"]["speed_preference"] = {"value": "thoroughness", "source": "explicit", "confidence": 0.8}
        elif speed_count > 0 or thorough_count > 0:
            decisions["dimensions"]["speed_preference"] = {"value": "balance", "source": "inferred", "confidence": 0.6}

        # DIMENSION 2: Risk Tolerance
        aggressive_words = ['fight', 'contest', 'aggressive', 'challenge', 'oppose', 'resist']
        conservative_words = ['safe', 'careful', 'minimize', 'protect', 'preserve', 'cautious']
        settlement_words = ['settle', 'compromise', 'resolve', 'mediate', 'negotiate']

        agg_count = sum(1 for w in aggressive_words if w in response_lower)
        cons_count = sum(1 for w in conservative_words if w in response_lower)
        settle_count = sum(1 for w in settlement_words if w in response_lower)

        if settle_count >= 2 or cons_count > agg_count * 2:
            decisions["dimensions"]["risk_tolerance"] = {"value": "conservative", "source": "explicit", "confidence": 0.8}
        elif agg_count > cons_count * 2:
            decisions["dimensions"]["risk_tolerance"] = {"value": "aggressive", "source": "explicit", "confidence": 0.8}
        else:
            decisions["dimensions"]["risk_tolerance"] = {"value": "balanced", "source": "inferred", "confidence": 0.5}

        # DIMENSION 3: Cost Ceiling (from signals)
        cost_avoidance = any(s["content"] == "cost discussion" for s in signals if s["type"] == "avoidance")
        cost_explicit = any(w in response_lower for w in ['cost not issue', 'money not problem', 'budget not constraint'])

        if cost_avoidance:
            decisions["dimensions"]["cost_ceiling"] = {"value": "constrained", "source": "behavioral", "confidence": 0.7}
        elif cost_explicit:
            decisions["dimensions"]["cost_ceiling"] = {"value": "unlimited", "source": "explicit", "confidence": 0.9}

        # DIMENSION 4: Escalation Appetite
        if settle_count >= 2:
            decisions["dimensions"]["escalation_appetite"] = {"value": "settle", "source": "explicit", "confidence": 0.8}
        elif agg_count >= 2:
            decisions["dimensions"]["escalation_appetite"] = {"value": "all_out", "source": "explicit", "confidence": 0.7}
        elif agg_count > 0 or cons_count > 0:
            decisions["dimensions"]["escalation_appetite"] = {"value": "contest", "source": "inferred", "confidence": 0.5}

        # DIMENSION 5: Evidence Confidence
        strong_evidence = ['clear', 'documented', 'recorded', 'proof', 'evidence strong']
        weak_evidence = ['no document', 'oral', 'no proof', 'difficult to prove', 'weak']

        if any(w in response_lower for w in strong_evidence):
            decisions["dimensions"]["evidence_confidence"] = {"value": "strong", "source": "explicit", "confidence": 0.8}
        elif any(w in response_lower for w in weak_evidence):
            decisions["dimensions"]["evidence_confidence"] = {"value": "weak", "source": "explicit", "confidence": 0.8}

        # Identify decision voids (missing critical dimensions)
        critical_dimensions = ["speed_preference", "risk_tolerance", "escalation_appetite"]
        for dim in critical_dimensions:
            if dim not in decisions["dimensions"] and dim not in previous_decisions.get("dimensions", {}):
                decisions["decision_voids"].append({
                    "dimension": dim,
                    "pressure_score": 0.8 if dim == "risk_tolerance" else 0.6,
                    "blocks_paths": self._get_blocked_paths(dim)
                })

        # Reconcile with previous decisions
        for dim, prev_val in previous_decisions.get("dimensions", {}).items():
            if dim in decisions["dimensions"]:
                new_val = decisions["dimensions"][dim]
                if prev_val["value"] != new_val["value"]:
                    # Behavioral truth overrides verbal
                    if new_val["source"] == "behavioral":
                        decisions["dimensions"][dim]["contradicts"] = prev_val["value"]
                    else:
                        decisions["dimensions"][dim]["changed_from"] = prev_val["value"]
            else:
                # Carry forward previous decisions
                decisions["dimensions"][dim] = prev_val

        return decisions

    def _get_blocked_paths(self, dimension: str) -> List[str]:
        """Get strategies blocked by missing dimension."""
        blocked = {
            "speed_preference": ["expedited_resolution", "comprehensive_litigation"],
            "risk_tolerance": ["aggressive_contest", "protective_settlement"],
            "escalation_appetite": ["full_trial", "early_settlement"],
            "cost_ceiling": ["premium_counsel", "extended_litigation"]
        }
        return blocked.get(dimension, [])

    # =========================================================================
    # ALGORITHM 5: Hinge Variance Detection
    # =========================================================================

    def detect_hinges(
        self,
        factual_layer: Dict,
        decisions: Dict,
        response: str
    ) -> List[Dict[str, Any]]:
        """Isolate 1-3 variables with maximum outcome variance."""
        hinges = []
        response_lower = response.lower()

        # Hinge candidates based on legal patterns
        hinge_patterns = [
            {
                "pattern": r"limitation|time.?bar",
                "variable": "limitation_period",
                "description": "Whether the matter is within limitation",
                "base_variance": 0.9
            },
            {
                "pattern": r"jurisdict",
                "variable": "jurisdiction",
                "description": "Whether the chosen forum has jurisdiction",
                "base_variance": 0.85
            },
            {
                "pattern": r"notice|section 80|legal notice",
                "variable": "statutory_notice",
                "description": "Whether mandatory notice requirements are satisfied",
                "base_variance": 0.75
            },
            {
                "pattern": r"evidence|proof|document|witness",
                "variable": "evidence_availability",
                "description": "Whether sufficient evidence exists",
                "base_variance": 0.8
            },
            {
                "pattern": r"bail|custody|arrest",
                "variable": "liberty_status",
                "description": "Whether personal liberty is at stake",
                "base_variance": 0.95
            },
            {
                "pattern": r"injunction|interim|stay",
                "variable": "interim_protection",
                "description": "Whether interim protection is obtainable",
                "base_variance": 0.7
            },
            {
                "pattern": r"title|ownership|possession",
                "variable": "title_strength",
                "description": "Whether title/ownership is clear",
                "base_variance": 0.85
            },
            {
                "pattern": r"agreement|contract|breach",
                "variable": "contract_validity",
                "description": "Whether the contract is enforceable",
                "base_variance": 0.8
            }
        ]

        for hp in hinge_patterns:
            if re.search(hp["pattern"], response_lower, re.IGNORECASE):
                # Calculate variance based on decision voids
                variance = hp["base_variance"]

                # Increase variance if related decision void exists
                if decisions.get("decision_voids"):
                    variance = min(1.0, variance + 0.1)

                # Check if this affects multiple strategies
                affected_strategies = self._count_affected_strategies(hp["variable"])
                variance = min(1.0, variance + (affected_strategies * 0.05))

                hinges.append({
                    "variable": hp["variable"],
                    "description": hp["description"],
                    "variance_score": round(variance, 2),
                    "detected_from": "response_analysis"
                })

        # Sort by variance and take top 3
        hinges.sort(key=lambda x: x["variance_score"], reverse=True)
        return hinges[:3]

    def _count_affected_strategies(self, variable: str) -> int:
        """Count how many strategies are affected by this variable."""
        affects = {
            "limitation_period": 3,
            "jurisdiction": 3,
            "liberty_status": 4,
            "evidence_availability": 3,
            "title_strength": 2,
            "interim_protection": 2,
            "statutory_notice": 2,
            "contract_validity": 2
        }
        return affects.get(variable, 1)

    # =========================================================================
    # ALGORITHM 6: Risk Posture Reconciliation
    # =========================================================================

    def reconcile_risk_posture(
        self,
        decisions: Dict,
        signals: List[Dict],
        previous_risk: Dict
    ) -> Dict[str, float]:
        """Infer true risk tolerance, behavioral truth overrides verbal."""
        risk = {
            "liberty_risk": 0.0,
            "delay_risk": 0.0,
            "cost_risk": 0.0,
            "reputation_risk": 0.0,
            "precedent_risk": 0.0,
            "reversibility_risk": 0.0,
            "compliance_risk": 0.0
        }

        dims = decisions.get("dimensions", {})

        # Map decisions to risk axes
        if dims.get("risk_tolerance", {}).get("value") == "aggressive":
            risk["liberty_risk"] = 0.3
            risk["delay_risk"] = 0.4
        elif dims.get("risk_tolerance", {}).get("value") == "conservative":
            risk["liberty_risk"] = 0.8
            risk["delay_risk"] = 0.7

        if dims.get("cost_ceiling", {}).get("value") == "constrained":
            risk["cost_risk"] = 0.8
        elif dims.get("cost_ceiling", {}).get("value") == "unlimited":
            risk["cost_risk"] = 0.2

        if dims.get("speed_preference", {}).get("value") == "speed":
            risk["delay_risk"] = 0.8

        # Behavioral signals override
        for signal in signals:
            if signal["type"] == "avoidance" and signal["content"] == "cost discussion":
                risk["cost_risk"] = max(risk["cost_risk"], 0.7)
            if signal["type"] == "delay":
                risk["reversibility_risk"] = max(risk["reversibility_risk"], 0.6)

        # Check for drift from previous
        if previous_risk:
            for axis in risk:
                if axis in previous_risk:
                    diff = abs(risk[axis] - previous_risk[axis])
                    if diff > 0.3:
                        risk[f"{axis}_drift"] = diff

        return risk

    # =========================================================================
    # ALGORITHM 7: Strategy Envelope Generation
    # =========================================================================

    async def generate_strategy_envelope(
        self,
        hinges: List[Dict],
        risk_profile: Dict,
        factual_layer: Dict,
        decisions: Dict
    ) -> List[Dict[str, Any]]:
        """Generate 2-3 philosophically opposite strategies."""
        strategies = []

        if not hinges:
            return strategies

        critical_hinge = hinges[0]
        risk_tolerance = decisions.get("dimensions", {}).get("risk_tolerance", {}).get("value", "balanced")

        # Strategy 1: Conservative
        strategies.append({
            "name": "Protective Approach",
            "archetype": "conservative",
            "description": (
                f"Prioritizes preservation of options and risk minimization. "
                f"Addresses {critical_hinge['description']} through cautious, staged steps."
            ),
            "assumptions": [f"{critical_hinge['variable']} resolved conservatively"],
            "timeline": "Extended (6-12 months)",
            "cost_estimate": "Moderate",
            "success_probability": "70-80%",
            "failure_consequence": "Minimal - options preserved",
            "point_of_no_return": "Late stage",
            "recommended_if": risk_tolerance == "conservative"
        })

        # Strategy 2: Aggressive
        strategies.append({
            "name": "Assertive Contest",
            "archetype": "aggressive",
            "description": (
                f"Prioritizes speed and decisive action. "
                f"Addresses {critical_hinge['description']} through front-loaded effort."
            ),
            "assumptions": [f"{critical_hinge['variable']} resolved aggressively"],
            "timeline": "Compressed (2-4 months)",
            "cost_estimate": "Higher upfront",
            "success_probability": "60-75%",
            "failure_consequence": "Significant - limited fallback",
            "point_of_no_return": "Early",
            "recommended_if": risk_tolerance == "aggressive"
        })

        # Strategy 3: Balanced (if appropriate)
        if len(hinges) > 1:
            strategies.append({
                "name": "Calibrated Response",
                "archetype": "balanced",
                "description": (
                    f"Balances speed with risk management. "
                    f"Addresses {critical_hinge['description']} while monitoring {hinges[1]['variable']}."
                ),
                "assumptions": [
                    f"{critical_hinge['variable']} addressed systematically",
                    f"{hinges[1]['variable']} monitored for escalation"
                ],
                "timeline": "Moderate (4-6 months)",
                "cost_estimate": "Phased",
                "success_probability": "65-75%",
                "failure_consequence": "Moderate - partial options preserved",
                "point_of_no_return": "Mid-stage",
                "recommended_if": risk_tolerance == "balanced"
            })

        # Calculate switching costs between strategies
        for i, s1 in enumerate(strategies):
            s1["switching_costs"] = {}
            for j, s2 in enumerate(strategies):
                if i != j:
                    s1["switching_costs"][s2["name"]] = self._calculate_switch_cost(s1, s2)

        return strategies

    def _calculate_switch_cost(self, from_strategy: Dict, to_strategy: Dict) -> Dict:
        """Calculate cost of switching between strategies."""
        cost = {
            "time_lost": "Low" if from_strategy["archetype"] == to_strategy["archetype"] else "Moderate",
            "money_sunk": "Low" if from_strategy["archetype"] == "conservative" else "Moderate",
            "narrative_damage": None
        }

        if from_strategy["archetype"] == "aggressive" and to_strategy["archetype"] == "conservative":
            cost["narrative_damage"] = "Opposing counsel observes retreat—leverage diminished"
        elif from_strategy["archetype"] == "conservative" and to_strategy["archetype"] == "aggressive":
            cost["narrative_damage"] = "Prior defensive narrative constrains urgency claims"

        return cost

    # =========================================================================
    # ALGORITHM 8: Decision Void Forcing (Cognitive Friction)
    # =========================================================================

    def apply_cognitive_friction(
        self,
        decision_voids: List[Dict],
        hinges: List[Dict]
    ) -> Optional[str]:
        """Force resolution of high-pressure decision voids."""
        if not decision_voids:
            return None

        # Get highest pressure void
        voids_sorted = sorted(decision_voids, key=lambda x: x.get("pressure_score", 0), reverse=True)
        critical_void = voids_sorted[0]

        dimension = critical_void["dimension"]
        blocked = critical_void.get("blocks_paths", [])

        # Generate friction prompt (Nariman-Salve style)
        prompts = {
            "speed_preference": (
                "The matter admits of two tempos: expedition sacrificing thoroughness, "
                "or methodical preparation accepting delay. The pathway chosen materially "
                "affects available strategies. The preference between these warrants articulation."
            ),
            "risk_tolerance": (
                "Conservative preservation of options and aggressive commitment to position "
                "cannot coexist. The former preserves fallback at cost of momentum; the latter "
                "secures initiative at cost of flexibility. The orientation requires declaration."
            ),
            "escalation_appetite": (
                "Settlement and contest represent mutually exclusive commitments. "
                "Resources deployed toward one diminish availability for the other. "
                "The intended destination of this matter requires specification."
            ),
            "cost_ceiling": (
                "Resource constraints shape available strategies. Premium approaches "
                "become unavailable under constraint; unconstrained resources enable "
                "comprehensive litigation. The position on this dimension affects recommendations."
            )
        }

        return prompts.get(dimension, (
            f"The {dimension.replace('_', ' ')} dimension remains unresolved. "
            f"This blocks: {', '.join(blocked)}. Clarification is required."
        ))

    # =========================================================================
    # ALGORITHM 9: Context Compression & Persistence
    # =========================================================================

    async def compress_and_persist(
        self,
        session_id: str,
        full_context: Dict
    ) -> Dict[str, Any]:
        """Compress context to 50:1 ratio for cross-session memory."""
        db = await self._get_db()

        memory = {
            "matter_type": self._classify_matter(full_context.get("factual_layer", {})),
            "compressed_facts": {},
            "decisions_made": {},
            "critical_variable": None,
            "risk_profile": full_context.get("risk_profile", {}),
            "strategy_selected": full_context.get("strategy_selected"),
            "execution_status": full_context.get("execution_status"),
            "compressed_at": datetime.utcnow().isoformat()
        }

        # Compress facts (only hinge-linked)
        factual = full_context.get("factual_layer", {})
        for key in ["procedural_status", "statutory_framework", "documents"]:
            if factual.get(key):
                memory["compressed_facts"][key] = factual[key]

        # Store latest decisions
        for dim, val in full_context.get("decision_dimensions", {}).items():
            memory["decisions_made"][dim] = val.get("value")

        # Store critical hinge
        hinges = full_context.get("hinges", [])
        if hinges:
            memory["critical_variable"] = {
                "variable": hinges[0]["variable"],
                "description": hinges[0]["description"],
                "variance_score": hinges[0]["variance_score"]
            }

        # Update session with compressed memory
        await db.udrhe_sessions.update_one(
            {"session_id": session_id},
            {"$set": {
                "compressed_memory": memory,
                "status": "completed",
                "updated_at": datetime.utcnow()
            }}
        )

        return memory

    def _classify_matter(self, factual: Dict) -> str:
        """Classify matter type from factual layer."""
        docs = [d.lower() for d in factual.get("documents", [])]
        statutes = [s.lower() for s in factual.get("statutory_framework", [])]

        if any("fir" in d or "chargesheet" in d for d in docs):
            return "criminal"
        if any("crpc" in s or "ipc" in s for s in statutes):
            return "criminal"
        if any("sale deed" in d or "possession" in d for d in docs):
            return "property"
        if any("agreement" in d or "contract" in d for d in docs):
            return "contract"
        if any("cheque" in d or "138" in " ".join(statutes) for d in docs):
            return "negotiable_instrument"

        return "civil"

    # =========================================================================
    # ALGORITHM 10: Multi-Stage Consultation Flow
    # =========================================================================

    async def process_stage_response(
        self,
        session_id: str,
        lawyer_id: str,
        user_response: str
    ) -> Dict[str, Any]:
        """Main stage processing - routes through appropriate algorithms."""
        db = await self._get_db()

        # Load session
        session = await db.udrhe_sessions.find_one({
            "session_id": session_id,
            "lawyer_id": lawyer_id
        })

        if not session:
            raise ValueError("Session not found")

        current_stage = Stage(session["current_stage"])

        # ALGORITHM 1: Word count enforcement
        is_valid, rejection = self.enforce_minimum_words(user_response, current_stage)
        if not is_valid:
            return {
                "session_id": session_id,
                "status": "word_count_insufficient",
                "stage": current_stage.value,
                "stage_number": STAGE_CONFIG[current_stage]["number"],
                "rejection_prompt": rejection,
                "word_count": len(user_response.split()),
                "min_words": STAGE_CONFIG[current_stage]["min_words"]
            }

        # ALGORITHM 2: Extract factual layer
        new_facts = self.extract_factual_layer(user_response)
        factual_layer = {**session.get("factual_layer", {})}
        for key, val in new_facts.items():
            if isinstance(val, list):
                existing = factual_layer.get(key, [])
                factual_layer[key] = list(set(existing + val))
            elif val:
                factual_layer[key] = val

        # ALGORITHM 3: Detect signals
        qa_history = session.get("qa_history", [])
        signals = self.detect_signals(user_response, qa_history)
        all_signals = session.get("signals", []) + signals

        # ALGORITHM 4: Extract decisions
        previous_decisions = {"dimensions": session.get("decision_dimensions", {})}
        decisions = self.extract_decision_layer(user_response, signals, previous_decisions)
        decision_dimensions = decisions["dimensions"]
        decision_voids = decisions["decision_voids"]

        # Update Q&A history
        qa_history.append({
            "stage": current_stage.value,
            "user_response": user_response,
            "timestamp": datetime.utcnow().isoformat()
        })

        # Generate AI analysis
        ai_analysis = await self._generate_stage_analysis(
            current_stage,
            user_response,
            factual_layer,
            decision_dimensions,
            qa_history
        )

        # Determine next stage
        next_stage, extra_data = await self._determine_next_stage(
            current_stage,
            factual_layer,
            decision_dimensions,
            decision_voids,
            session
        )

        # Save response
        await db.udrhe_responses.insert_one({
            "session_id": session_id,
            "lawyer_id": lawyer_id,
            "stage_number": STAGE_CONFIG[current_stage]["number"],
            "stage": current_stage.value,
            "user_response": user_response,
            "word_count": len(user_response.split()),
            "ai_analysis": ai_analysis,
            "extracted_facts": new_facts,
            "signals": signals,
            "decisions": decisions,
            "timestamp": datetime.utcnow()
        })

        # Update session
        update_data = {
            "current_stage": next_stage.value,
            "stage_number": STAGE_CONFIG[next_stage]["number"] if next_stage != Stage.COMPLETE else 8,
            "factual_layer": factual_layer,
            "decision_dimensions": decision_dimensions,
            "decision_voids": decision_voids,
            "signals": all_signals,
            "qa_history": qa_history,
            "updated_at": datetime.utcnow()
        }

        # Add extra data (hinges, strategies, etc.)
        update_data.update(extra_data)

        await db.udrhe_sessions.update_one(
            {"session_id": session_id},
            {"$set": update_data}
        )

        # Build response
        result = {
            "session_id": session_id,
            "status": "active" if next_stage != Stage.COMPLETE else "completed",
            "stage": next_stage.value,
            "stage_number": STAGE_CONFIG[next_stage]["number"] if next_stage != Stage.COMPLETE else 8,
            "stage_name": STAGE_CONFIG[next_stage]["name"] if next_stage != Stage.COMPLETE else "Complete",
            "ai_analysis": ai_analysis,
            "extracted_facts": new_facts,
            "decision_dimensions": decision_dimensions,
            "decision_voids": decision_voids,
            "is_complete": next_stage == Stage.COMPLETE
        }

        # Add stage-specific data
        if next_stage != Stage.COMPLETE:
            stage_config = STAGE_CONFIG[next_stage]
            result["hint"] = stage_config["hint"]
            result["consideration"] = stage_config["consideration"]
            result["min_words"] = stage_config["min_words"]
            result["is_critical"] = stage_config["is_critical"]

        # Add hinges if detected
        if extra_data.get("hinges"):
            result["hinges"] = extra_data["hinges"]

        # Add strategies if generated
        if extra_data.get("strategies"):
            result["strategies"] = extra_data["strategies"]

        # Add friction prompt if needed
        if extra_data.get("friction_prompt"):
            result["friction_prompt"] = extra_data["friction_prompt"]

        # Add compressed memory if complete
        if next_stage == Stage.COMPLETE:
            memory = await self.compress_and_persist(session_id, {
                "factual_layer": factual_layer,
                "decision_dimensions": decision_dimensions,
                "hinges": extra_data.get("hinges", []),
                "risk_profile": extra_data.get("risk_profile", {}),
                "strategy_selected": extra_data.get("strategy_selected")
            })
            result["memory_summary"] = memory

        return result

    async def _determine_next_stage(
        self,
        current: Stage,
        factual: Dict,
        decisions: Dict,
        voids: List[Dict],
        session: Dict
    ) -> Tuple[Stage, Dict]:
        """Determine next stage - ALWAYS advance, no loops."""
        extra = {}

        # Stage 1 → 2: Always advance after response
        if current == Stage.FACTUAL_FOUNDATION:
            return Stage.PRIORITY_EXTRACTION, extra

        # Stage 2 → 3: Always advance
        elif current == Stage.PRIORITY_EXTRACTION:
            return Stage.CONTEXT_DEEPENING, extra

        # Stage 3 → 4: Always advance to Hinge question
        elif current == Stage.CONTEXT_DEEPENING:
            return Stage.HINGE_ISOLATION, extra

        # Stage 4 → 5: After hinge response, detect hinges and generate strategies
        elif current == Stage.HINGE_ISOLATION:
            # Detect hinges from accumulated context
            hinges = self.detect_hinges(factual, {"dimensions": decisions, "decision_voids": voids}, "")
            extra["hinges"] = hinges

            # Reconcile risk profile
            risk_profile = self.reconcile_risk_posture(
                {"dimensions": decisions},
                session.get("signals", []),
                session.get("risk_profile", {})
            )
            extra["risk_profile"] = risk_profile

            # Generate strategies
            strategies = await self.generate_strategy_envelope(
                hinges, risk_profile, factual, {"dimensions": decisions}
            )
            extra["strategies"] = strategies

            return Stage.STRATEGY_GENERATION, extra

        # Stage 5 → 6: Present strategies, move to decision
        elif current == Stage.STRATEGY_GENERATION:
            return Stage.DECISION_FORCING, extra

        # Stage 6 → 7: After decision, move to execution
        elif current == Stage.DECISION_FORCING:
            return Stage.EXECUTION_PLANNING, extra

        # Stage 7 → Complete
        elif current == Stage.EXECUTION_PLANNING:
            return Stage.COMPLETE, extra

        return Stage.COMPLETE, extra

    async def _generate_stage_analysis(
        self,
        stage: Stage,
        response: str,
        factual: Dict,
        decisions: Dict,
        history: List[Dict]
    ) -> str:
        """Generate AI analysis for current stage using DeepSeek with InLegalBERT enhancement."""

        # InLegalBERT enhancement for legal context
        enhanced = await self._enhance_with_inlegalbert(response)
        legal_concepts = enhanced.get("legal_concepts", [])

        # Build context from history (last 3 only)
        context_parts = []
        for qa in history[-3:]:
            context_parts.append(f"Stage {qa['stage']}: {qa['user_response'][:200]}")

        context = "\n".join(context_parts) if context_parts else "Initial exchange"

        # Build supporting question context from accumulated facts
        supporting_context = self._build_supporting_question_context(factual, decisions, history)

        # Build user message with enhanced context
        user_message = f"""
Context of prior exchanges:
{context}

Current response:
{response}

InLegalBERT extracted concepts: {', '.join(legal_concepts) if legal_concepts else 'General legal matter'}

Factual elements identified:
- Documents: {', '.join(factual.get('documents', [])) or 'None specified'}
- Status: {factual.get('procedural_status', 'Unclear')}
- Statutes: {', '.join(factual.get('statutory_framework', [])[:5]) or 'None cited'}
- Dates: {', '.join(factual.get('dates', [])[:3]) or 'None specified'}
- Amounts: {', '.join(factual.get('amounts', [])[:2]) or 'None specified'}

Current focus: {STAGE_CONFIG[stage]["hint"]}

{supporting_context}

Provide ~300 word analysis in senior counsel discussion style.
1. Substantive analysis with statutory references (120-150 words)
2. Strategic implications (40-50 words)
3. End with a SUPPORTING QUESTION that connects to prior discussion and deepens understanding
   Example format: "Given [specific fact from discussion], has [relevant follow-up inquiry]?"

IMPORTANT: Complete all thoughts - do not cut off mid-sentence.

The stage consideration is: "{STAGE_CONFIG[stage].get('consideration', 'The next consideration requires attention.')}"
"""

        return await self._call_deepseek(SYSTEM_PROMPT, user_message)

    def _build_supporting_question_context(
        self,
        factual: Dict,
        decisions: Dict,
        history: List[Dict]
    ) -> str:
        """Build context hints for generating relevant supporting questions and practical alternatives."""
        hints = []
        practical_alternatives = []

        # Based on factual layer
        if factual.get("procedural_status") == "pre-suit":
            hints.append("Consider limitation, notice requirements, forum selection")
        elif factual.get("procedural_status") in ["filed", "pending"]:
            hints.append("Consider procedural steps, interim relief, evidence gathering")

        if factual.get("documents"):
            docs = factual["documents"]
            docs_lower = [d.lower() for d in docs]

            if any("sale deed" in d for d in docs_lower):
                hints.append("Consider title chain, encumbrances, possession status")
                practical_alternatives.append("RERA complaint if builder involved")
                practical_alternatives.append("Property insurance claim if applicable")

            if any("fir" in d or "chargesheet" in d for d in docs_lower):
                hints.append("Consider bail, anticipatory bail, quashing options")
                practical_alternatives.append("Motor/theft insurance claim with timeline")
                practical_alternatives.append("Victim compensation under Section 357A CrPC")

            if any("cheque" in d or "138" in d for d in docs_lower):
                practical_alternatives.append("One-time settlement negotiation")
                practical_alternatives.append("Mediation before trial")
                practical_alternatives.append("Civil recovery suit in parallel")

            if any("agreement" in d or "contract" in d for d in docs_lower):
                practical_alternatives.append("Arbitration clause check")
                practical_alternatives.append("Consumer forum if service-related")
                practical_alternatives.append("Specific performance vs damages calculation")

        # Detect matter type from history
        all_responses = " ".join([h.get("user_response", "") for h in history]).lower()

        if "vehicle" in all_responses or "car" in all_responses or "bike" in all_responses:
            practical_alternatives.append("Motor insurance claim (typically 30-day FIR requirement)")
            practical_alternatives.append("RTO intimation for ownership protection")

        if "loan" in all_responses or "bank" in all_responses or "emi" in all_responses:
            practical_alternatives.append("RBI Banking Ombudsman complaint")
            practical_alternatives.append("SARFAESI Act implications if secured loan")

        if "property" in all_responses or "land" in all_responses or "flat" in all_responses:
            practical_alternatives.append("Revenue records verification (7/12, khata)")
            practical_alternatives.append("Encumbrance certificate check")

        # Based on decisions
        if decisions.get("risk_tolerance", {}).get("value") == "conservative":
            hints.append("Frame questions around risk mitigation, fallback options")
        elif decisions.get("risk_tolerance", {}).get("value") == "aggressive":
            hints.append("Frame questions around decisive action, timeline compression")

        if not hints:
            hints.append("Seek clarification on facts that materially affect strategy")

        context = f"Supporting question guidance: {'; '.join(hints)}"
        if practical_alternatives:
            context += f"\n\nPRACTICAL ALTERNATIVES to mention: {'; '.join(practical_alternatives[:4])}"

        return context

    async def _generate_initial_analysis(self, query: str, stage: Stage) -> str:
        """Generate initial analysis for new session with InLegalBERT enhancement."""
        # InLegalBERT enhancement for initial query
        enhanced = await self._enhance_with_inlegalbert(query)
        legal_concepts = enhanced.get("legal_concepts", [])

        user_message = f"""
Initial matter presented:
{query}

InLegalBERT extracted concepts: {', '.join(legal_concepts) if legal_concepts else 'General legal matter'}

Provide ~200 word opening analysis in senior counsel discussion style.
1. Acknowledge the matter and identify immediate legal observations
2. Reference relevant statutory framework if apparent
3. Conclude with the stage consideration: "{STAGE_CONFIG[stage].get('consideration', 'The foundational facts require establishment.')}"
4. End with a supporting question that invites the colleague to elaborate on a specific aspect.
"""
        return await self._call_deepseek(SYSTEM_PROMPT, user_message)

    async def _call_deepseek(self, system: str, user: str) -> str:
        """Call DeepSeek API with extended token limit for 325-word responses."""
        if not self.deepseek_key:
            return "Analysis would appear here. (DeepSeek API key not configured)"

        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                response = await client.post(
                    f"{self.deepseek_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.deepseek_key}",
                        "Content-Type": "application/json"
                    },
                    json={
                        "model": "deepseek-chat",
                        "messages": [
                            {"role": "system", "content": system},
                            {"role": "user", "content": user}
                        ],
                        "temperature": 0.7,
                        "max_tokens": 700  # Buffer for ~300 word complete responses
                    }
                )

                if response.status_code == 200:
                    data = response.json()
                    raw_content = data["choices"][0]["message"]["content"]
                    # Strip problematic template format from output
                    return strip_template_format(raw_content)
                else:
                    logger.error(f"DeepSeek error: {response.status_code}")
                    return "Analysis generation encountered an issue."
        except Exception as e:
            logger.error(f"DeepSeek call failed: {e}")
            return "Analysis generation encountered an issue."

    # =========================================================================
    # ADDITIONAL METHODS
    # =========================================================================

    async def select_strategy(
        self,
        session_id: str,
        lawyer_id: str,
        strategy_name: str
    ) -> Dict[str, Any]:
        """Select a strategy and move to execution planning."""
        db = await self._get_db()

        session = await db.udrhe_sessions.find_one({
            "session_id": session_id,
            "lawyer_id": lawyer_id
        })

        if not session:
            raise ValueError("Session not found")

        strategies = session.get("strategies", [])
        selected = next((s for s in strategies if s["name"] == strategy_name), None)

        if not selected:
            raise ValueError("Strategy not found")

        await db.udrhe_sessions.update_one(
            {"session_id": session_id},
            {"$set": {
                "strategy_selected": selected,
                "current_stage": Stage.EXECUTION_PLANNING.value,
                "updated_at": datetime.utcnow()
            }}
        )

        return {
            "session_id": session_id,
            "strategy_selected": selected,
            "next_stage": Stage.EXECUTION_PLANNING.value,
            "message": f"Strategy '{strategy_name}' selected. Proceeding to execution planning."
        }

    async def get_session_context(
        self,
        session_id: str,
        lawyer_id: str
    ) -> Dict[str, Any]:
        """Get full session context."""
        db = await self._get_db()

        session = await db.udrhe_sessions.find_one({
            "session_id": session_id,
            "lawyer_id": lawyer_id
        })

        if not session:
            raise ValueError("Session not found")

        return {
            "session_id": session_id,
            "current_stage": session.get("current_stage"),
            "factual_layer": session.get("factual_layer", {}),
            "decision_dimensions": session.get("decision_dimensions", {}),
            "decision_voids": session.get("decision_voids", []),
            "hinges": session.get("hinges", []),
            "risk_profile": session.get("risk_profile", {}),
            "strategies": session.get("strategies", []),
            "strategy_selected": session.get("strategy_selected"),
            "qa_history": session.get("qa_history", [])
        }

    async def get_history(
        self,
        lawyer_id: str,
        limit: int = 20,
        offset: int = 0
    ) -> Dict[str, Any]:
        """Get lawyer's UDRHE consultation history."""
        db = await self._get_db()

        cursor = db.udrhe_sessions.find(
            {"lawyer_id": lawyer_id}
        ).sort("updated_at", -1).skip(offset).limit(limit)

        sessions = await cursor.to_list(length=limit)
        total = await db.udrhe_sessions.count_documents({"lawyer_id": lawyer_id})

        history = []
        for s in sessions:
            history.append({
                "session_id": s["session_id"],
                "initial_query": s.get("initial_query", "")[:100],
                "current_stage": s.get("current_stage"),
                "status": s.get("status"),
                "matter_type": s.get("compressed_memory", {}).get("matter_type"),
                "created_at": s.get("created_at").isoformat() if s.get("created_at") else None,
                "updated_at": s.get("updated_at").isoformat() if s.get("updated_at") else None
            })

        return {
            "sessions": history,
            "total": total,
            "limit": limit,
            "offset": offset
        }


# Singleton instance
_controller: Optional[UDRHEController] = None


def get_udrhe_controller() -> UDRHEController:
    """Get singleton UDRHE controller instance."""
    global _controller
    if _controller is None:
        _controller = UDRHEController()
    return _controller
