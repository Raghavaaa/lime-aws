"""
Case Discussion Shell - V4.2 TCRE Implementation
The shell formats and enforces: iterations, modes, "Let me", drift, word limits
"""

import re
import logging
from typing import Optional

from .models import (
    KernelState,
    KernelOutput,
    ShellOutput,
    Session,
    Turn,
    Mode,
    Action,
    Layer,
)
from .kernel import CaseDiscussionKernel
from .patterns import (
    DRIFT_BLOCKLIST,
    ADJACENT_BLOCKLIST,
    ACKNOWLEDGMENT_PATTERNS,
    MODE_WORD_LIMITS,
    LET_ME_PHRASES,
    QUESTION_TEXTS,
)

logger = logging.getLogger(__name__)


class CaseDiscussionShell:
    """
    V4.2 Shell - Formatting and enforcement.

    Responsibilities:
    - Iteration counting (1-9)
    - Mode determination from iteration
    - "Let me" quota management
    - Drift blocklist enforcement
    - Word count validation
    - Final output formatting

    Does NOT:
    - Decide what question to ask
    - Evaluate legal position
    - Determine side/posture/synthesis readiness
    """

    MAX_ITERATIONS = 9
    MAX_REGEN_ATTEMPTS = 3

    def __init__(self, kernel: CaseDiscussionKernel):
        self.kernel = kernel
        self.iteration = 0
        self.let_me_count = 0
        self.regen_attempts = 0

    @classmethod
    def from_session(cls, session: Session) -> "CaseDiscussionShell":
        """Create shell from session state."""
        kernel_state = session.to_kernel_state()
        kernel = CaseDiscussionKernel(state=kernel_state)
        shell = cls(kernel)
        shell.iteration = session.iteration
        shell.let_me_count = session.let_me_count
        return shell

    def process_turn(self, user_input: str) -> ShellOutput:
        """Process one turn with all V4.2 constraints."""
        # ═══════════════════════════════════════════════════════════
        # START OF TURN
        # ═══════════════════════════════════════════════════════════
        self.iteration += 1
        self.regen_attempts = 0

        logger.info(f"Shell processing turn {self.iteration}")

        # Hard ceiling
        if self.iteration > self.MAX_ITERATIONS:
            return ShellOutput(
                text="Session complete. Maximum iterations reached.",
                mode=Mode.SYNTHESIS,
                iteration=self.iteration,
                let_me_count=self.let_me_count,
                is_complete=True,
            )

        # Determine mode from iteration
        mode = self.get_mode(self.iteration)
        logger.debug(f"Mode for iteration {self.iteration}: {mode}")

        # ═══════════════════════════════════════════════════════════
        # KERNEL INVOCATION
        # ═══════════════════════════════════════════════════════════
        kernel_output = self.kernel.process(user_input, self.iteration)
        logger.debug(f"Kernel output: action={kernel_output.action}")

        # ═══════════════════════════════════════════════════════════
        # FORMAT OUTPUT BASED ON ACTION
        # ═══════════════════════════════════════════════════════════
        if kernel_output.action == Action.BLOCKED_G0:
            # G0 not satisfied - format side question
            # Does NOT consume "Let me" quota
            return self._format_g0_question(kernel_output, mode)

        if kernel_output.action == Action.SYNTHESIS:
            return self._format_synthesis(kernel_output)

        if kernel_output.action == Action.QUESTION:
            return self._format_question(kernel_output, mode)

        raise ValueError(f"Unknown action: {kernel_output.action}")

    def get_mode(self, iteration: int) -> Mode:
        """V4.2 mode from iteration."""
        if iteration == 1:
            return Mode.FIRST_RESPONSE
        if iteration in [2, 3, 4, 7]:
            return Mode.QUESTION_ONLY
        if iteration in [5, 6]:
            return Mode.HINGE
        if iteration in [8, 9]:
            return Mode.SYNTHESIS
        return Mode.SYNTHESIS

    def _format_g0_question(self, output: KernelOutput, mode: Mode) -> ShellOutput:
        """Format G0 side determination question."""
        # NO "Let me" wrapper for G0
        question = output.suggested_question or QUESTION_TEXTS.get("side_determination", "Are you defending or asserting a claim?")

        return ShellOutput(
            text=question,
            mode=mode,
            iteration=self.iteration,
            let_me_count=self.let_me_count,
            is_complete=False,
            kernel_output=output,
        )

    def _format_question(self, output: KernelOutput, mode: Mode) -> ShellOutput:
        """Format question with mode constraints."""
        question_text = output.suggested_question or "Please provide more details."
        let_me_used = False

        # Build response based on mode
        if mode == Mode.QUESTION_ONLY:
            # Zero framing - question only
            result = question_text

        elif mode == Mode.FIRST_RESPONSE:
            result = question_text
            # Inject "Let me" if quota available
            if self.let_me_count == 0 and self.iteration == 1:
                let_me_phrase = LET_ME_PHRASES.get(1, "Let me check the statutory position for you.")
                result = f"{let_me_phrase}\n\n{result}"
                self.let_me_count += 1
                let_me_used = True

        elif mode == Mode.HINGE:
            result = question_text
            # Inject "Let me" for hinge iterations
            if self.let_me_count < 2 and self.iteration in [5, 6]:
                let_me_phrase = LET_ME_PHRASES.get(self.iteration, "Let me understand the key issue here.")
                result = f"{let_me_phrase}\n\n{result}"
                self.let_me_count += 1
                let_me_used = True

        else:
            result = question_text

        # Validation and cleaning
        result = self._validate_and_clean(result, mode)

        return ShellOutput(
            text=result,
            mode=mode,
            iteration=self.iteration,
            let_me_count=self.let_me_count,
            is_complete=False,
            kernel_output=output,
        )

    def _format_synthesis(self, output: KernelOutput) -> ShellOutput:
        """Format synthesis output - will be expanded by LLM."""
        # The actual synthesis text will be generated by the LLM
        # Shell just provides the structure and reason
        return ShellOutput(
            text="SYNTHESIS",  # Placeholder - LLM will expand
            mode=Mode.SYNTHESIS,
            iteration=self.iteration,
            let_me_count=self.let_me_count,
            is_complete=True,
            kernel_output=output,
        )

    def _validate_and_clean(self, text: str, mode: Mode) -> str:
        """Validate and clean text according to V4.2 rules."""
        # Drift check
        text = self._strip_drift(text)

        # Acknowledgment check
        text = self._strip_acknowledgments(text)

        # Word count check (log warning, don't fail)
        min_words, max_words = MODE_WORD_LIMITS.get(mode.value, (5, 500))
        word_count = len(text.split())
        if word_count < min_words or word_count > max_words:
            logger.warning(f"Word count {word_count} outside limits [{min_words}, {max_words}] for mode {mode}")

        return text.strip()

    def _strip_drift(self, text: str) -> str:
        """Remove drift terms."""
        result = text
        for term in DRIFT_BLOCKLIST:
            # Case-insensitive replacement
            pattern = re.compile(re.escape(term), re.IGNORECASE)
            result = pattern.sub("", result)

        # Clean up multiple spaces
        result = re.sub(r'\s+', ' ', result)
        return result.strip()

    def _strip_acknowledgments(self, text: str) -> str:
        """Remove acknowledgment patterns."""
        result = text
        for pattern in ACKNOWLEDGMENT_PATTERNS:
            result = re.sub(pattern + r"[^.]*\.", "", result, flags=re.IGNORECASE)

        # Clean up multiple spaces
        result = re.sub(r'\s+', ' ', result)
        return result.strip()

    def has_drift(self, text: str) -> bool:
        """Check for drift terms."""
        text_lower = text.lower()
        for term in DRIFT_BLOCKLIST:
            if term in text_lower:
                return True
        return False

    def check_adjacent_drift(self, text: str, domain: Optional[str]) -> bool:
        """Check for domain-adjacent drift."""
        if not domain:
            return False

        text_lower = text.lower()
        adjacent_terms = ADJACENT_BLOCKLIST.get(domain, [])

        for term in adjacent_terms:
            if term in text_lower:
                return True
        return False

    def update_session(self, session: Session):
        """Update session with shell state."""
        session.iteration = self.iteration
        session.let_me_count = self.let_me_count
        session.from_kernel_state(self.kernel.state)


def get_iteration_info(iteration: int) -> dict:
    """Get information about an iteration for display."""
    mode = CaseDiscussionShell(CaseDiscussionKernel()).get_mode(iteration)

    mode_names = {
        Mode.FIRST_RESPONSE: "First Response",
        Mode.QUESTION_ONLY: "Question Only",
        Mode.HINGE: "Hinge Point",
        Mode.SYNTHESIS: "Synthesis",
    }

    mode_descriptions = {
        Mode.FIRST_RESPONSE: "Initial legal framework with first question",
        Mode.QUESTION_ONLY: "Focused question to gather specific information",
        Mode.HINGE: "Critical decision point in the consultation",
        Mode.SYNTHESIS: "Final legal assessment and recommendations",
    }

    return {
        "iteration": iteration,
        "mode": mode.value,
        "mode_name": mode_names.get(mode, mode.value),
        "mode_description": mode_descriptions.get(mode, ""),
        "is_hinge": mode == Mode.HINGE,
        "is_synthesis": mode == Mode.SYNTHESIS,
        "allows_framing": mode in [Mode.FIRST_RESPONSE, Mode.HINGE],
    }
