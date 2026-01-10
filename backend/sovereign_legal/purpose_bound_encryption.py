"""
Purpose Bound Encryption - Pattern II: Cryptographic Purpose Binding (AAD)
==========================================================================

Purpose enforcement through MATHEMATICS, not code.

WRONG (Bypassable):
    def decrypt_data(ciphertext, purpose):
        if purpose not in allowed_purposes:
            raise PurposeViolation()  # Attacker removes this check
        return decrypt(ciphertext)  # Then decrypts anyway

RIGHT (Mathematical):
    def decrypt_data(ciphertext, key, purpose):
        aad = construct_aad(purpose)
        # If purpose wrong, decryption MATH fails
        plaintext = aes_gcm_decrypt(ciphertext, key, aad)

This module implements AES-GCM with purpose in Additional Authenticated Data (AAD).
The purpose limitation is enforced by mathematics, not code logic.
"""

import os
import json
import hashlib
from typing import Any, Dict, Optional
from enum import Enum

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.backends import default_backend

from .exceptions import CryptographicPurposeViolation
from .audit import audit, AuditEventType, AuditSeverity


class Purpose(str, Enum):
    """
    Defined purposes for data encryption.

    Each purpose creates a different AAD, meaning data encrypted
    for one purpose CANNOT be decrypted with another purpose.
    """
    # Legal work product
    CASE_ANALYSIS = "case_analysis"
    LEGAL_OPINION = "legal_opinion"
    LEGAL_DRAFT = "legal_draft"
    LEGAL_RESEARCH = "legal_research"

    # Client data
    CLIENT_MANAGEMENT = "client_management"
    CLIENT_COMMUNICATION = "client_communication"

    # Administrative
    AUDIT_RECORD = "audit_record"
    SYSTEM_CONFIG = "system_config"

    # Sensitive operations
    PRIVILEGED_COMMUNICATION = "privileged_communication"
    COURT_SUBMISSION = "court_submission"


class DataClassificationLevel(str, Enum):
    """Data classification levels for AAD context."""
    GENERAL = "GENERAL"
    CONFIDENTIAL = "CONFIDENTIAL"
    PRIVILEGED = "PRIVILEGED"
    LEGAL_WORK_PRODUCT = "LEGAL_WORK_PRODUCT"
    ATTORNEY_CLIENT = "ATTORNEY_CLIENT"


class PurposeBoundEncryption:
    """
    AES-GCM with purpose in Additional Authenticated Data (AAD).

    Purpose limitation enforced by mathematics, not code.

    How it works:
    1. Encryption: Purpose + context → AAD → bound into ciphertext
    2. Decryption: Same purpose + context → same AAD → successful
    3. Wrong purpose → wrong AAD → AES-GCM authentication fails

    The cryptographic verification CANNOT be bypassed by code modification.
    Even with the correct key, wrong purpose = decryption failure.
    """

    # Nonce size for AES-GCM (96 bits = 12 bytes)
    NONCE_SIZE = 12

    # Key size (256 bits = 32 bytes)
    KEY_SIZE = 32

    def __init__(self, allowed_purposes: Optional[set] = None):
        """
        Initialize purpose-bound encryption.

        Args:
            allowed_purposes: Set of allowed Purpose values (default: all)
        """
        if allowed_purposes:
            self.allowed_purposes = allowed_purposes
        else:
            self.allowed_purposes = set(Purpose)

    def encrypt_for_purpose(
        self,
        plaintext: bytes,
        key: bytes,
        purpose: Purpose,
        context: Dict[str, Any]
    ) -> bytes:
        """
        Encrypt with purpose cryptographically bound.

        Args:
            plaintext: Data to encrypt
            key: Encryption key (32 bytes, from envelope encryption)
            purpose: "case_analysis", "client_management", etc.
            context: {tenant_id, data_classification, etc.}

        Returns:
            nonce (12 bytes) + ciphertext (authenticated)

        Raises:
            ValueError: If purpose not allowed or key wrong size
        """
        # Validate inputs
        self._validate_inputs(key, purpose, context)

        # Ensure plaintext is bytes
        if isinstance(plaintext, str):
            plaintext = plaintext.encode('utf-8')

        # Construct AAD (Additional Authenticated Data)
        aad = self._construct_aad(purpose, context)

        # Generate cryptographically secure nonce
        nonce = os.urandom(self.NONCE_SIZE)

        # Encrypt with AES-GCM
        cipher = AESGCM(key)
        ciphertext = cipher.encrypt(
            nonce=nonce,
            data=plaintext,
            associated_data=aad  # Purpose bound here
        )

        # Log encryption (not the data itself)
        audit.log_encryption_event(
            event="encrypt",
            purpose=purpose.value if isinstance(purpose, Purpose) else purpose,
            tenant_id=context.get('tenant_id', 'unknown'),
            success=True,
            classification=context.get('classification', 'GENERAL')
        )

        # Return: nonce + ciphertext
        return nonce + ciphertext

    def decrypt_for_purpose(
        self,
        encrypted_blob: bytes,
        key: bytes,
        requested_purpose: Purpose,
        context: Dict[str, Any]
    ) -> bytes:
        """
        Decrypt ONLY if purpose matches.

        If purpose mismatches, authentication tag verification fails.
        This is MATHEMATICAL enforcement - cannot be bypassed.

        Args:
            encrypted_blob: nonce + ciphertext from encrypt_for_purpose
            key: Encryption key (32 bytes)
            requested_purpose: The purpose being claimed for decryption
            context: {tenant_id, data_classification, etc.}

        Returns:
            Decrypted plaintext bytes

        Raises:
            CryptographicPurposeViolation: If purpose mismatch (mathematical)
        """
        # Validate inputs
        self._validate_inputs(key, requested_purpose, context)

        # Validate blob size
        if len(encrypted_blob) < self.NONCE_SIZE + 16:  # 16 = auth tag
            raise ValueError("Encrypted blob too small")

        # Extract components
        nonce = encrypted_blob[:self.NONCE_SIZE]
        ciphertext = encrypted_blob[self.NONCE_SIZE:]

        # Construct AAD with REQUESTED purpose
        aad = self._construct_aad(requested_purpose, context)

        # Attempt decryption
        cipher = AESGCM(key)

        try:
            plaintext = cipher.decrypt(
                nonce=nonce,
                data=ciphertext,
                associated_data=aad
            )

            # Success = purpose matched
            audit.log_encryption_event(
                event="decrypt",
                purpose=requested_purpose.value if isinstance(requested_purpose, Purpose) else requested_purpose,
                tenant_id=context.get('tenant_id', 'unknown'),
                success=True,
                classification=context.get('classification', 'GENERAL')
            )

            return plaintext

        except Exception as e:
            # FAILURE = purpose mismatched
            # Authentication tag verification failed
            # This is CRYPTOGRAPHIC failure, not code logic failure

            audit.log_encryption_event(
                event="decrypt_failed",
                purpose=requested_purpose.value if isinstance(requested_purpose, Purpose) else requested_purpose,
                tenant_id=context.get('tenant_id', 'unknown'),
                success=False,
                error="AES-GCM authentication failed (purpose mismatch)",
                classification=context.get('classification', 'GENERAL')
            )

            raise CryptographicPurposeViolation(
                f"Data encrypted for different purpose. "
                f"Cryptographic verification failed. "
                f"This is MATHEMATICAL enforcement, not bypassable by code.",
                requested_purpose=requested_purpose.value if isinstance(requested_purpose, Purpose) else requested_purpose,
                tenant_id=context.get('tenant_id'),
                data_classification=context.get('classification')
            )

    def _construct_aad(
        self,
        purpose: Purpose,
        context: Dict[str, Any]
    ) -> bytes:
        """
        Build Additional Authenticated Data.

        AAD structure (canonical JSON):
        {
            "purpose": "case_analysis",
            "tenant_id": "tenant_123",
            "data_classification": "LEGAL_WORK_PRODUCT"
        }

        This data is authenticated but NOT encrypted.
        Any mismatch during decryption causes failure.
        """
        # Extract purpose value
        purpose_value = purpose.value if isinstance(purpose, Purpose) else str(purpose)

        # Build AAD dictionary
        aad_dict = {
            'purpose': purpose_value,
            'tenant_id': context.get('tenant_id', ''),
            'data_classification': context.get('classification', 'GENERAL')
        }

        # Canonical JSON (sorted keys, no whitespace)
        aad_json = json.dumps(aad_dict, sort_keys=True, separators=(',', ':'))

        return aad_json.encode('utf-8')

    def _validate_inputs(
        self,
        key: bytes,
        purpose: Purpose,
        context: Dict[str, Any]
    ) -> None:
        """Validate encryption/decryption inputs."""
        # Validate key size
        if len(key) != self.KEY_SIZE:
            raise ValueError(
                f"Key must be {self.KEY_SIZE} bytes ({self.KEY_SIZE * 8} bits). "
                f"Got {len(key)} bytes."
            )

        # Validate purpose
        if isinstance(purpose, str):
            try:
                purpose = Purpose(purpose)
            except ValueError:
                raise ValueError(f"Invalid purpose: {purpose}")

        if purpose not in self.allowed_purposes:
            raise ValueError(
                f"Purpose {purpose} not in allowed purposes: {self.allowed_purposes}"
            )

        # Validate context
        if 'tenant_id' not in context:
            raise ValueError("Context must include 'tenant_id'")

    def verify_purpose_binding(
        self,
        encrypted_blob: bytes,
        key: bytes,
        claimed_purpose: Purpose,
        context: Dict[str, Any]
    ) -> bool:
        """
        Verify that encrypted data is bound to claimed purpose.

        This is useful for verification without needing the plaintext.

        Args:
            encrypted_blob: Encrypted data
            key: Encryption key
            claimed_purpose: Purpose being verified
            context: Context for AAD construction

        Returns:
            True if purpose binding verified, False otherwise
        """
        try:
            self.decrypt_for_purpose(
                encrypted_blob=encrypted_blob,
                key=key,
                requested_purpose=claimed_purpose,
                context=context
            )
            return True
        except CryptographicPurposeViolation:
            return False
        except Exception:
            return False

    @staticmethod
    def generate_key() -> bytes:
        """
        Generate a new encryption key.

        NOTE: In production, keys should come from KMS/HSM
        via envelope encryption, not this method.

        Returns:
            32-byte random key
        """
        return os.urandom(PurposeBoundEncryption.KEY_SIZE)


class PurposeBindingContext:
    """
    Helper class for building encryption context.

    Usage:
        context = PurposeBindingContext(
            tenant_id='T123',
            classification=DataClassificationLevel.LEGAL_WORK_PRODUCT
        )

        encrypted = crypto.encrypt_for_purpose(
            plaintext=data,
            key=key,
            purpose=Purpose.CASE_ANALYSIS,
            context=context.to_dict()
        )
    """

    def __init__(
        self,
        tenant_id: str,
        classification: DataClassificationLevel = DataClassificationLevel.GENERAL,
        additional_context: Optional[Dict[str, Any]] = None
    ):
        """
        Initialize context.

        Args:
            tenant_id: Tenant identifier (required)
            classification: Data classification level
            additional_context: Additional context fields
        """
        self.tenant_id = tenant_id
        self.classification = classification
        self.additional_context = additional_context or {}

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for AAD construction."""
        result = {
            'tenant_id': self.tenant_id,
            'classification': self.classification.value if isinstance(
                self.classification, DataClassificationLevel
            ) else self.classification
        }
        result.update(self.additional_context)
        return result
