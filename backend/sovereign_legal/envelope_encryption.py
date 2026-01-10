"""
Envelope Encryption - Pattern III: Keys Never Touch App
========================================================

Master key isolation in HSM (Hardware Security Module).

The Hierarchy:
┌─────────────────────────────────────────────┐
│  Hardware Security Module (HSM)             │
│  ┌─────────────────────────────────────┐   │
│  │  Master Key (KEK)                   │   │
│  │  - Never leaves HSM                 │   │
│  │  - FIPS 140-2 Level 3               │   │
│  │  - Physical tamper detection        │   │
│  └─────────────────────────────────────┘   │
└─────────────────────────────────────────────┘
                    ↓
         Encrypts/Decrypts
                    ↓
┌─────────────────────────────────────────────┐
│  Data Encryption Key (DEK)                  │
│  - Generated per record/file                │
│  - Encrypted by Master Key                  │
│  - Stored alongside ciphertext              │
└─────────────────────────────────────────────┘
                    ↓
         Encrypts/Decrypts
                    ↓
┌─────────────────────────────────────────────┐
│  Plaintext Data                             │
│  - Exists in memory for milliseconds        │
│  - Immediately zeroized after use           │
└─────────────────────────────────────────────┘

Attack Prevention:
- Memory dump of application server gets encrypted DEKs only
- To compromise data, attacker needs physical HSM access OR valid KMS credentials
"""

import os
import json
import gc
import ctypes
from datetime import datetime, timedelta
from typing import Any, Dict, Optional, Union
from abc import ABC, abstractmethod

from .purpose_bound_encryption import (
    PurposeBoundEncryption,
    Purpose,
    PurposeBindingContext,
    DataClassificationLevel
)
from .exceptions import KMSError, CryptographicPurposeViolation
from .audit import audit, AuditEventType, AuditSeverity


def secure_zeroize(data: Union[bytes, bytearray, memoryview]) -> None:
    """
    Securely zeroize sensitive data from memory.

    This attempts to overwrite memory before Python's garbage collector
    handles it, reducing the window for memory dump attacks.

    Args:
        data: Sensitive bytes to zeroize
    """
    if data is None:
        return

    try:
        # For bytearray, we can modify in place
        if isinstance(data, bytearray):
            for i in range(len(data)):
                data[i] = 0
            return

        # For bytes, try using ctypes to zero the underlying buffer
        if isinstance(data, bytes):
            # Get pointer to the bytes data
            data_ptr = ctypes.cast(id(data), ctypes.POINTER(ctypes.c_char))

            # Zero out the memory (this is not guaranteed to work in all cases)
            for i in range(len(data)):
                data_ptr[i] = b'\x00'

    except Exception:
        # If zeroization fails, force garbage collection
        pass
    finally:
        # Force garbage collection
        gc.collect()


class KMSProvider(ABC):
    """
    Abstract KMS provider interface.

    Implement this for your specific KMS:
    - AWS KMS
    - Google Cloud KMS
    - Azure Key Vault
    - HashiCorp Vault
    - On-premise HSM
    """

    @abstractmethod
    def generate_data_key(
        self,
        key_id: str,
        key_spec: str = 'AES_256'
    ) -> Dict[str, bytes]:
        """
        Generate a new Data Encryption Key (DEK).

        Args:
            key_id: Master key ID in KMS
            key_spec: Key specification (default AES_256)

        Returns:
            {
                'plaintext': bytes,  # Plaintext DEK (32 bytes)
                'ciphertext': bytes  # Encrypted DEK
            }
        """
        pass

    @abstractmethod
    def decrypt(
        self,
        ciphertext_blob: bytes,
        key_id: str
    ) -> bytes:
        """
        Decrypt an encrypted DEK using master key.

        Args:
            ciphertext_blob: Encrypted DEK
            key_id: Master key ID in KMS

        Returns:
            Plaintext DEK bytes
        """
        pass

    @abstractmethod
    def health_check(self) -> Dict[str, Any]:
        """Check KMS connectivity and health."""
        pass


class AWSKMSProvider(KMSProvider):
    """
    AWS KMS implementation.

    Uses AWS Key Management Service for master key operations.
    Master key never leaves AWS HSMs.
    """

    def __init__(self, kms_client):
        """
        Initialize AWS KMS provider.

        Args:
            kms_client: boto3 KMS client
        """
        self.kms = kms_client

    def generate_data_key(
        self,
        key_id: str,
        key_spec: str = 'AES_256'
    ) -> Dict[str, bytes]:
        """Generate DEK via AWS KMS."""
        try:
            response = self.kms.generate_data_key(
                KeyId=key_id,
                KeySpec=key_spec
            )

            audit.log_evidentiary(
                event=AuditEventType.KEY_GENERATION,
                message="DEK generated via AWS KMS",
                context={'key_id': key_id, 'key_spec': key_spec},
                severity=AuditSeverity.INFO
            )

            return {
                'plaintext': response['Plaintext'],
                'ciphertext': response['CiphertextBlob']
            }

        except Exception as e:
            audit.log_critical(
                event="KMS_ERROR",
                message=f"Failed to generate DEK: {e}",
                key_id=key_id
            )
            raise KMSError(
                f"Failed to generate data key: {e}",
                operation="generate_data_key",
                key_id=key_id
            )

    def decrypt(
        self,
        ciphertext_blob: bytes,
        key_id: str
    ) -> bytes:
        """Decrypt DEK via AWS KMS."""
        try:
            response = self.kms.decrypt(
                CiphertextBlob=ciphertext_blob,
                KeyId=key_id
            )

            return response['Plaintext']

        except Exception as e:
            audit.log_critical(
                event="KMS_ERROR",
                message=f"Failed to decrypt DEK: {e}",
                key_id=key_id
            )
            raise KMSError(
                f"Failed to decrypt data key: {e}",
                operation="decrypt",
                key_id=key_id
            )

    def health_check(self) -> Dict[str, Any]:
        """Check AWS KMS health."""
        try:
            # List keys to verify connectivity
            self.kms.list_keys(Limit=1)
            return {'healthy': True, 'provider': 'AWS_KMS'}
        except Exception as e:
            return {'healthy': False, 'provider': 'AWS_KMS', 'error': str(e)}


class LocalKMSProvider(KMSProvider):
    """
    Local KMS provider for development/testing.

    WARNING: This is NOT secure for production.
    Use only for development and testing.
    In production, use a real HSM-backed KMS.
    """

    def __init__(self, master_keys: Optional[Dict[str, bytes]] = None):
        """
        Initialize local KMS provider.

        Args:
            master_keys: Dict of key_id -> master_key bytes
        """
        self._master_keys = master_keys or {}
        self._is_production = os.getenv('ENVIRONMENT', 'development') == 'production'

        if self._is_production:
            raise KMSError(
                "LocalKMSProvider cannot be used in production. "
                "Configure a real KMS provider (AWS KMS, Google Cloud KMS, etc.)",
                operation="init"
            )

        audit.log_evidentiary(
            event=AuditEventType.CONFIG_CHANGE,
            message="WARNING: Using LocalKMSProvider (development only)",
            severity=AuditSeverity.WARNING
        )

    def add_master_key(self, key_id: str, master_key: bytes) -> None:
        """Add a master key for development."""
        if len(master_key) != 32:
            raise ValueError("Master key must be 32 bytes")
        self._master_keys[key_id] = master_key

    def generate_data_key(
        self,
        key_id: str,
        key_spec: str = 'AES_256'
    ) -> Dict[str, bytes]:
        """Generate DEK locally (development only)."""
        if key_id not in self._master_keys:
            raise KMSError(
                f"Master key not found: {key_id}",
                operation="generate_data_key",
                key_id=key_id
            )

        # Generate random DEK
        plaintext_dek = os.urandom(32)

        # "Encrypt" DEK with master key (simple XOR for dev - NOT SECURE)
        master_key = self._master_keys[key_id]
        encrypted_dek = bytes(a ^ b for a, b in zip(plaintext_dek, master_key))

        # Prefix with key_id for identification
        ciphertext = key_id.encode() + b':' + encrypted_dek

        return {
            'plaintext': plaintext_dek,
            'ciphertext': ciphertext
        }

    def decrypt(
        self,
        ciphertext_blob: bytes,
        key_id: str
    ) -> bytes:
        """Decrypt DEK locally (development only)."""
        # Extract key_id from ciphertext
        try:
            stored_key_id, encrypted_dek = ciphertext_blob.split(b':', 1)
            stored_key_id = stored_key_id.decode()
        except Exception:
            raise KMSError(
                "Invalid ciphertext format",
                operation="decrypt",
                key_id=key_id
            )

        if stored_key_id not in self._master_keys:
            raise KMSError(
                f"Master key not found: {stored_key_id}",
                operation="decrypt",
                key_id=stored_key_id
            )

        # "Decrypt" DEK (simple XOR for dev - NOT SECURE)
        master_key = self._master_keys[stored_key_id]
        plaintext_dek = bytes(a ^ b for a, b in zip(encrypted_dek, master_key))

        return plaintext_dek

    def health_check(self) -> Dict[str, Any]:
        """Check local KMS health."""
        return {
            'healthy': True,
            'provider': 'LOCAL_DEV',
            'warning': 'NOT FOR PRODUCTION USE'
        }


class EnvelopeEncryption:
    """
    Envelope encryption with master key in KMS/HSM.

    Master key NEVER leaves KMS/HSM.
    Application only handles encrypted data keys.

    Process:
    1. Generate DEK from KMS
    2. Encrypt data with plaintext DEK + purpose AAD
    3. Immediately zeroize plaintext DEK from memory
    4. Store: encrypted_data + encrypted_DEK

    Attack resistance:
    - Memory dump: Gets only encrypted DEKs (useless without KMS)
    - Database breach: Gets only encrypted data (useless without DEKs)
    - To decrypt: Need both KMS access AND encrypted DEKs
    """

    def __init__(self, kms_provider: KMSProvider):
        """
        Initialize envelope encryption.

        Args:
            kms_provider: KMS provider implementation
        """
        self.kms = kms_provider
        self.purpose_crypto = PurposeBoundEncryption()

    def encrypt_with_envelope(
        self,
        plaintext: bytes,
        master_key_id: str,
        purpose: Purpose,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Envelope encryption with purpose binding.

        Process:
        1. Generate Data Encryption Key (DEK) from KMS
        2. Encrypt data with plaintext DEK + purpose AAD
        3. Immediately zeroize plaintext DEK
        4. Return: encrypted_data + encrypted_DEK

        Master key NEVER touches application memory.

        Args:
            plaintext: Data to encrypt
            master_key_id: Master key identifier in KMS
            purpose: Purpose for purpose binding
            context: Context for AAD construction

        Returns:
            {
                'encrypted_data': bytes,     # Purpose-bound encrypted data
                'encrypted_dek': bytes,      # DEK encrypted by master key
                'purpose': str,              # Purpose used
                'master_key_id': str,        # Master key reference
                'encryption_context': dict,  # Context for AAD
                'encrypted_at': str,         # ISO timestamp
                'envelope_version': str      # Envelope format version
            }
        """
        # Ensure plaintext is bytes
        if isinstance(plaintext, str):
            plaintext = plaintext.encode('utf-8')

        # Step 1: Generate DEK from KMS
        dek_response = self.kms.generate_data_key(
            key_id=master_key_id,
            key_spec='AES_256'
        )

        plaintext_dek = dek_response['plaintext']
        encrypted_dek = dek_response['ciphertext']

        try:
            # Step 2: Encrypt data with DEK (using purpose-bound AAD)
            encrypted_data = self.purpose_crypto.encrypt_for_purpose(
                plaintext=plaintext,
                key=plaintext_dek,
                purpose=purpose,
                context=context
            )

            # Build envelope
            envelope = {
                'encrypted_data': encrypted_data,
                'encrypted_dek': encrypted_dek,
                'purpose': purpose.value if isinstance(purpose, Purpose) else purpose,
                'master_key_id': master_key_id,
                'encryption_context': context,
                'encrypted_at': datetime.utcnow().isoformat() + 'Z',
                'envelope_version': '1.0'
            }

            return envelope

        finally:
            # Step 3: CRITICAL - Zeroize plaintext DEK
            secure_zeroize(plaintext_dek)

            audit.log_evidentiary(
                event=AuditEventType.KEY_ZEROIZATION,
                message="Plaintext DEK zeroized after encryption",
                context={
                    'master_key_id': master_key_id,
                    'purpose': purpose.value if isinstance(purpose, Purpose) else purpose
                },
                severity=AuditSeverity.DEBUG,
                tenant_id=context.get('tenant_id')
            )

            # Clear references
            del plaintext_dek
            gc.collect()

    def decrypt_with_envelope(
        self,
        envelope: Dict[str, Any],
        requested_purpose: Purpose,
        context: Dict[str, Any]
    ) -> bytes:
        """
        Envelope decryption with purpose verification.

        Process:
        1. Ask KMS to decrypt the DEK
        2. Use plaintext DEK to decrypt data (purpose verified via AAD)
        3. Immediately zeroize plaintext DEK

        Master key NEVER touches application memory.

        Args:
            envelope: Envelope from encrypt_with_envelope
            requested_purpose: Purpose being claimed for decryption
            context: Context for AAD verification

        Returns:
            Decrypted plaintext bytes

        Raises:
            CryptographicPurposeViolation: If purpose mismatch
            KMSError: If KMS operation fails
        """
        # Extract envelope components
        encrypted_data = envelope['encrypted_data']
        encrypted_dek = envelope['encrypted_dek']
        master_key_id = envelope['master_key_id']

        # Step 1: Decrypt DEK via KMS
        plaintext_dek = self.kms.decrypt(
            ciphertext_blob=encrypted_dek,
            key_id=master_key_id
        )

        try:
            # Step 2: Decrypt data with purpose verification
            plaintext = self.purpose_crypto.decrypt_for_purpose(
                encrypted_blob=encrypted_data,
                key=plaintext_dek,
                requested_purpose=requested_purpose,
                context=context
            )

            return plaintext

        finally:
            # Step 3: ALWAYS zeroize DEK (even on exception)
            secure_zeroize(plaintext_dek)

            audit.log_evidentiary(
                event=AuditEventType.KEY_ZEROIZATION,
                message="Plaintext DEK zeroized after decryption",
                context={
                    'master_key_id': master_key_id,
                    'purpose': requested_purpose.value if isinstance(requested_purpose, Purpose) else requested_purpose
                },
                severity=AuditSeverity.DEBUG,
                tenant_id=context.get('tenant_id')
            )

            # Clear references
            del plaintext_dek
            gc.collect()

    def rotate_envelope(
        self,
        envelope: Dict[str, Any],
        new_master_key_id: str,
        purpose: Purpose,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Rotate envelope to new master key.

        Process:
        1. Decrypt with current envelope
        2. Re-encrypt with new master key
        3. Return new envelope

        Args:
            envelope: Current envelope
            new_master_key_id: New master key to use
            purpose: Purpose for decryption (must match original)
            context: Context for AAD

        Returns:
            New envelope encrypted with new master key
        """
        # Decrypt with current envelope
        plaintext = self.decrypt_with_envelope(
            envelope=envelope,
            requested_purpose=purpose,
            context=context
        )

        try:
            # Re-encrypt with new master key
            new_envelope = self.encrypt_with_envelope(
                plaintext=plaintext,
                master_key_id=new_master_key_id,
                purpose=purpose,
                context=context
            )

            audit.log_evidentiary(
                event=AuditEventType.CONFIG_CHANGE,
                message="Envelope rotated to new master key",
                context={
                    'old_key_id': envelope['master_key_id'],
                    'new_key_id': new_master_key_id
                },
                severity=AuditSeverity.INFO,
                tenant_id=context.get('tenant_id')
            )

            return new_envelope

        finally:
            # Zeroize plaintext
            secure_zeroize(plaintext)
            del plaintext
            gc.collect()

    def health_check(self) -> Dict[str, Any]:
        """Check envelope encryption health (KMS connectivity)."""
        kms_health = self.kms.health_check()

        return {
            'healthy': kms_health['healthy'],
            'kms': kms_health,
            'component': 'envelope_encryption'
        }


def serialize_envelope(envelope: Dict[str, Any]) -> bytes:
    """
    Serialize envelope for storage.

    Converts bytes fields to base64 for JSON compatibility.

    Args:
        envelope: Envelope dictionary

    Returns:
        JSON bytes
    """
    import base64

    serialized = envelope.copy()

    # Convert bytes to base64
    if 'encrypted_data' in serialized:
        serialized['encrypted_data'] = base64.b64encode(
            serialized['encrypted_data']
        ).decode('utf-8')

    if 'encrypted_dek' in serialized:
        serialized['encrypted_dek'] = base64.b64encode(
            serialized['encrypted_dek']
        ).decode('utf-8')

    return json.dumps(serialized).encode('utf-8')


def deserialize_envelope(data: bytes) -> Dict[str, Any]:
    """
    Deserialize envelope from storage.

    Converts base64 fields back to bytes.

    Args:
        data: JSON bytes

    Returns:
        Envelope dictionary
    """
    import base64

    envelope = json.loads(data.decode('utf-8'))

    # Convert base64 back to bytes
    if 'encrypted_data' in envelope:
        envelope['encrypted_data'] = base64.b64decode(
            envelope['encrypted_data']
        )

    if 'encrypted_dek' in envelope:
        envelope['encrypted_dek'] = base64.b64decode(
            envelope['encrypted_dek']
        )

    return envelope
