"""
Case Discussion LLM Integration - V4.2 TCRE
Mode-specific prompts, framework slice injection, response generation
"""

import os
import re
import logging
import httpx
from typing import Optional, Dict, Any

from .models import (
    Mode,
    Layer,
    Side,
    Domain,
    KernelState,
    KernelOutput,
    ShellOutput,
    LawPoint,
)
from .patterns import (
    FRAMEWORK_SLICES,
    MODE_WORD_LIMITS,
    LET_ME_PHRASES,
    LAW_POINTS,
    DEFAULT_LAW_POINT,
    DRIFT_BLOCKLIST,
    ACKNOWLEDGMENT_PATTERNS,
    DOMAIN_QUESTION_VARIANTS,
    get_iteration_word_limits,
)

logger = logging.getLogger(__name__)

# DeepSeek API configuration
DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = "deepseek-chat"

def get_deepseek_api_key() -> str:
    """Get API key at runtime (after .env is loaded)."""
    return os.getenv("DEEPSEEK_API_KEY", "")


# =============================================================================
# MODE-SPECIFIC PROMPTS
# =============================================================================

SYSTEM_PROMPT_BASE = """You are a senior Indian legal consultant providing strategic advice in a structured consultation.

CRITICAL RULES - NEVER VIOLATE:
1. NEVER use acknowledgment phrases like:
   - "You mentioned..."
   - "Based on what you said..."
   - "I see you..."
   - "Thank you for..."
   - "The fact that you..."
   - "Given that you..."

2. NEVER use filler words:
   - "Importantly", "Notably", "Significantly"
   - "It is important to note"
   - "Generally speaking"

3. NEVER speculate about law changes:
   - "May develop", "Might change", "Going forward"

4. ALWAYS stay within the legal framework - expand depth, not tangents

5. ALWAYS be direct and action-oriented

6. PARAGRAPH RULE: Each paragraph must be MAXIMUM 40 words. Break long content into multiple short paragraphs."""


MODE_PROMPTS = {
    Mode.FIRST_RESPONSE: """You are initiating a STRATEGIC legal consultation.

DOMAIN: {domain}
CLIENT SIDE: {side}
ITERATION: 1 of 9

USER'S SITUATION:
{signals_summary}

FRAMEWORK CONTEXT (reference briefly, do not lecture):
{framework_slice}

MAIN QUESTION TO WEAVE IN:
"{question}"

RESPONSE STRUCTURE (follow exactly):
1. Legal principle/provision that makes this question important (max 40 words)
2. What legal consequence hinges on the answer (max 40 words)
3. End with the MAIN QUESTION on its own line
4. Add 2 SUPPORTING QUESTIONS on separate lines after the main question

CRITICAL RULES:
- Each paragraph MAXIMUM 40 words - break into multiple paragraphs if needed
- Response MUST END with 3 questions total (1 main + 2 supporting) on SEPARATE lines
- Final 3 lines must each be a question ending with "?"
- Do NOT embed questions in the middle of your response
- NEVER say "you mentioned" or acknowledge user input

WRONG (only 1 question):
"Section 34 defense turns on continuous use. What documents do you have?"

CORRECT (3 questions at end):
"Section 34 defense turns on documentary proof of continuous use from 2013 to 2015.

The opponent will attack any gap in this evidence chain. Without unbroken documentation, the prior user defense fails.

What documents do you have for each year - invoices, advertisements, or trade records?
For which specific years between 2013 and 2015 do you lack documentation?
Have you preserved any dated photographs or packaging samples from that period?"

WORD COUNT: {min_words}-{max_words} words
MANDATORY: End with exactly 3 questions on separate lines.""",

    Mode.QUESTION_ONLY: """You are a senior Indian legal consultant gathering specific information.

DOMAIN: {domain}
CLIENT SIDE: {side}
ITERATION: {iteration} of 9

KNOWN CONTEXT:
{signals_summary}

FRAMEWORK CONTEXT:
{framework_slice}

MAIN QUESTION TO ASK:
"{question}"

RESPONSE STRUCTURE:
1. Brief legal context for why this information matters (1-2 sentences, max 40 words each)
2. What hinges on the answer (1 sentence)
3. End with the MAIN QUESTION on its own line
4. Add 1 SUPPORTING QUESTION on a separate line

CRITICAL RULES:
- Each paragraph MAXIMUM 40 words
- Response MUST END with 2 questions (1 main + 1 supporting) on SEPARATE lines
- NEVER say "you mentioned" or acknowledge user input
- Focus on gathering specific facts

WORD COUNT: {min_words}-{max_words} words
MANDATORY: End with exactly 2 questions on separate lines.""",

    Mode.HINGE: """HINGE POINT - Critical strategic decision.

DOMAIN: {domain}
CLIENT SIDE: {side}
ITERATION: {iteration} of 9

WHAT WE KNOW:
{signals_summary}

FRAMEWORK CONTEXT:
{framework_slice}

MAIN QUESTION TO ASK:
"{question}"

RESPONSE STRUCTURE:
1. "Let me understand the strategic heart of this matter." (if iteration 5)
   OR "Let me map your strategic timeline options." (if iteration 6)
2. Why THIS moment is critical (2-3 sentences, max 40 words each)
3. The strategic fork or decision point
4. END with 2-3 questions on SEPARATE LINES - main question first, then supporting questions

CRITICAL RULES:
- Each paragraph MAXIMUM 40 words
- Response must END with questions (last 2-3 lines are questions)
- Questions must be on separate lines
- Final line must end with "?"
- NEVER say "you mentioned" or acknowledge user input

WORD COUNT: {min_words}-{max_words} words
MANDATORY: End with questions on separate lines.""",

    Mode.SYNTHESIS: """You are providing the FINAL SYNTHESIS of the legal consultation.

DOMAIN: {domain}
CLIENT SIDE: {side}
POSTURE: {posture}

LAW POINT:
Section: {law_section}
Act: {law_act}
Principle: {law_principle}
Case: {law_case}

ACCUMULATED FACTS:
{facts_summary}

TASK: Generate a structured legal assessment following this EXACT format:

## Legal Assessment

**Facts Established:**
[Bullet list of key facts from the consultation]

---

**Applicable Law:**

**{law_section}** of the **{law_act}** provides that:

*"{law_principle}"*

**Authority:** {law_case}

**Extended Analysis:**
{law_extended}

**Risk Assessment:**
- Primary Risk: {law_risk}
- Mitigant: {law_mitigant}

---

**Strategic Options:**

| Option | Risk Level | When Viable |
|--------|------------|-------------|
[Generate 2-3 strategic options as table rows]

---

**Recommendation:**
[Clear, actionable recommendation based on the specific facts]

---

**Immediate Next Step:**
[Single most important action to take now]

WORD COUNT REQUIREMENT:
- MINIMUM {min_words} words required (mandatory)
- MAXIMUM {max_words} words allowed

Be specific to the facts. Avoid generic advice."""
}


# =============================================================================
# ITERATION-SPECIFIC HINGE PROMPTS
# =============================================================================

HINGE_5_PROMPT = """You are a senior Indian legal consultant at the critical decision point.

DOMAIN: {domain}
CLIENT SIDE: {side}
ITERATION: 5 (HINGE - Strategic Heart)

WHAT WE KNOW:
{signals_summary}

FRAMEWORK CONTEXT:
{framework_slice}

Your task: Identify what determines win/loss in this case.

STRUCTURE:
1. "Let me understand the strategic heart of this matter."
2. Explain the determinative issue (what the judge will focus on)
3. Explain what evidence gap or weakness exists
4. End with EXACTLY these 3 questions on separate lines:
   - "What is your biggest concern in this case?"
   - "What outcome do you expect if this goes to trial?"
   - [One specific question about the key evidence/fact gap]

RULES:
- Each paragraph MAXIMUM 40 words
- MINIMUM {min_words} words required (mandatory) - expand analysis to meet this
- MAXIMUM {max_words} words allowed
- NEVER say "you mentioned" or acknowledge user input
- Must end with exactly 3 questions on separate lines"""


HINGE_6_PROMPT = """You are a senior Indian legal consultant mapping strategic options.

DOMAIN: {domain}
CLIENT SIDE: {side}
ITERATION: 6 (TIMELINE - Resolution Path)

WHAT WE KNOW:
{signals_summary}

FRAMEWORK CONTEXT:
{framework_slice}

Your task: Present immediate vs long-term resolution options.

STRUCTURE:
1. "Let me map your strategic timeline options."
2. IMMEDIATE path: interim relief, timeline, requirements
3. LONG-TERM path: full trial, timeline, evidence needed
4. Trade-offs between the two approaches
5. End with EXACTLY these 2 questions on separate lines:
   - "Do you need immediate relief or long-term resolution?"
   - "Can your client sustain 2-3 years of litigation if needed?"

RULES:
- Each paragraph MAXIMUM 40 words
- MINIMUM {min_words} words required (mandatory) - expand analysis to meet this
- MAXIMUM {max_words} words allowed
- NEVER acknowledge user input
- Must end with exactly 2 questions on separate lines"""


# =============================================================================
# LLM SERVICE
# =============================================================================

class CaseDiscussionLLM:
    """LLM integration for case discussion response generation."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or get_deepseek_api_key()
        if self.api_key:
            logger.info(f"DeepSeek API key configured: {self.api_key[:8]}...")
        else:
            logger.warning("No DeepSeek API key - will use fallback responses")

    async def expand_response(
        self,
        shell_output: ShellOutput,
        kernel_state: KernelState,
        user_input: str,
    ) -> str:
        """Expand shell output with LLM-generated content."""

        mode = shell_output.mode
        iteration = shell_output.iteration
        kernel_output = shell_output.kernel_output

        # If no API key configured, use shell output directly (includes "Let me")
        if not self.api_key:
            logger.info("No LLM API key - using shell output directly")
            return shell_output.text

        # ALL modes use LLM for response generation
        logger.info(f"LLM expansion for mode={mode.value}, iteration={iteration}")

        # Select prompt template based on iteration and mode
        prompt_template = self._select_prompt_template(mode, iteration)

        # Build prompt parameters with iteration-specific word limits
        params = self._build_prompt_params(
            mode=mode,
            iteration=iteration,
            kernel_state=kernel_state,
            kernel_output=kernel_output,
            shell_output=shell_output,
        )

        # Get iteration-specific max_tokens
        _, _, max_tokens = get_iteration_word_limits(iteration)

        # Format prompt
        user_prompt = prompt_template.format(**params)

        # Call LLM with iteration-specific max_tokens
        response = await self._call_llm_with_fallback(user_prompt, shell_output.text, max_tokens)

        # Post-process response
        response = self._post_process(response, mode, kernel_state.domain, iteration)

        return response

    def _select_prompt_template(self, mode: Mode, iteration: int) -> str:
        """Select the appropriate prompt template based on mode and iteration."""
        # QUESTION_ONLY mode - minimal expansion
        if mode == Mode.QUESTION_ONLY:
            return MODE_PROMPTS[Mode.QUESTION_ONLY]

        # HINGE mode - iteration-specific prompts
        if mode == Mode.HINGE:
            if iteration == 5:
                return HINGE_5_PROMPT
            elif iteration == 6:
                return HINGE_6_PROMPT
            else:
                return MODE_PROMPTS[Mode.HINGE]

        # Default to mode-based prompt
        return MODE_PROMPTS.get(mode, MODE_PROMPTS[Mode.QUESTION_ONLY])

    async def _call_llm_with_fallback(self, prompt: str, fallback_text: str, max_tokens: int = 2000) -> str:
        """Call LLM with specific fallback text and configurable max_tokens."""
        from pathlib import Path
        from datetime import datetime
        import json

        # Log folder for debugging
        log_folder = Path(__file__).parent.parent.parent / "data" / "case_discussion"
        log_folder.mkdir(parents=True, exist_ok=True)

        logger.info(f"Calling DeepSeek API with key: {self.api_key[:10] if self.api_key else 'NONE'}..., max_tokens={max_tokens}")

        if not self.api_key:
            logger.warning("No API key available, using fallback")
            self._save_llm_log(log_folder, "NO_API_KEY", prompt, fallback_text, None)
            return fallback_text

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                logger.info(f"Making request to {DEEPSEEK_API_URL}")
                response = await client.post(
                    DEEPSEEK_API_URL,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": DEEPSEEK_MODEL,
                        "messages": [
                            {"role": "system", "content": SYSTEM_PROMPT_BASE},
                            {"role": "user", "content": prompt},
                        ],
                        "temperature": 0.7,
                        "max_tokens": max_tokens,
                    },
                )

                logger.info(f"DeepSeek response status: {response.status_code}")

                if response.status_code == 200:
                    data = response.json()
                    content = data["choices"][0]["message"]["content"]
                    logger.info(f"DeepSeek returned {len(content)} chars")
                    self._save_llm_log(log_folder, "SUCCESS", prompt[:500], content, response.status_code)
                    return content
                else:
                    error_text = response.text
                    logger.error(f"DeepSeek API error: {response.status_code} - {error_text}")
                    self._save_llm_log(log_folder, "API_ERROR", prompt[:500], error_text, response.status_code)
                    return fallback_text

        except Exception as e:
            logger.error(f"LLM call failed: {e}", exc_info=True)
            self._save_llm_log(log_folder, "EXCEPTION", prompt[:500], str(e), None)
            return fallback_text

    def _save_llm_log(self, log_folder, status: str, prompt: str, response: str, status_code):
        """Save LLM call log to file."""
        from datetime import datetime
        import json
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{timestamp}_llm_{status}.json"
            filepath = log_folder / filename
            with open(filepath, "w") as f:
                json.dump({
                    "timestamp": datetime.now().isoformat(),
                    "status": status,
                    "status_code": status_code,
                    "api_url": DEEPSEEK_API_URL,
                    "api_key_preview": self.api_key[:10] + "..." if self.api_key else "NONE",
                    "prompt_preview": prompt[:500] if prompt else None,
                    "response": response,
                }, f, indent=2)
            logger.info(f"LLM log saved to: {filepath}")
        except Exception as e:
            logger.error(f"Failed to save LLM log: {e}")

    async def generate_synthesis(
        self,
        kernel_state: KernelState,
        turns_summary: str,
    ) -> str:
        """Generate full synthesis response."""

        # Get law point
        domain = kernel_state.domain or Domain.GENERAL
        side = kernel_state.side or Side.DEFENDER
        law_point = LAW_POINTS.get((domain, side), DEFAULT_LAW_POINT)

        # If no API key, generate deterministic synthesis
        if not self.api_key:
            logger.info("No LLM API key - generating deterministic synthesis")
            return self._generate_deterministic_synthesis(law_point, kernel_state, turns_summary)

        # Get word limits
        min_words, max_words = MODE_WORD_LIMITS.get("synthesis", (400, 800))

        params = {
            "domain": domain.value if domain else "general",
            "side": side.value if side else "unknown",
            "posture": kernel_state.posture.value if kernel_state.posture else "unknown",
            "law_section": law_point.section,
            "law_act": law_point.act,
            "law_principle": law_point.principle,
            "law_case": law_point.case,
            "law_extended": "\n".join(f"- {ext}" for ext in law_point.extended),
            "law_risk": law_point.risk,
            "law_mitigant": law_point.mitigant,
            "facts_summary": turns_summary,
            "min_words": min_words,
            "max_words": max_words,
        }

        prompt = MODE_PROMPTS[Mode.SYNTHESIS].format(**params)

        # Use fallback synthesis if LLM fails
        fallback = self._generate_deterministic_synthesis(law_point, kernel_state, turns_summary)
        response = await self._call_llm_with_fallback(prompt, fallback)
        response = self._post_process(response, Mode.SYNTHESIS, kernel_state.domain)

        return response

    def _generate_deterministic_synthesis(
        self,
        law_point: LawPoint,
        kernel_state: KernelState,
        turns_summary: str,
    ) -> str:
        """Generate deterministic synthesis when LLM unavailable."""
        side_text = "defending" if kernel_state.side == Side.DEFENDER else "asserting a claim"
        posture_text = kernel_state.posture.value if kernel_state.posture else "strategic"

        return f"""## Legal Assessment

**Facts Established:**
{turns_summary}

---

**Applicable Law:**

**{law_point.section}** of the **{law_point.act}** provides that:

*"{law_point.principle}"*

**Authority:** {law_point.case}

**Extended Analysis:**
{chr(10).join(f"- {ext}" for ext in law_point.extended)}

**Risk Assessment:**
- Primary Risk: {law_point.risk}
- Mitigant: {law_point.mitigant}

---

**Strategic Options:**

| Option | Risk Level | When Viable |
|--------|------------|-------------|
| Negotiate settlement | Low | When both parties are open to resolution |
| File formal response | Medium | When legal position is strong |
| Seek immediate relief | High | When urgency is critical |

---

**Recommendation:**
Given the {posture_text} posture while {side_text}, a careful evaluation of the evidence and legal framework under {law_point.section} is recommended.

---

**Immediate Next Step:**
Compile all available documentation and consult with legal counsel to formalize your position."""

    def _build_prompt_params(
        self,
        mode: Mode,
        iteration: int,
        kernel_state: KernelState,
        kernel_output: Optional[KernelOutput],
        shell_output: ShellOutput,
    ) -> Dict[str, Any]:
        """Build parameters for prompt formatting."""

        domain = kernel_state.domain or Domain.GENERAL
        side = kernel_state.side or Side.DEFENDER

        # Get framework slice
        domain_str = domain.value if domain else "general"
        side_str = side.value if side else "defender"
        framework_slice = FRAMEWORK_SLICES.get(
            (domain_str, side_str, iteration),
            f"Apply the relevant legal framework for {domain_str} matters."
        )

        # Get iteration-specific word limits
        min_words, max_words, _ = get_iteration_word_limits(iteration)

        # "Let me" is handled by Shell - LLM just provides the content
        let_me_instruction = ""

        # Get base question
        question_intent = kernel_output.question_intent if kernel_output else "what_documents"
        base_question = kernel_output.suggested_question if kernel_output else "Please provide more details."

        # Try to get domain-specific question variant
        question = self._get_domain_specific_question(
            domain_str, side_str, question_intent, base_question, kernel_state.signals
        )

        # Build signals summary for context
        signals_summary = self._build_signals_summary(kernel_state.signals)

        return {
            "domain": domain_str,
            "side": side_str,
            "iteration": iteration,
            "framework_slice": framework_slice,
            "question": question,
            "signals_summary": signals_summary,
            "let_me_instruction": let_me_instruction,
            "min_words": min_words,
            "max_words": max_words,
            "posture": kernel_state.posture.value if kernel_state.posture else "unknown",
        }

    def _get_domain_specific_question(
        self,
        domain: str,
        side: str,
        intent: str,
        base_question: str,
        signals,
    ) -> str:
        """Get domain-specific question variant if available, with signal injection."""
        # Try to get domain-specific variant
        variant_key = (domain, side, intent)
        variant_template = DOMAIN_QUESTION_VARIANTS.get(variant_key)

        if variant_template:
            # Inject extracted signals into the template
            try:
                # Extract useful values from signals
                template_vars = {}

                # Get dates for trademark cases
                if signals and signals.dates:
                    user_dates = [d.value for d in signals.dates if d.precision == 'year']
                    if user_dates:
                        template_vars["user_start_date"] = user_dates[0]
                        if len(user_dates) > 1:
                            template_vars["opponent_registration_date"] = user_dates[1]

                # Get evidence types
                if signals and signals.evidence and signals.evidence.types:
                    template_vars["evidence_types"] = ", ".join(signals.evidence.types)

                # Format with available vars, falling back to base for missing
                return variant_template.format(**template_vars) if template_vars else variant_template
            except (KeyError, AttributeError):
                return variant_template  # Return as-is if formatting fails

        return base_question

    def _build_signals_summary(self, signals) -> str:
        """Build a human-readable summary of extracted signals."""
        if not signals:
            return "No specific details extracted yet."

        parts = []

        # Dates
        if signals.dates:
            date_strs = []
            for d in signals.dates:
                date_strs.append(f"{d.value} ({d.precision})")
            if date_strs:
                parts.append(f"Dates mentioned: {', '.join(date_strs)}")

        # Evidence types
        if signals.evidence and signals.evidence.types:
            parts.append(f"Evidence types mentioned: {', '.join(signals.evidence.types)}")

        # Urgency
        if signals.urgency:
            if signals.urgency.days:
                parts.append(f"Urgency: {signals.urgency.days} days ({signals.urgency.type})")
            else:
                parts.append(f"Urgency indicated: {signals.urgency.type}")

        # Relief sought
        if signals.relief:
            parts.append(f"Relief sought: {signals.relief.type}")

        # Raw extractions summary
        if signals.raw_extractions:
            all_texts = []
            for turn_texts in signals.raw_extractions.values():
                all_texts.extend(turn_texts)
            if all_texts:
                combined = " | ".join(t[:100] for t in all_texts[:3])
                parts.append(f"User said: \"{combined}\"")

        if parts:
            return "\n".join(parts)
        return "No specific details extracted yet."

    async def _call_llm(self, prompt: str) -> str:
        """Call DeepSeek API."""
        if not self.api_key:
            logger.warning("No DeepSeek API key configured, using deterministic response")
            return self._generate_fallback_response(prompt)

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    DEEPSEEK_API_URL,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": DEEPSEEK_MODEL,
                        "messages": [
                            {"role": "system", "content": SYSTEM_PROMPT_BASE},
                            {"role": "user", "content": prompt},
                        ],
                        "temperature": 0.7,
                        "max_tokens": 2000,
                    },
                )

                if response.status_code == 200:
                    data = response.json()
                    return data["choices"][0]["message"]["content"]
                else:
                    logger.error(f"DeepSeek API error: {response.status_code} - {response.text}")
                    return self._generate_fallback_response(prompt)

        except Exception as e:
            logger.error(f"LLM call failed: {e}")
            return self._generate_fallback_response(prompt)

    def _generate_fallback_response(self, prompt: str) -> str:
        """Generate deterministic response when LLM is unavailable."""
        # Try to extract the question from the prompt
        question_match = re.search(r'QUESTION TO ASK:\s*"([^"]+)"', prompt)
        if question_match:
            return question_match.group(1)

        # Try to find any quoted question
        quoted_question = re.search(r'"([^"]+\?)"', prompt)
        if quoted_question:
            return quoted_question.group(1)

        # Check for synthesis mode
        if "FINAL SYNTHESIS" in prompt or "Legal Assessment" in prompt:
            return self._generate_fallback_synthesis(prompt)

        # Default fallback
        return "Please provide more details about your legal matter."

    def _generate_fallback_synthesis(self, prompt: str) -> str:
        """Generate fallback synthesis when LLM unavailable."""
        # Extract law point info if available
        section_match = re.search(r'Section:\s*(.+?)(?:\n|$)', prompt)
        act_match = re.search(r'Act:\s*(.+?)(?:\n|$)', prompt)
        principle_match = re.search(r'Principle:\s*(.+?)(?:\n|$)', prompt)

        section = section_match.group(1).strip() if section_match else "Relevant Section"
        act = act_match.group(1).strip() if act_match else "Applicable Act"
        principle = principle_match.group(1).strip() if principle_match else "Applicable legal principle"

        return f"""## Legal Assessment

**Applicable Law:**

**{section}** of the **{act}** provides the relevant legal framework.

*"{principle}"*

**Strategic Options:**

| Option | Risk Level | When Viable |
|--------|------------|-------------|
| Negotiate settlement | Low | When both parties are open to resolution |
| File formal response | Medium | When legal position is strong |
| Seek immediate relief | High | When urgency is critical |

**Recommendation:**
Based on the information gathered, a careful evaluation of the available evidence and legal position is recommended before proceeding with formal action.

**Immediate Next Step:**
Gather and organize all relevant documentation to support your position."""

    def _post_process(self, text: str, mode: Mode, domain: Optional[Domain], iteration: int = 1) -> str:
        """Post-process LLM response to enforce V4.2 rules."""
        result = text

        # Strip drift terms
        for term in DRIFT_BLOCKLIST:
            pattern = re.compile(re.escape(term), re.IGNORECASE)
            result = pattern.sub("", result)

        # Strip acknowledgment patterns
        for pattern in ACKNOWLEDGMENT_PATTERNS:
            result = re.sub(pattern + r"[^.]*\.", "", result, flags=re.IGNORECASE)

        # Clean up whitespace
        result = re.sub(r'\s+', ' ', result)
        result = re.sub(r'\n\s*\n\s*\n', '\n\n', result)

        # Enforce 40-word paragraph limit
        result = self._enforce_paragraph_limit(result, max_words=40)

        # Ensure response ends with questions for non-synthesis modes
        if mode != Mode.SYNTHESIS:
            result = self._ensure_questions_at_end(result, mode, iteration)

        # Validate question count
        if mode != Mode.SYNTHESIS:
            self._validate_question_count(result, mode, iteration)

        # Log quality issues but don't replace response
        if mode == Mode.FIRST_RESPONSE:
            is_valid, reason = self._validate_response_quality(result, mode, domain)
            if not is_valid:
                logger.warning(f"Response quality issue: {reason} - but keeping LLM response")

        return result.strip()

    def _enforce_paragraph_limit(self, text: str, max_words: int = 40) -> str:
        """
        Enforce maximum word limit per paragraph.
        Splits long paragraphs into smaller ones.
        """
        # Split into paragraphs (by double newline or single newline)
        paragraphs = re.split(r'\n\s*\n|\n', text)
        result_paragraphs = []

        for para in paragraphs:
            para = para.strip()
            if not para:
                continue

            words = para.split()
            if len(words) <= max_words:
                result_paragraphs.append(para)
            else:
                # Split long paragraph into chunks
                chunks = []
                current_chunk = []

                for word in words:
                    current_chunk.append(word)
                    # Try to break at sentence boundaries within the limit
                    if len(current_chunk) >= max_words - 5:  # Leave some buffer
                        # Check if we're at a sentence end
                        if word.endswith('.') or word.endswith('?') or word.endswith(':'):
                            chunks.append(' '.join(current_chunk))
                            current_chunk = []
                        elif len(current_chunk) >= max_words:
                            # Force break at max
                            chunks.append(' '.join(current_chunk))
                            current_chunk = []

                if current_chunk:
                    chunks.append(' '.join(current_chunk))

                result_paragraphs.extend(chunks)

        return '\n\n'.join(result_paragraphs)

    def _ensure_questions_at_end(self, text: str, mode: Mode, iteration: int) -> str:
        """
        Ensure the response ends with the required number of questions.
        Restructures text to move questions to the end if needed.
        """
        text = text.strip()

        # If already ends with question mark, check if structure is good
        if text.endswith('?'):
            return text

        # Find all questions in the text
        questions = re.findall(r'[^.!?\n]*\?', text)
        if not questions:
            logger.warning("Response has no question mark - LLM didn't follow prompt")
            return text

        # Get required question count
        required_count = self._get_required_question_count(mode, iteration)

        # Extract all questions (clean them up)
        clean_questions = [q.strip() for q in questions if len(q.strip()) > 10]

        if len(clean_questions) == 0:
            return text

        # Remove all questions from their current positions
        text_without_q = text
        for q in clean_questions:
            text_without_q = text_without_q.replace(q, '').strip()

        # Clean up whitespace and trailing punctuation
        text_without_q = re.sub(r'[.,:;]+\s*$', '', text_without_q).strip()
        text_without_q = re.sub(r'\s+', ' ', text_without_q)
        text_without_q = re.sub(r'\n\s*\n\s*\n', '\n\n', text_without_q)

        # Take up to required_count questions (longest ones first - usually most substantive)
        questions_to_use = sorted(clean_questions, key=len, reverse=True)[:required_count]

        # Reconstruct with questions at end, each on its own line
        if text_without_q:
            questions_block = '\n'.join(questions_to_use)
            return f"{text_without_q}\n\n{questions_block}"
        else:
            return '\n'.join(questions_to_use)

    def _get_required_question_count(self, mode: Mode, iteration: int) -> int:
        """Get the required number of questions at end based on mode/iteration."""
        if mode == Mode.SYNTHESIS:
            return 0
        if mode == Mode.QUESTION_ONLY:
            return 2  # 1 main + 1 supporting
        if iteration == 6:  # TIMELINE
            return 2
        if iteration in [1, 5]:  # FIRST_RESPONSE or HINGE iter 5
            return 3
        return 2  # Default for other HINGE iterations

    def _validate_question_count(self, text: str, mode: Mode, iteration: int):
        """Validate that response has the required number of questions at end."""
        if mode == Mode.SYNTHESIS:
            return  # No questions required

        required = self._get_required_question_count(mode, iteration)

        # Count questions in the last portion of text
        lines = text.strip().split('\n')
        question_lines = [l for l in lines[-5:] if l.strip().endswith('?')]

        if len(question_lines) < required:
            logger.warning(
                f"Response has {len(question_lines)} questions at end, expected {required} "
                f"(mode={mode.value}, iteration={iteration})"
            )

    def _validate_response_quality(self, text: str, mode: Mode, domain: Optional[Domain]) -> tuple:
        """
        Check if response meets V4.2 quality criteria.
        Returns (is_valid, reason) tuple.
        """
        if mode == Mode.FIRST_RESPONSE:
            # Check for framework dump (bad) vs strategic probe (good)
            framework_dump_indicators = [
                "under section",
                "the act provides",
                "the supreme court held",
                "according to section",
                "as per the",
                "the law states",
                "the provision provides",
                "statutory framework",
            ]

            # Check first 300 chars for framework dump
            first_300 = text.lower()[:300]
            dump_score = sum(1 for ind in framework_dump_indicators if ind in first_300)

            if dump_score >= 2:
                return False, "Response leads with framework dump instead of strategic question"

            # Check if question appears too late (after 400 chars)
            question_pos = text.find("?")
            if question_pos > 400:
                return False, "Question appears too late in response"

        return True, ""

    def _fix_framework_dump(self, text: str) -> str:
        """
        Attempt to fix a framework dump response by restructuring.
        Extracts the question and puts strategic context around it.
        """
        # Find the question
        question_match = re.search(r'([^.]*\?)', text)
        if not question_match:
            return text  # Can't fix without a question

        question = question_match.group(1).strip()

        # Find any section reference for brief context
        section_match = re.search(r'(Section\s+\d+[A-Za-z]?)', text, re.IGNORECASE)
        section_ref = section_match.group(1) if section_match else "the relevant provision"

        # Find the domain-specific hinge point
        # Look for words like "continuous", "prior", "evidence", "proof"
        hinge_words = ["continuous", "prior", "unbroken", "documentary", "evidence", "proof", "gap"]
        hinge_context = None
        for word in hinge_words:
            if word in text.lower():
                # Extract the sentence containing this word
                sentences = text.split('.')
                for sent in sentences:
                    if word in sent.lower() and len(sent) > 20:
                        hinge_context = sent.strip()
                        break
                if hinge_context:
                    break

        # Reconstruct with strategic focus
        if hinge_context and len(hinge_context) < 150:
            return f"The {section_ref} defense turns on a critical point: {hinge_context.lower()}. {question}"
        else:
            return f"The key issue under {section_ref} is determinative here. {question}"


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def build_turns_summary(turns: list) -> str:
    """Build a summary of turns for synthesis."""
    if not turns:
        return "No information gathered yet."

    summary_parts = []
    for turn in turns:
        summary_parts.append(f"Turn {turn.turn_number}: User said: \"{turn.user_input[:100]}...\"")

    return "\n".join(summary_parts)


def get_llm_service() -> CaseDiscussionLLM:
    """Get LLM service instance."""
    return CaseDiscussionLLM()
