"""
Name Resolver - Handle name variations in property documents
Handles: Hindi/English transliteration, abbreviations, titles, aliases
"""

import re
import logging
from typing import List, Dict, Optional, Set, Tuple
from dataclasses import dataclass, field
from collections import defaultdict

logger = logging.getLogger(__name__)

# Common Indian titles to remove
TITLES = [
    "Shri", "Shree", "Sri", "Smt", "Srimati", "Kumari", "Kumar",
    "Mr", "Mrs", "Ms", "Miss", "Dr", "Prof",
    "श्री", "श्रीमती", "कुमारी", "कुमार", "डॉ",
    "Late", "L/", "S/o", "D/o", "W/o", "C/o"
]

# Common name suffixes
SUFFIXES = ["Ji", "ji", "Sahab", "Sahib", "Babu", "जी", "साहब"]


@dataclass
class ResolvedName:
    """A resolved/canonical name with all variations."""
    canonical: str
    variations: List[str] = field(default_factory=list)
    sources: List[Dict] = field(default_factory=list)  # page, position references
    confidence: float = 1.0


class NameResolver:
    """
    Resolve name variations in property documents.

    Handles:
    - Hindi to English transliteration
    - Abbreviations (R. Kumar → Rajesh Kumar)
    - Title removal (Shri, Mr., Dr.)
    - Fuzzy matching for typos
    """

    def __init__(self, similarity_threshold: float = 0.75):
        self.similarity_threshold = similarity_threshold
        self._names_cache: Dict[str, ResolvedName] = {}
        self._transliteration_available = self._check_transliteration()

    def _check_transliteration(self) -> bool:
        """Check if transliteration library is available."""
        try:
            from indic_transliteration import sanscript
            return True
        except ImportError:
            logger.warning("indic-transliteration not installed")
            return False

    def normalize(self, name: str) -> str:
        """
        Normalize a name to canonical form.

        Steps:
        1. Remove titles (Shri, Mr., etc.)
        2. Remove suffixes (Ji, Sahab)
        3. Transliterate Hindi to English
        4. Normalize spacing and case
        5. Expand abbreviations
        """
        if not name:
            return ""

        original = name
        name = name.strip()

        # Remove titles
        for title in TITLES:
            pattern = rf"^{re.escape(title)}\.?\s*"
            name = re.sub(pattern, "", name, flags=re.IGNORECASE)

        # Remove suffixes
        for suffix in SUFFIXES:
            pattern = rf"\s*{re.escape(suffix)}$"
            name = re.sub(pattern, "", name, flags=re.IGNORECASE)

        # Remove relationship indicators
        name = re.sub(r"\s*[SsDdWwCc]/[Oo]\s+\w+.*", "", name)

        # Transliterate Hindi to English
        if self._transliteration_available and self._contains_devanagari(name):
            name = self._transliterate_hindi(name)

        # Normalize spacing
        name = " ".join(name.split())

        # Title case
        name = name.title()

        # Common abbreviation expansions
        name = self._expand_abbreviations(name)

        logger.debug(f"Normalized '{original}' → '{name}'")
        return name

    def _contains_devanagari(self, text: str) -> bool:
        """Check if text contains Devanagari (Hindi) characters."""
        return any('\u0900' <= c <= '\u097F' for c in text)

    def _transliterate_hindi(self, text: str) -> str:
        """Transliterate Hindi text to English."""
        try:
            from indic_transliteration import sanscript
            from indic_transliteration.sanscript import transliterate

            # Only transliterate Devanagari portions
            result = []
            current_chunk = ""
            is_devanagari = False

            for char in text:
                if '\u0900' <= char <= '\u097F':
                    if not is_devanagari and current_chunk:
                        result.append(current_chunk)
                        current_chunk = ""
                    is_devanagari = True
                    current_chunk += char
                else:
                    if is_devanagari and current_chunk:
                        # Transliterate the Hindi chunk
                        transliterated = transliterate(
                            current_chunk,
                            sanscript.DEVANAGARI,
                            sanscript.ITRANS
                        )
                        result.append(transliterated)
                        current_chunk = ""
                    is_devanagari = False
                    current_chunk += char

            # Handle last chunk
            if current_chunk:
                if is_devanagari:
                    transliterated = transliterate(
                        current_chunk,
                        sanscript.DEVANAGARI,
                        sanscript.ITRANS
                    )
                    result.append(transliterated)
                else:
                    result.append(current_chunk)

            return "".join(result)

        except Exception as e:
            logger.warning(f"Transliteration failed: {e}")
            return text

    def _expand_abbreviations(self, name: str) -> str:
        """Expand common name abbreviations."""
        # Pattern: Single letter followed by period
        parts = name.split()
        expanded = []

        for part in parts:
            # Keep abbreviated initials as-is for matching
            # but standardize format (A. → A)
            if re.match(r'^[A-Z]\.$', part):
                expanded.append(part[0])
            else:
                expanded.append(part)

        return " ".join(expanded)

    def similarity(self, name1: str, name2: str) -> float:
        """
        Calculate similarity between two names.

        Uses combination of:
        - Token set ratio (handles word order)
        - Partial ratio (handles abbreviations)
        """
        try:
            from rapidfuzz import fuzz

            # Normalize both names
            n1 = self.normalize(name1)
            n2 = self.normalize(name2)

            if not n1 or not n2:
                return 0.0

            # Token set ratio handles word reordering
            token_score = fuzz.token_set_ratio(n1, n2) / 100.0

            # Partial ratio handles abbreviations
            partial_score = fuzz.partial_ratio(n1, n2) / 100.0

            # Weighted combination
            return token_score * 0.6 + partial_score * 0.4

        except ImportError:
            # Fallback to simple comparison
            return 1.0 if self.normalize(name1) == self.normalize(name2) else 0.0

    def find_matches(
        self,
        name: str,
        candidates: List[str],
        threshold: Optional[float] = None
    ) -> List[Tuple[str, float]]:
        """
        Find matching names from a list of candidates.

        Returns:
            List of (candidate, similarity_score) tuples, sorted by score
        """
        threshold = threshold or self.similarity_threshold
        matches = []

        for candidate in candidates:
            score = self.similarity(name, candidate)
            if score >= threshold:
                matches.append((candidate, score))

        return sorted(matches, key=lambda x: x[1], reverse=True)

    def resolve_all(
        self,
        names: List[str],
        sources: Optional[List[Dict]] = None
    ) -> Dict[str, ResolvedName]:
        """
        Resolve all names and group variations.

        Args:
            names: List of names to resolve
            sources: Optional list of source references (same length as names)

        Returns:
            Dict mapping canonical name to ResolvedName object
        """
        sources = sources or [{}] * len(names)
        clusters: Dict[str, ResolvedName] = {}

        for name, source in zip(names, sources):
            if not name or not name.strip():
                continue

            normalized = self.normalize(name)

            # Find existing cluster
            best_match = None
            best_score = 0.0

            for canonical in clusters:
                score = self.similarity(normalized, canonical)
                if score > best_score and score >= self.similarity_threshold:
                    best_score = score
                    best_match = canonical

            if best_match:
                # Add to existing cluster
                clusters[best_match].variations.append(name)
                clusters[best_match].sources.append(source)
            else:
                # Create new cluster
                clusters[normalized] = ResolvedName(
                    canonical=normalized,
                    variations=[name],
                    sources=[source],
                    confidence=1.0
                )

        return clusters

    def extract_names_from_text(self, text: str) -> List[str]:
        """
        Extract potential names from document text.

        Looks for patterns like:
        - "Shri/Smt [Name]"
        - "[Name] S/o [Father's Name]"
        - Names after "Seller:", "Buyer:", "Witness:"
        """
        names = []

        # Pattern 1: Title followed by name
        title_pattern = r"(?:Shri|Smt|Mr\.?|Mrs\.?|Ms\.?|Dr\.?)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})"
        for match in re.finditer(title_pattern, text):
            names.append(match.group(0))

        # Pattern 2: Role indicators
        role_pattern = r"(?:Seller|Buyer|Vendor|Purchaser|Witness|Party)[\s:]+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})"
        for match in re.finditer(role_pattern, text, re.IGNORECASE):
            names.append(match.group(1))

        # Pattern 3: S/o, D/o, W/o patterns
        relation_pattern = r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\s+[SDW]/[Oo]\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})"
        for match in re.finditer(relation_pattern, text):
            names.append(match.group(1))  # Person
            names.append(match.group(2))  # Parent/Spouse

        # Pattern 4: Hindi names (Devanagari)
        hindi_pattern = r"[\u0900-\u097F]+(?:\s+[\u0900-\u097F]+){1,3}"
        for match in re.finditer(hindi_pattern, text):
            names.append(match.group(0))

        return list(set(names))

    def generate_name_report(
        self,
        resolved_names: Dict[str, ResolvedName]
    ) -> Dict:
        """Generate a report of name variations for lawyer review."""
        report = {
            "total_unique_names": len(resolved_names),
            "names_with_variations": 0,
            "names": []
        }

        for canonical, resolved in resolved_names.items():
            name_entry = {
                "canonical": canonical,
                "variations": resolved.variations,
                "variation_count": len(resolved.variations),
                "sources": resolved.sources,
                "needs_review": len(set(resolved.variations)) > 1
            }
            report["names"].append(name_entry)

            if len(set(resolved.variations)) > 1:
                report["names_with_variations"] += 1

        # Sort by variation count (most variations first)
        report["names"].sort(key=lambda x: x["variation_count"], reverse=True)

        return report


# Convenience function
def resolve_names(names: List[str]) -> Dict[str, ResolvedName]:
    """Quick name resolution with default settings."""
    resolver = NameResolver()
    return resolver.resolve_all(names)
