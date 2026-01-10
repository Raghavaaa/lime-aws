"""
Case Discussion Module - V4.2 TCRE Implementation
Multi-turn legal consultation with Kernel/Shell architecture
"""

from .models import (
    Side,
    Mode,
    Layer,
    Posture,
    Domain,
    Action,
    KernelState,
    KernelOutput,
    ShellOutput,
    TypedSignals,
    Session,
    Turn,
    LawPoint,
    StartSessionRequest,
    TurnRequest,
    TurnResponse,
    SessionStateResponse,
    SessionListItem,
)

from .kernel import CaseDiscussionKernel
from .shell import CaseDiscussionShell, get_iteration_info
from .llm import CaseDiscussionLLM, get_llm_service, build_turns_summary

__all__ = [
    # Enums
    "Side",
    "Mode",
    "Layer",
    "Posture",
    "Domain",
    "Action",
    # Models
    "KernelState",
    "KernelOutput",
    "ShellOutput",
    "TypedSignals",
    "Session",
    "Turn",
    "LawPoint",
    # API Models
    "StartSessionRequest",
    "TurnRequest",
    "TurnResponse",
    "SessionStateResponse",
    "SessionListItem",
    # Services
    "CaseDiscussionKernel",
    "CaseDiscussionShell",
    "CaseDiscussionLLM",
    # Helpers
    "get_iteration_info",
    "get_llm_service",
    "build_turns_summary",
]
