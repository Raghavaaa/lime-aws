"""
Case Discussion Models - V4.2 TCRE Implementation
Pydantic models and enums for the Kernel/Shell architecture
"""

from enum import Enum
from typing import Optional, List, Dict, Set, Any
from pydantic import BaseModel, Field
from datetime import datetime
import uuid


# =============================================================================
# ENUMS
# =============================================================================

class Side(str, Enum):
    """Client side in the dispute."""
    DEFENDER = "defender"      # Accused, defendant, respondent
    ASSERTER = "asserter"      # Plaintiff, complainant, petitioner


class Mode(str, Enum):
    """Shell mode for formatting/constraints."""
    FIRST_RESPONSE = "first_response"   # Iter 1: Frame + Question
    QUESTION_ONLY = "question_only"     # Iter 2,3,4,7: Question only
    HINGE = "hinge"                     # Iter 5,6: Critical decision point
    SYNTHESIS = "synthesis"             # Iter 8,9: Full assessment


class Layer(str, Enum):
    """Question layer for rotation."""
    TRIGGER = "trigger"       # When/why this started
    EVIDENCE = "evidence"     # What documents exist
    POSITION = "position"     # Client's legal standing
    OPPONENT = "opponent"     # Opponent's weaknesses
    CONCERN = "concern"       # Client's biggest worry (iter 5)
    TIMELINE = "timeline"     # Immediate vs long-term (iter 6)


class Posture(str, Enum):
    """Client posture affecting strategy."""
    DEFEND_URGENT = "defend_urgent"         # Defender with deadline
    DEFEND_STRATEGIC = "defend_strategic"   # Defender without urgency
    ATTACK_READY = "attack_ready"           # Asserter with evidence
    ATTACK_BUILDING = "attack_building"     # Asserter gathering evidence
    ANTICIPATE = "anticipate"               # Preventive consultation


class Domain(str, Enum):
    """Legal domain."""
    TRADEMARK = "trademark"
    PROPERTY = "property"
    CONTRACT = "contract"
    CRIMINAL = "criminal"
    FAMILY = "family"
    GENERAL = "general"


class Action(str, Enum):
    """Kernel action output."""
    BLOCKED_G0 = "blocked_g0"   # Side not determined
    QUESTION = "question"        # Ask a question
    SYNTHESIS = "synthesis"      # Generate synthesis


# =============================================================================
# TYPED SIGNALS (Not boolean flags)
# =============================================================================

class DateSignal(BaseModel):
    """Structured date signal."""
    value: str                              # "2013-10-25" or "2015"
    precision: str = "unknown"              # "day", "month", "year"
    context: Optional[str] = None           # "invoice", "registration"
    extraction_turn: int = 0


class EvidenceSignals(BaseModel):
    """Structured evidence signals."""
    types: List[str] = Field(default_factory=list)      # ["invoice", "deed"]
    periods: List[str] = Field(default_factory=list)    # ["2013", "2014"]
    gaps: List[str] = Field(default_factory=list)       # ["2015"]

    def merge(self, other: "EvidenceSignals"):
        """Merge another evidence signal."""
        for t in other.types:
            if t not in self.types:
                self.types.append(t)
        for p in other.periods:
            if p not in self.periods:
                self.periods.append(p)
        for g in other.gaps:
            if g not in self.gaps:
                self.gaps.append(g)


class UrgencySignal(BaseModel):
    """Structured urgency signal."""
    days: Optional[int] = None              # Days until deadline
    type: Optional[str] = None              # "notice_period", "court_date"
    source: Optional[str] = None            # "received notice"
    extraction_turn: int = 0


class PartySignal(BaseModel):
    """Structured party signal."""
    name: Optional[str] = None
    role: Optional[str] = None              # "opponent", "client"
    extraction_turn: int = 0


class ReliefSignal(BaseModel):
    """Structured relief/outcome signal."""
    type: Optional[str] = None              # "injunction", "damages", "declaration"
    specifics: Optional[str] = None
    extraction_turn: int = 0


class TypedSignals(BaseModel):
    """All extracted signals - typed and cumulative."""
    dates: List[DateSignal] = Field(default_factory=list)
    evidence: EvidenceSignals = Field(default_factory=EvidenceSignals)
    urgency: Optional[UrgencySignal] = None
    parties: List[PartySignal] = Field(default_factory=list)
    relief: Optional[ReliefSignal] = None
    raw_extractions: Dict[int, List[str]] = Field(default_factory=dict)  # turn -> extractions

    def merge(self, other: "TypedSignals"):
        """Merge signals from another extraction."""
        # Dates - append
        self.dates.extend(other.dates)

        # Evidence - merge
        self.evidence.merge(other.evidence)

        # Urgency - keep first (most relevant)
        if other.urgency and not self.urgency:
            self.urgency = other.urgency

        # Parties - append
        self.parties.extend(other.parties)

        # Relief - keep first
        if other.relief and not self.relief:
            self.relief = other.relief

        # Raw extractions - merge dicts
        for turn, extractions in other.raw_extractions.items():
            if turn not in self.raw_extractions:
                self.raw_extractions[turn] = []
            self.raw_extractions[turn].extend(extractions)


# =============================================================================
# KERNEL STATE AND OUTPUT
# =============================================================================

class KernelState(BaseModel):
    """Internal kernel state."""
    # Locked values (immutable once set)
    side: Optional[Side] = None
    side_locked: bool = False
    domain: Optional[Domain] = None
    domain_locked: bool = False
    posture: Optional[Posture] = None
    posture_locked: bool = False

    # Accumulated signals
    signals: TypedSignals = Field(default_factory=TypedSignals)

    # Layer rotation
    last_layer: Optional[Layer] = None
    layer_history: List[Layer] = Field(default_factory=list)

    # Mandatory questions tracking
    concern_asked: bool = False
    timeline_asked: bool = False

    # Question satisfaction
    satisfied_intents: List[str] = Field(default_factory=list)

    # User completion signal
    user_completion_signal: bool = False


class SideResult(BaseModel):
    """Result of side determination."""
    determined: bool
    side: Optional[Side] = None
    question: Optional[str] = None          # Question to ask if not determined


class SynthesisCheck(BaseModel):
    """Result of synthesis readiness check."""
    ready: bool
    reason: Optional[str] = None            # "iteration_ceiling", "gates_clear", "user_signal"


class KernelOutput(BaseModel):
    """Output from kernel processing."""
    action: Action
    layer: Optional[Layer] = None
    question_intent: Optional[str] = None
    suggested_question: Optional[str] = None
    synthesis_reason: Optional[str] = None
    mandatory: bool = False
    state: Optional[KernelState] = None     # For debugging


# =============================================================================
# SHELL STATE AND OUTPUT
# =============================================================================

class ShellOutput(BaseModel):
    """Output from shell processing."""
    text: str
    mode: Mode
    iteration: int
    let_me_count: int
    is_complete: bool = False
    kernel_output: Optional[KernelOutput] = None


# =============================================================================
# SESSION AND TURN MODELS (MongoDB)
# =============================================================================

class Turn(BaseModel):
    """A single turn in the consultation."""
    turn_number: int
    user_input: str
    response_text: str
    mode: Mode
    layer: Optional[Layer] = None
    action: Action
    let_me_used: bool = False
    processing_time_ms: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)


class Session(BaseModel):
    """A consultation session."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    lawyer_id: str

    # State
    iteration: int = 0
    let_me_count: int = 0
    is_complete: bool = False

    # Kernel state
    side: Optional[Side] = None
    side_locked: bool = False
    domain: Optional[Domain] = None
    domain_locked: bool = False
    posture: Optional[Posture] = None
    posture_locked: bool = False

    # Signals (serialized)
    signals: TypedSignals = Field(default_factory=TypedSignals)

    # Tracking
    concern_asked: bool = False
    timeline_asked: bool = False
    last_layer: Optional[Layer] = None
    satisfied_intents: List[str] = Field(default_factory=list)

    # Turns
    turns: List[Turn] = Field(default_factory=list)

    # Metadata
    initial_query: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    def to_kernel_state(self) -> KernelState:
        """Convert session to kernel state."""
        return KernelState(
            side=self.side,
            side_locked=self.side_locked,
            domain=self.domain,
            domain_locked=self.domain_locked,
            posture=self.posture,
            posture_locked=self.posture_locked,
            signals=self.signals,
            last_layer=self.last_layer,
            concern_asked=self.concern_asked,
            timeline_asked=self.timeline_asked,
            satisfied_intents=self.satisfied_intents,
        )

    def from_kernel_state(self, state: KernelState):
        """Update session from kernel state."""
        self.side = state.side
        self.side_locked = state.side_locked
        self.domain = state.domain
        self.domain_locked = state.domain_locked
        self.posture = state.posture
        self.posture_locked = state.posture_locked
        self.signals = state.signals
        self.last_layer = state.last_layer
        self.concern_asked = state.concern_asked
        self.timeline_asked = state.timeline_asked
        self.satisfied_intents = state.satisfied_intents
        self.updated_at = datetime.utcnow()


# =============================================================================
# API REQUEST/RESPONSE MODELS
# =============================================================================

class StartSessionRequest(BaseModel):
    """Request to start a new session."""
    initial_query: str


class TurnRequest(BaseModel):
    """Request for a turn."""
    response: str


class SessionStateResponse(BaseModel):
    """Session state for frontend."""
    iteration: int
    mode: str
    let_me_count: int
    side: Optional[str] = None
    side_locked: bool = False
    domain: Optional[str] = None
    posture: Optional[str] = None
    is_complete: bool = False


class TurnResponse(BaseModel):
    """Response for a turn."""
    session_id: str
    iteration: int
    mode: str
    response_text: str
    is_complete: bool
    state: SessionStateResponse


class SessionListItem(BaseModel):
    """Session item for list view."""
    id: str
    initial_query: Optional[str] = None
    iteration: int
    is_complete: bool
    domain: Optional[str] = None
    side: Optional[str] = None
    created_at: datetime
    updated_at: datetime


# =============================================================================
# LAW POINT MODEL
# =============================================================================

class LawPoint(BaseModel):
    """Domain-specific law point for synthesis."""
    section: str
    act: str
    principle: str
    case: str
    extended: List[str] = Field(default_factory=list)
    risk: str
    mitigant: str
