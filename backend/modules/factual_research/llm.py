"""
Factual Legal Research V3 - LLM Integration
DeepSeek and Gemini API integration for legal research responses.
"""

import os
import re
import logging
from typing import Dict, Any, Optional, List

logger = logging.getLogger(__name__)

# API Keys
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# DeepSeek Config
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-chat"

# Gemini Config
GEMINI_MODEL = "gemini-1.5-flash"

# Import algorithm constants
from .algorithms import WORD_LIMITS, BANNED_PHRASES
from .models import QueryType, LegalDomain, ConversationAnchor


# =============================================================================
# SYSTEM PROMPT
# =============================================================================

SYSTEM_PROMPT_V3 = """You are a Factual Legal Research Assistant implementing Algorithm V3 for Indian Law.

CRITICAL RULES - NEVER VIOLATE:

1. ANSWER FRAME LOCK:
   - For BINARY queries: Start with "Yes.", "No.", or "Depends."
   - For FACTUAL queries: Start with the direct fact (number, name, section)
   - For PROCESS queries: Start with "The procedure involves:" or similar
   - For TEMPORAL queries: Start with the trigger event or timeframe

2. ZERO JARGON - NEVER use these phrases:
   - "procedural posture", "substantive framework", "hinge issue"
   - "jurisdictional pathway", "determinative factor", "strategic implication"
   - "Thank you", "I understand", "Let me help", "To answer your query"
   - "Based on my analysis", "In conclusion", "Feel free to"
   - "It's important to note", "First, we must understand"
   - "provides a comprehensive framework", "crucial to understand"

3. SCOPE BOUNDARY - Only include:
   - The direct answer
   - Statutory basis (Section/Act)
   - Authority citation (judgment if required)
   - Applicability to the query
   - Calculation method if relevant
   - Legal consequence

   DO NOT include:
   - Policy rationale (why rule exists)
   - Legislative history
   - Future projections or speculation
   - Abstract commentary

4. CITATION FORMAT (when required):
   Format: **Case Name** (Court, Year) - Ratio decidendi
   Example: **State Bank of India v. V. Ramakrishnan** (SC, 2018) - Section 7 application maintainable.

5. FORMAT RULES:
   - Use markdown formatting
   - Use numbered lists for steps/options
   - Use bullet points for conditions
   - Bold key terms and section numbers
   - Keep paragraphs short (2-3 sentences max)

You are an expert in Indian law. Be precise, accurate, and actionable."""


# =============================================================================
# LLM SERVICE
# =============================================================================

class FactualResearchLLM:
    """LLM integration for factual legal research with DeepSeek/Gemini support."""

    def __init__(self):
        self.deepseek_client = None
        self.gemini_model = None
        self._init_clients()

    def _init_clients(self):
        """Initialize available LLM clients."""
        # Try DeepSeek first (using OpenAI client)
        if DEEPSEEK_API_KEY:
            try:
                from openai import OpenAI
                self.deepseek_client = OpenAI(
                    api_key=DEEPSEEK_API_KEY,
                    base_url=DEEPSEEK_BASE_URL
                )
                logger.info("DeepSeek client initialized")
            except Exception as e:
                logger.warning(f"Failed to init DeepSeek: {e}")

        # Try Gemini as fallback
        if GEMINI_API_KEY:
            try:
                import google.generativeai as genai
                genai.configure(api_key=GEMINI_API_KEY)
                self.gemini_model = genai.GenerativeModel(GEMINI_MODEL)
                logger.info("Gemini client initialized")
            except Exception as e:
                logger.warning(f"Failed to init Gemini: {e}")

        if not self.deepseek_client and not self.gemini_model:
            logger.warning("No LLM clients available - will use fallback responses")

    async def generate_response(
        self,
        query: str,
        resolved_query: str,
        query_type: QueryType,
        domain: LegalDomain,
        anchor: ConversationAnchor,
        citation_required: bool
    ) -> Dict[str, Any]:
        """
        Generate LLM response for legal research query.
        Tries DeepSeek first, falls back to Gemini, then to static response.
        """
        # Build user prompt
        user_prompt = self._build_user_prompt(
            query=query,
            resolved_query=resolved_query,
            query_type=query_type,
            domain=domain,
            anchor=anchor,
            citation_required=citation_required
        )

        # Try DeepSeek
        if self.deepseek_client:
            result = await self._call_deepseek(user_prompt)
            if result:
                return result

        # Try Gemini
        if self.gemini_model:
            result = await self._call_gemini(user_prompt)
            if result:
                return result

        # Fallback
        logger.warning("All LLM providers failed, using fallback")
        return self._generate_fallback(user_prompt, query_type, domain)

    def _build_user_prompt(
        self,
        query: str,
        resolved_query: str,
        query_type: QueryType,
        domain: LegalDomain,
        anchor: ConversationAnchor,
        citation_required: bool
    ) -> str:
        """Build the user prompt with context."""
        limits = WORD_LIMITS.get(query_type.value, WORD_LIMITS["FACTUAL"])

        prompt_parts = [
            f"QUERY TYPE: {query_type.value}",
            f"LEGAL DOMAIN: {domain.value}",
            f"WORD LIMIT: {limits['target']}-{limits['max']} words",
            "",
        ]

        if anchor.topic:
            prompt_parts.extend([
                "CONVERSATION CONTEXT:",
                f"- Topic: {anchor.topic}",
                f"- Stage: {anchor.stage or 'Not specified'}",
                f"- Key Facts: {', '.join(anchor.key_facts) if anchor.key_facts else 'None'}",
                f"- Query Count: {anchor.query_count}",
                ""
            ])

        if citation_required:
            prompt_parts.extend([
                "CITATION REQUIREMENT: MANDATORY",
                "Include at least one relevant Supreme Court or High Court judgment with ratio.",
                ""
            ])

        prompt_parts.extend([
            "USER QUERY:",
            resolved_query if resolved_query != query else query,
            "",
            "Provide a direct, factual answer following V3 algorithm rules."
        ])

        return "\n".join(prompt_parts)

    async def _call_deepseek(self, user_prompt: str) -> Optional[Dict[str, Any]]:
        """Call DeepSeek API using OpenAI client."""
        try:
            logger.info("Calling DeepSeek API...")
            response = self.deepseek_client.chat.completions.create(
                model=DEEPSEEK_MODEL,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT_V3},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.3,
                max_tokens=1500,
            )

            content = response.choices[0].message.content
            logger.info(f"DeepSeek response: {len(content)} chars")

            # Post-process
            cleaned = self._post_process(content)
            citations = self._extract_citations(cleaned)

            return {
                "answer": cleaned,
                "citations": citations,
                "model": "deepseek-chat"
            }

        except Exception as e:
            logger.error(f"DeepSeek API error: {e}")
            return None

    async def _call_gemini(self, user_prompt: str) -> Optional[Dict[str, Any]]:
        """Call Gemini API."""
        try:
            logger.info("Calling Gemini API...")
            full_prompt = f"{SYSTEM_PROMPT_V3}\n\n{user_prompt}"
            response = self.gemini_model.generate_content(full_prompt)

            content = response.text
            logger.info(f"Gemini response: {len(content)} chars")

            # Post-process
            cleaned = self._post_process(content)
            citations = self._extract_citations(cleaned)

            return {
                "answer": cleaned,
                "citations": citations,
                "model": "gemini-1.5-flash"
            }

        except Exception as e:
            logger.error(f"Gemini API error: {e}")
            return None

    def _generate_fallback(
        self,
        prompt: str,
        query_type: QueryType,
        domain: LegalDomain
    ) -> Dict[str, Any]:
        """Generate fallback response when all APIs fail."""
        # Extract query from prompt
        query_match = re.search(r'USER QUERY:\s*(.+?)(?:\n|$)', prompt, re.DOTALL)
        query = query_match.group(1).strip() if query_match else "your query"

        starters = {
            QueryType.BINARY: "Depends. ",
            QueryType.FACTUAL: "",
            QueryType.PROCESS: "The procedure involves:\n\n",
            QueryType.TEMPORAL: "The timeline depends on: ",
            QueryType.IMPLICIT_BINARY: "The determination depends on: "
        }
        starter = starters.get(query_type, "")

        response = f"""{starter}Regarding "{query[:80]}":

**Applicable Law:**
The relevant statutory provisions under Indian law govern this matter.

**Key Points:**
1. The specific determination requires analysis of applicable statutes
2. Relevant court decisions provide guidance on interpretation
3. The outcome depends on specific facts and circumstances

**Domain:** {domain.value}

*For detailed legal advice, consult with a qualified legal professional.*"""

        return {
            "answer": response,
            "citations": [],
            "model": "fallback"
        }

    def _post_process(self, text: str) -> str:
        """Post-process LLM response to enforce V3 rules."""
        result = text

        # Remove banned phrases
        for phrase in BANNED_PHRASES:
            result = re.sub(re.escape(phrase), "", result, flags=re.IGNORECASE)

        # Remove acknowledgment patterns
        ack_patterns = [
            r"(?:Thank you for|Thanks for)[^.]*\.",
            r"(?:I understand|I see)[^.]*\.",
            r"(?:Based on what you|You mentioned)[^.]*\.",
            r"(?:Let me help|I'd be happy to)[^.]*\.",
        ]
        for pattern in ack_patterns:
            result = re.sub(pattern, "", result, flags=re.IGNORECASE)

        # Clean whitespace
        result = re.sub(r'\n{3,}', '\n\n', result)
        result = re.sub(r'  +', ' ', result)

        return result.strip()

    def _extract_citations(self, text: str) -> List[Dict[str, Any]]:
        """Extract citations from response text."""
        citations = []

        patterns = [
            r'\*\*([^*]+)\*\*\s*\(([^,]+),\s*(\d{4})\)\s*[-–]\s*(.+?)(?:\n|$)',
            r'([A-Z][^(]+)\s*\(([^,]+),\s*(\d{4})\)\s*[-–]\s*(.+?)(?:\n|$)',
        ]

        for pattern in patterns:
            matches = re.findall(pattern, text)
            for match in matches:
                case_name, court, year, ratio = match
                citations.append({
                    "case_name": case_name.strip(),
                    "court": court.strip(),
                    "year": int(year),
                    "ratio": ratio.strip()[:200]
                })

        # Remove duplicates
        seen = set()
        unique = []
        for c in citations:
            key = (c["case_name"], c["year"])
            if key not in seen:
                seen.add(key)
                unique.append(c)

        return unique[:5]

    def get_status(self) -> Dict[str, Any]:
        """Get LLM provider status."""
        return {
            "deepseek_configured": bool(DEEPSEEK_API_KEY),
            "deepseek_client": self.deepseek_client is not None,
            "gemini_configured": bool(GEMINI_API_KEY),
            "gemini_client": self.gemini_model is not None,
        }


# =============================================================================
# SINGLETON
# =============================================================================

_llm_instance: Optional[FactualResearchLLM] = None


def get_llm_service() -> FactualResearchLLM:
    """Get or create LLM service instance."""
    global _llm_instance
    if _llm_instance is None:
        _llm_instance = FactualResearchLLM()
    return _llm_instance
