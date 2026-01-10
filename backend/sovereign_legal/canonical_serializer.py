"""
Canonical Serializer - Pattern IV: Canonicalization (Deterministic Truth)
==========================================================================

Identical Input = Identical Hash

The Problem:
    input_v1 = {"matter_id": "M123", "jurisdiction": "IN"}
    input_v2 = {"jurisdiction": "IN", "matter_id": "M123"}

    hash(json.dumps(input_v1)) != hash(json.dumps(input_v2))

    # Same logical input, different hash
    # Idempotency check FAILS
    # System generates DUPLICATE opinion
    # Client gets conflicting legal advice
    # Malpractice lawsuit

The Solution: Canonical Serialization

Rules:
1. Dict keys: Alphabetically sorted
2. Whitespace: None (compact)
3. Numbers: Normalized (1.0 → 1)
4. Dates: ISO 8601 format
5. Booleans: lowercase true/false
6. Null: explicit null
7. Unicode: NFC normalization
"""

import json
import hashlib
import unicodedata
from datetime import datetime, date, time
from decimal import Decimal
from typing import Any, Dict, List, Optional, Union
import uuid

from .exceptions import CanonicalSerializationError


class CanonicalSerializer:
    """
    Deterministic serialization for idempotency.

    Same logical input ALWAYS produces same hash.
    This is CRITICAL for legal idempotency.

    Usage:
        serializer = CanonicalSerializer()

        # These produce IDENTICAL hashes
        hash1 = serializer.hash_canonical({"a": 1, "b": 2})
        hash2 = serializer.hash_canonical({"b": 2, "a": 1})
        assert hash1 == hash2  # Guaranteed

        # Generate idempotency key
        key = generate_idempotency_key(
            task_type="generate_opinion",
            tenant_id="T123",
            inputs={"matter_id": "M456", "context": {...}}
        )
    """

    # Supported types for canonical serialization
    SUPPORTED_PRIMITIVES = (str, int, float, bool, type(None), Decimal)
    SUPPORTED_CONTAINERS = (dict, list, tuple, set, frozenset)
    SUPPORTED_DATETIME = (datetime, date, time)

    @staticmethod
    def canonicalize(obj: Any) -> str:
        """
        Convert any object to canonical string.

        This is the core serialization method. All other methods
        build on this to ensure consistency.

        Args:
            obj: Any serializable object

        Returns:
            Canonical string representation

        Raises:
            CanonicalSerializationError: If object cannot be serialized
        """
        return CanonicalSerializer._canonicalize_recursive(obj)

    @staticmethod
    def _canonicalize_recursive(obj: Any) -> str:
        """
        Recursive canonicalization with type handling.

        Handles all supported types with deterministic rules.
        """
        # Null
        if obj is None:
            return "null"

        # Boolean (lowercase)
        if isinstance(obj, bool):
            return "true" if obj else "false"

        # Numbers (normalize floats)
        if isinstance(obj, (int, float, Decimal)):
            if isinstance(obj, float):
                # Handle special float values
                if obj != obj:  # NaN check
                    return '"NaN"'
                if obj == float('inf'):
                    return '"Infinity"'
                if obj == float('-inf'):
                    return '"-Infinity"'

                # Normalize floats that are integers (1.0 → 1)
                if obj.is_integer():
                    return str(int(obj))

            if isinstance(obj, Decimal):
                # Normalize Decimal
                normalized = obj.normalize()
                if normalized == normalized.to_integral_value():
                    return str(int(normalized))
                return str(normalized)

            return str(obj)

        # Strings (Unicode NFC normalization)
        if isinstance(obj, str):
            # Normalize Unicode to NFC form
            normalized = unicodedata.normalize('NFC', obj)
            # Escape for JSON
            return json.dumps(normalized, ensure_ascii=False)

        # Bytes (base64 encode)
        if isinstance(obj, bytes):
            import base64
            b64 = base64.b64encode(obj).decode('ascii')
            return f'"base64:{b64}"'

        # UUID
        if isinstance(obj, uuid.UUID):
            return f'"{str(obj)}"'

        # Datetime (ISO 8601)
        if isinstance(obj, datetime):
            # Always use UTC and full ISO format
            if obj.tzinfo is None:
                # Naive datetime, assume UTC
                iso = obj.isoformat() + 'Z'
            else:
                iso = obj.isoformat()
            return f'"{iso}"'

        if isinstance(obj, date):
            return f'"{obj.isoformat()}"'

        if isinstance(obj, time):
            return f'"{obj.isoformat()}"'

        # Sets and frozensets (convert to sorted list)
        if isinstance(obj, (set, frozenset)):
            # Convert to list and sort by canonical form
            items = list(obj)
            try:
                items.sort()
            except TypeError:
                # If items aren't comparable, sort by canonical string
                items.sort(key=lambda x: CanonicalSerializer._canonicalize_recursive(x))

            return CanonicalSerializer._canonicalize_recursive(items)

        # Tuples (treat as lists)
        if isinstance(obj, tuple):
            return CanonicalSerializer._canonicalize_recursive(list(obj))

        # Lists (preserve order)
        if isinstance(obj, list):
            items = [
                CanonicalSerializer._canonicalize_recursive(item)
                for item in obj
            ]
            return "[" + ",".join(items) + "]"

        # Dicts (CRITICAL: sort keys alphabetically)
        if isinstance(obj, dict):
            sorted_items = sorted(obj.items(), key=lambda x: str(x[0]))

            pairs = [
                f'{json.dumps(str(k), ensure_ascii=False)}:{CanonicalSerializer._canonicalize_recursive(v)}'
                for k, v in sorted_items
            ]

            return "{" + ",".join(pairs) + "}"

        # Objects with __dict__ (serialize as dict)
        if hasattr(obj, '__dict__'):
            return CanonicalSerializer._canonicalize_recursive(obj.__dict__)

        # Objects with to_dict method
        if hasattr(obj, 'to_dict') and callable(obj.to_dict):
            return CanonicalSerializer._canonicalize_recursive(obj.to_dict())

        # Fallback: Try JSON serialization
        try:
            return json.dumps(str(obj), ensure_ascii=False)
        except Exception as e:
            raise CanonicalSerializationError(
                f"Cannot canonically serialize object of type {type(obj).__name__}: {e}",
                data_type=type(obj).__name__
            )

    @staticmethod
    def hash_canonical(obj: Any, algorithm: str = 'sha256') -> str:
        """
        Generate deterministic hash.

        Same logical input = same hash (guaranteed).

        Args:
            obj: Any serializable object
            algorithm: Hash algorithm (default: sha256)

        Returns:
            Hex-encoded hash string
        """
        canonical = CanonicalSerializer.canonicalize(obj)

        if algorithm == 'sha256':
            return hashlib.sha256(canonical.encode('utf-8')).hexdigest()
        elif algorithm == 'sha512':
            return hashlib.sha512(canonical.encode('utf-8')).hexdigest()
        elif algorithm == 'sha384':
            return hashlib.sha384(canonical.encode('utf-8')).hexdigest()
        elif algorithm == 'blake2b':
            return hashlib.blake2b(canonical.encode('utf-8')).hexdigest()
        else:
            raise ValueError(f"Unsupported hash algorithm: {algorithm}")

    @staticmethod
    def verify_canonical_equality(obj1: Any, obj2: Any) -> bool:
        """
        Verify two objects are canonically equal.

        This handles the case where two dicts have the same content
        but different key ordering.

        Args:
            obj1: First object
            obj2: Second object

        Returns:
            True if canonically equal
        """
        return CanonicalSerializer.canonicalize(obj1) == CanonicalSerializer.canonicalize(obj2)


def generate_idempotency_key(
    task_type: str,
    tenant_id: str,
    inputs: Dict[str, Any],
    namespace: str = "idempotent"
) -> str:
    """
    Generate idempotency key with canonical hash.

    This key is:
    1. Deterministic: Same inputs = same key
    2. Unique: Different inputs = different key
    3. Namespaced: Prevents collisions across tenants/task types

    Args:
        task_type: Type of task (e.g., "generate_opinion")
        tenant_id: Tenant identifier
        inputs: Task inputs (will be canonically hashed)
        namespace: Key namespace (default: "idempotent")

    Returns:
        Idempotency key string

    Example:
        key = generate_idempotency_key(
            task_type="generate_opinion",
            tenant_id="T123",
            inputs={"matter_id": "M456", "context": {...}}
        )
        # Returns: "idempotent:T123:generate_opinion:a1b2c3d4..."
    """
    input_hash = CanonicalSerializer.hash_canonical(inputs)
    return f"{namespace}:{tenant_id}:{task_type}:{input_hash}"


def generate_content_hash(content: Union[str, bytes, Dict, Any]) -> str:
    """
    Generate a content hash for any content.

    Useful for:
    - Deduplication
    - Content verification
    - Change detection

    Args:
        content: Content to hash

    Returns:
        SHA-256 hash of canonical content
    """
    return CanonicalSerializer.hash_canonical(content)


class CanonicalTestSuite:
    """
    Test suite for canonical serialization.

    Run these tests to verify canonicalization is working correctly.
    ALL tests MUST pass for legal idempotency to work.

    Usage:
        suite = CanonicalTestSuite()
        results = suite.run_all_tests()
        assert all(r['passed'] for r in results), "Canonicalization FAILED"
    """

    @staticmethod
    def test_dict_key_ordering() -> Dict[str, Any]:
        """Test that dict key order doesn't affect hash."""
        test_cases = [
            {"a": 1, "b": 2},
            {"b": 2, "a": 1},
            {"a": 1.0, "b": 2.0},
            {"a": 1, "b": 2.0},
            {"b": 2, "a": 1.0},
        ]

        hashes = [CanonicalSerializer.hash_canonical(tc) for tc in test_cases]
        passed = len(set(hashes)) == 1

        return {
            'test': 'dict_key_ordering',
            'passed': passed,
            'hashes': hashes,
            'error': None if passed else 'Different hashes for equivalent dicts'
        }

    @staticmethod
    def test_unicode_normalization() -> Dict[str, Any]:
        """Test that Unicode normalization works."""
        # These are visually identical but encoded differently
        test_cases = [
            {"name": "José"},   # Composed form
            {"name": "José"},   # Decomposed form (if different)
        ]

        # Note: Python string literals may normalize, so test with explicit bytes
        composed = {"name": unicodedata.normalize('NFC', "José")}
        decomposed = {"name": unicodedata.normalize('NFD', "José")}

        hash1 = CanonicalSerializer.hash_canonical(composed)
        hash2 = CanonicalSerializer.hash_canonical(decomposed)

        passed = hash1 == hash2

        return {
            'test': 'unicode_normalization',
            'passed': passed,
            'hashes': [hash1, hash2],
            'error': None if passed else 'Unicode normalization failed'
        }

    @staticmethod
    def test_float_normalization() -> Dict[str, Any]:
        """Test that float/int normalization works."""
        test_cases = [
            {"value": 1},
            {"value": 1.0},
            {"value": Decimal("1")},
            {"value": Decimal("1.0")},
        ]

        hashes = [CanonicalSerializer.hash_canonical(tc) for tc in test_cases]
        passed = len(set(hashes)) == 1

        return {
            'test': 'float_normalization',
            'passed': passed,
            'hashes': hashes,
            'error': None if passed else 'Float normalization failed'
        }

    @staticmethod
    def test_nested_structures() -> Dict[str, Any]:
        """Test nested structures are handled correctly."""
        obj1 = {
            "outer": {
                "inner": {"a": 1, "b": 2},
                "list": [3, 2, 1]
            }
        }

        obj2 = {
            "outer": {
                "list": [3, 2, 1],
                "inner": {"b": 2, "a": 1}
            }
        }

        hash1 = CanonicalSerializer.hash_canonical(obj1)
        hash2 = CanonicalSerializer.hash_canonical(obj2)

        passed = hash1 == hash2

        return {
            'test': 'nested_structures',
            'passed': passed,
            'hashes': [hash1, hash2],
            'error': None if passed else 'Nested structure handling failed'
        }

    @staticmethod
    def test_list_ordering() -> Dict[str, Any]:
        """Test that list order IS preserved (not sorted)."""
        obj1 = {"items": [1, 2, 3]}
        obj2 = {"items": [3, 2, 1]}

        hash1 = CanonicalSerializer.hash_canonical(obj1)
        hash2 = CanonicalSerializer.hash_canonical(obj2)

        # Lists should NOT be sorted (order matters)
        passed = hash1 != hash2

        return {
            'test': 'list_ordering',
            'passed': passed,
            'hashes': [hash1, hash2],
            'error': None if passed else 'List ordering not preserved'
        }

    @staticmethod
    def test_determinism() -> Dict[str, Any]:
        """Test that same input always produces same hash."""
        obj = {
            "matter_id": "M123",
            "context": {"key": "value"},
            "timestamp": "2024-01-01T00:00:00Z"
        }

        hashes = [CanonicalSerializer.hash_canonical(obj) for _ in range(100)]
        passed = len(set(hashes)) == 1

        return {
            'test': 'determinism',
            'passed': passed,
            'unique_hashes': len(set(hashes)),
            'error': None if passed else 'Non-deterministic hashing detected'
        }

    def run_all_tests(self) -> List[Dict[str, Any]]:
        """Run all canonicalization tests."""
        tests = [
            self.test_dict_key_ordering,
            self.test_unicode_normalization,
            self.test_float_normalization,
            self.test_nested_structures,
            self.test_list_ordering,
            self.test_determinism,
        ]

        results = []
        for test in tests:
            try:
                result = test()
                results.append(result)
            except Exception as e:
                results.append({
                    'test': test.__name__,
                    'passed': False,
                    'error': str(e)
                })

        return results

    def assert_all_pass(self) -> None:
        """Run tests and raise if any fail."""
        results = self.run_all_tests()
        failures = [r for r in results if not r['passed']]

        if failures:
            error_msgs = [
                f"{r['test']}: {r.get('error', 'Unknown error')}"
                for r in failures
            ]
            raise AssertionError(
                f"Canonicalization tests FAILED:\n" +
                "\n".join(f"  - {msg}" for msg in error_msgs)
            )
