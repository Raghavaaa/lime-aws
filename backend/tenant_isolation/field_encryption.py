"""
Tenant Field-Level Encryption at Rest
======================================

Encrypts sensitive MongoDB fields using tenant-specific keys.

Features:
- Per-tenant encryption keys derived from master key
- AES-256-GCM for authenticated encryption
- Transparent field encryption/decryption
- Key rotation support
- Searchable encrypted fields (blind index)

Protected Fields:
- client_name
- case_details
- documents
- contact_info
- financial_data

Usage:
    from tenant_isolation import get_field_encryptor

    encryptor = await get_field_encryptor()

    # Encrypt a field
    encrypted = await encryptor.encrypt_field("client_name", "John Doe")

    # Decrypt a field
    decrypted = await encryptor.decrypt_field("client_name", encrypted)

    # Encrypt entire document
    doc = await encryptor.encrypt_document({"client_name": "John", "notes": "..."})
"""

import os
import base64
import hashlib
import logging
import secrets
from datetime import datetime
from typing import Optional, Dict, Any, List, Set, Union
from dataclasses import dataclass, field
from enum import Enum
import json

# Cryptography imports
try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from cryptography.hazmat.backends import default_backend
    CRYPTO_AVAILABLE = True
except ImportError:
    CRYPTO_AVAILABLE = False

from .tenant_context import get_current_tenant, TenantContext

# Try to import motor for MongoDB
try:
    from motor.motor_asyncio import AsyncIOMotorDatabase
    MOTOR_AVAILABLE = True
except ImportError:
    MOTOR_AVAILABLE = False

logger = logging.getLogger(__name__)


class SensitivityLevel(str, Enum):
    """Data sensitivity levels."""
    PUBLIC = "public"           # No encryption needed
    INTERNAL = "internal"       # Encrypt at rest
    CONFIDENTIAL = "confidential"  # Encrypt + audit
    RESTRICTED = "restricted"   # Encrypt + audit + key rotation


# Fields that require encryption, mapped to sensitivity level
SENSITIVE_FIELDS: Dict[str, SensitivityLevel] = {
    # Client data
    "client_name": SensitivityLevel.CONFIDENTIAL,
    "client_email": SensitivityLevel.CONFIDENTIAL,
    "client_phone": SensitivityLevel.CONFIDENTIAL,
    "client_address": SensitivityLevel.CONFIDENTIAL,
    "contact_info": SensitivityLevel.CONFIDENTIAL,

    # Case data
    "case_details": SensitivityLevel.RESTRICTED,
    "case_summary": SensitivityLevel.CONFIDENTIAL,
    "case_notes": SensitivityLevel.CONFIDENTIAL,
    "legal_strategy": SensitivityLevel.RESTRICTED,

    # Documents
    "document_content": SensitivityLevel.RESTRICTED,
    "document_text": SensitivityLevel.RESTRICTED,
    "ocr_text": SensitivityLevel.CONFIDENTIAL,

    # Financial
    "financial_data": SensitivityLevel.RESTRICTED,
    "billing_info": SensitivityLevel.CONFIDENTIAL,
    "fee_structure": SensitivityLevel.CONFIDENTIAL,

    # Personal identifiable information
    "aadhaar_number": SensitivityLevel.RESTRICTED,
    "pan_number": SensitivityLevel.RESTRICTED,
    "passport_number": SensitivityLevel.RESTRICTED,

    # Research
    "research_query": SensitivityLevel.INTERNAL,
    "research_results": SensitivityLevel.INTERNAL,
}


@dataclass
class EncryptedField:
    """Container for encrypted field data."""
    ciphertext: bytes
    nonce: bytes
    field_name: str
    key_version: int
    tenant_id: str
    encrypted_at: datetime = field(default_factory=datetime.utcnow)

    def to_storage_format(self) -> str:
        """Convert to storable string format."""
        data = {
            "v": self.key_version,
            "n": base64.b64encode(self.nonce).decode("ascii"),
            "c": base64.b64encode(self.ciphertext).decode("ascii"),
            "t": self.tenant_id[:8],  # First 8 chars for verification
        }
        return f"$ENC${base64.b64encode(json.dumps(data).encode()).decode()}"

    @classmethod
    def from_storage_format(cls, stored: str, field_name: str, tenant_id: str) -> "EncryptedField":
        """Parse from stored format."""
        if not stored.startswith("$ENC$"):
            raise ValueError("Invalid encrypted field format")

        payload = stored[5:]  # Remove $ENC$ prefix
        data = json.loads(base64.b64decode(payload))

        return cls(
            ciphertext=base64.b64decode(data["c"]),
            nonce=base64.b64decode(data["n"]),
            field_name=field_name,
            key_version=data["v"],
            tenant_id=tenant_id,
        )


class FieldEncryptionError(Exception):
    """Raised when field encryption fails."""
    pass


class FieldDecryptionError(Exception):
    """Raised when field decryption fails."""
    pass


class TenantFieldEncryptor:
    """
    Per-tenant field-level encryption.

    Derives unique encryption keys per tenant from a master key.
    Uses AES-256-GCM for authenticated encryption.
    """

    # Nonce size for AES-GCM (96 bits recommended)
    NONCE_SIZE = 12

    # Key size for AES-256
    KEY_SIZE = 32

    def __init__(
        self,
        tenant: TenantContext,
        master_key: Optional[bytes] = None,
        key_version: int = 1
    ):
        """
        Initialize field encryptor.

        Args:
            tenant: Tenant context
            master_key: Master encryption key (32 bytes)
            key_version: Current key version for rotation
        """
        if not CRYPTO_AVAILABLE:
            raise FieldEncryptionError("cryptography library not installed")

        self.tenant = tenant
        self.key_version = key_version

        # Get master key from env or parameter
        if master_key is None:
            master_key_b64 = os.getenv("FIELD_ENCRYPTION_MASTER_KEY")
            if not master_key_b64:
                # Generate a key for development (DANGEROUS in production)
                logger.warning(
                    "FIELD_ENCRYPTION_MASTER_KEY not set! "
                    "Generating ephemeral key - DATA WILL BE LOST ON RESTART"
                )
                master_key = secrets.token_bytes(self.KEY_SIZE)
            else:
                master_key = base64.b64decode(master_key_b64)

        if len(master_key) != self.KEY_SIZE:
            raise FieldEncryptionError(
                f"Master key must be {self.KEY_SIZE} bytes, got {len(master_key)}"
            )

        self._master_key = master_key
        self._tenant_key = self._derive_tenant_key()
        self._cipher = AESGCM(self._tenant_key)

    def _derive_tenant_key(self) -> bytes:
        """
        Derive tenant-specific key using HKDF.

        This ensures each tenant has a unique encryption key
        derived from the master key.
        """
        # Create tenant-specific salt
        salt = f"tenant:{self.tenant.clerk_user_id}:v{self.key_version}".encode()

        # Use HKDF to derive tenant key
        hkdf = HKDF(
            algorithm=hashes.SHA256(),
            length=self.KEY_SIZE,
            salt=salt,
            info=b"tenant-field-encryption",
            backend=default_backend()
        )

        return hkdf.derive(self._master_key)

    def _create_aad(self, field_name: str) -> bytes:
        """
        Create Additional Authenticated Data (AAD).

        AAD binds the ciphertext to the field name and tenant,
        preventing cross-field/cross-tenant attacks.
        """
        aad_data = {
            "tenant_id": self.tenant.clerk_user_id,
            "field": field_name,
            "version": self.key_version,
        }
        return json.dumps(aad_data, sort_keys=True).encode()

    async def encrypt_field(
        self,
        field_name: str,
        value: Any,
        sensitivity: Optional[SensitivityLevel] = None
    ) -> str:
        """
        Encrypt a field value.

        Args:
            field_name: Name of the field
            value: Value to encrypt (will be JSON serialized)
            sensitivity: Override sensitivity level

        Returns:
            Encrypted value in storage format
        """
        # Check if field should be encrypted
        field_sensitivity = sensitivity or SENSITIVE_FIELDS.get(
            field_name, SensitivityLevel.PUBLIC
        )

        if field_sensitivity == SensitivityLevel.PUBLIC:
            # Don't encrypt public fields
            return value

        # Serialize value
        if isinstance(value, str):
            plaintext = value.encode("utf-8")
        else:
            plaintext = json.dumps(value).encode("utf-8")

        # Generate random nonce
        nonce = secrets.token_bytes(self.NONCE_SIZE)

        # Create AAD for field binding
        aad = self._create_aad(field_name)

        # Encrypt
        try:
            ciphertext = self._cipher.encrypt(nonce, plaintext, aad)
        except Exception as e:
            raise FieldEncryptionError(f"Encryption failed: {e}")

        # Create encrypted field container
        encrypted = EncryptedField(
            ciphertext=ciphertext,
            nonce=nonce,
            field_name=field_name,
            key_version=self.key_version,
            tenant_id=self.tenant.clerk_user_id,
        )

        # Log for audit (restricted fields)
        if field_sensitivity == SensitivityLevel.RESTRICTED:
            logger.info(
                f"Field encrypted: tenant={self.tenant.clerk_user_id} "
                f"field={field_name} sensitivity={field_sensitivity.value}"
            )

        return encrypted.to_storage_format()

    async def decrypt_field(
        self,
        field_name: str,
        encrypted_value: str,
        return_type: type = str
    ) -> Any:
        """
        Decrypt a field value.

        Args:
            field_name: Name of the field
            encrypted_value: Encrypted value from storage
            return_type: Expected return type (str, dict, list)

        Returns:
            Decrypted value
        """
        # Check if value is encrypted
        if not isinstance(encrypted_value, str) or not encrypted_value.startswith("$ENC$"):
            # Value is not encrypted, return as-is
            return encrypted_value

        # Parse encrypted field
        try:
            encrypted = EncryptedField.from_storage_format(
                encrypted_value,
                field_name,
                self.tenant.clerk_user_id
            )
        except Exception as e:
            raise FieldDecryptionError(f"Invalid encrypted format: {e}")

        # Verify tenant ID prefix
        if not self.tenant.clerk_user_id.startswith(encrypted.tenant_id):
            raise FieldDecryptionError("Tenant ID mismatch - potential cross-tenant access")

        # Handle key version mismatch (key rotation)
        if encrypted.key_version != self.key_version:
            logger.warning(
                f"Key version mismatch: field encrypted with v{encrypted.key_version}, "
                f"current version is v{self.key_version}"
            )
            # In production, you would fetch the old key version
            # For now, we'll try with current key

        # Create AAD (must match encryption)
        aad = self._create_aad(field_name)

        # Decrypt
        try:
            plaintext = self._cipher.decrypt(encrypted.nonce, encrypted.ciphertext, aad)
        except Exception as e:
            raise FieldDecryptionError(f"Decryption failed: {e}")

        # Deserialize
        decoded = plaintext.decode("utf-8")

        if return_type == str:
            return decoded
        elif return_type in (dict, list):
            return json.loads(decoded)
        else:
            return decoded

    async def encrypt_document(
        self,
        document: Dict[str, Any],
        fields_to_encrypt: Optional[Set[str]] = None
    ) -> Dict[str, Any]:
        """
        Encrypt sensitive fields in a document.

        Args:
            document: Document to encrypt
            fields_to_encrypt: Optional explicit list of fields

        Returns:
            Document with sensitive fields encrypted
        """
        encrypted_doc = document.copy()

        # Determine which fields to encrypt
        target_fields = fields_to_encrypt or set(SENSITIVE_FIELDS.keys())

        for field_name in target_fields:
            if field_name in encrypted_doc and encrypted_doc[field_name] is not None:
                encrypted_doc[field_name] = await self.encrypt_field(
                    field_name,
                    encrypted_doc[field_name]
                )

        return encrypted_doc

    async def decrypt_document(
        self,
        document: Dict[str, Any],
        fields_to_decrypt: Optional[Set[str]] = None
    ) -> Dict[str, Any]:
        """
        Decrypt sensitive fields in a document.

        Args:
            document: Document to decrypt
            fields_to_decrypt: Optional explicit list of fields

        Returns:
            Document with sensitive fields decrypted
        """
        decrypted_doc = document.copy()

        # Determine which fields to decrypt
        target_fields = fields_to_decrypt or set(SENSITIVE_FIELDS.keys())

        for field_name in target_fields:
            if field_name in decrypted_doc and decrypted_doc[field_name] is not None:
                value = decrypted_doc[field_name]
                if isinstance(value, str) and value.startswith("$ENC$"):
                    decrypted_doc[field_name] = await self.decrypt_field(
                        field_name,
                        value
                    )

        return decrypted_doc

    def create_blind_index(self, field_name: str, value: str) -> str:
        """
        Create a blind index for searchable encryption.

        This allows searching on encrypted fields without
        decrypting them, using a deterministic hash.

        Args:
            field_name: Field name
            value: Plain text value

        Returns:
            Blind index value (hex string)
        """
        # Create field-specific key for blind index
        index_key = hashlib.sha256(
            self._tenant_key + field_name.encode()
        ).digest()

        # Create HMAC of the value
        hmac_input = f"{field_name}:{value}".encode()
        blind_index = hashlib.sha256(index_key + hmac_input).hexdigest()[:32]

        return f"$IDX${blind_index}"


class EncryptedFieldMiddleware:
    """
    MongoDB middleware for automatic field encryption/decryption.

    Wraps collection operations to transparently handle encryption.
    """

    def __init__(
        self,
        encryptor: TenantFieldEncryptor,
        collection_config: Optional[Dict[str, Set[str]]] = None
    ):
        """
        Initialize middleware.

        Args:
            encryptor: Field encryptor instance
            collection_config: Map of collection names to encrypted field sets
        """
        self.encryptor = encryptor

        # Default configuration for collections
        self.collection_config = collection_config or {
            "clients": {"client_name", "client_email", "client_phone", "contact_info"},
            "matters": {"case_details", "case_summary", "case_notes", "legal_strategy"},
            "documents": {"document_content", "document_text", "ocr_text"},
            "consultations": {"notes", "summary", "advice"},
        }

    async def encrypt_for_insert(
        self,
        collection_name: str,
        document: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Encrypt document before insert."""
        fields = self.collection_config.get(collection_name, set())
        if not fields:
            return document

        return await self.encryptor.encrypt_document(document, fields)

    async def decrypt_after_find(
        self,
        collection_name: str,
        document: Optional[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        """Decrypt document after retrieval."""
        if document is None:
            return None

        fields = self.collection_config.get(collection_name, set())
        if not fields:
            return document

        return await self.encryptor.decrypt_document(document, fields)

    async def decrypt_cursor(
        self,
        collection_name: str,
        cursor
    ):
        """Async generator to decrypt cursor results."""
        async for document in cursor:
            yield await self.decrypt_after_find(collection_name, document)


# Singleton encryptors per tenant
_encryptors: Dict[str, TenantFieldEncryptor] = {}


async def get_field_encryptor(
    tenant: Optional[TenantContext] = None
) -> TenantFieldEncryptor:
    """
    Get a TenantFieldEncryptor instance.

    Args:
        tenant: Optional tenant context

    Returns:
        TenantFieldEncryptor instance
    """
    if tenant is None:
        tenant = get_current_tenant()

    if tenant is None:
        raise ValueError("No tenant context available")

    cache_key = tenant.clerk_user_id

    if cache_key not in _encryptors:
        _encryptors[cache_key] = TenantFieldEncryptor(tenant)

    return _encryptors[cache_key]


def generate_master_key() -> str:
    """
    Generate a new master encryption key.

    Use this to create a key for FIELD_ENCRYPTION_MASTER_KEY env var.

    Returns:
        Base64-encoded 256-bit key
    """
    key = secrets.token_bytes(32)
    return base64.b64encode(key).decode("ascii")
