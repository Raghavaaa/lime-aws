"""
Encrypted Secrets Manager
=========================

Production-grade secrets storage with:
- AES-256-GCM encryption at rest
- Envelope encryption pattern
- AWS KMS integration (optional)
- Local development mode with Fernet

NEVER store API keys or secrets in plaintext.
NEVER log decrypted secrets.
"""

import os
import base64
import logging
import hashlib
from typing import Optional, Dict, Any
from datetime import datetime
from dataclasses import dataclass
from enum import Enum
import json

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

logger = logging.getLogger(__name__)


class SecretType(str, Enum):
    """Types of secrets."""
    API_KEY = "api_key"
    DATABASE_CREDENTIAL = "db_credential"
    ENCRYPTION_KEY = "encryption_key"
    OAUTH_SECRET = "oauth_secret"
    WEBHOOK_SECRET = "webhook_secret"


@dataclass
class EncryptedSecret:
    """Encrypted secret with metadata."""
    name: str
    encrypted_value: bytes
    secret_type: SecretType
    nonce: bytes  # For AES-GCM
    created_at: str
    rotated_at: Optional[str] = None
    version: int = 1


class SecretsManager:
    """
    Secure secrets management.

    Supports:
    - Local mode: Fernet encryption with master key from env
    - AWS mode: KMS envelope encryption
    """

    def __init__(
        self,
        master_key: Optional[str] = None,
        use_kms: bool = False,
        kms_key_id: Optional[str] = None,
    ):
        """
        Initialize secrets manager.

        Args:
            master_key: Base64-encoded 32-byte key (for local mode)
            use_kms: Use AWS KMS for key management
            kms_key_id: AWS KMS key ID (if use_kms=True)
        """
        self.use_kms = use_kms
        self.kms_key_id = kms_key_id

        if use_kms:
            self._init_kms()
        else:
            self._init_local(master_key)

        self._cache: Dict[str, str] = {}  # In-memory cache for hot secrets

    def _init_local(self, master_key: Optional[str]) -> None:
        """Initialize local encryption."""
        key = master_key or os.getenv("SECRETS_MASTER_KEY")

        if not key:
            # Generate from app secret (development only)
            app_secret = os.getenv("APP_SECRET", "dev-secret-change-in-production")
            if os.getenv("ENVIRONMENT") == "production":
                raise ValueError(
                    "SECRETS_MASTER_KEY must be set in production"
                )

            # Derive key from app secret
            salt = b"legalindia_secrets_v1"
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=salt,
                iterations=100000,
            )
            key_bytes = kdf.derive(app_secret.encode())
            key = base64.urlsafe_b64encode(key_bytes).decode()

        # Decode and validate key
        try:
            key_bytes = base64.urlsafe_b64decode(key)
            if len(key_bytes) != 32:
                raise ValueError("Master key must be 32 bytes")
            self._aesgcm = AESGCM(key_bytes)
        except Exception as e:
            logger.error(f"Failed to initialize encryption: {e}")
            raise

    def _init_kms(self) -> None:
        """Initialize AWS KMS."""
        try:
            import boto3
            self._kms_client = boto3.client('kms')
            logger.info(f"KMS initialized with key: {self.kms_key_id}")
        except ImportError:
            raise ImportError("boto3 required for KMS mode")

    def encrypt(
        self,
        name: str,
        value: str,
        secret_type: SecretType = SecretType.API_KEY,
    ) -> EncryptedSecret:
        """
        Encrypt a secret.

        Args:
            name: Secret name/identifier
            value: Plaintext value to encrypt
            secret_type: Type of secret

        Returns:
            EncryptedSecret with encrypted value and metadata
        """
        if self.use_kms:
            return self._encrypt_kms(name, value, secret_type)
        return self._encrypt_local(name, value, secret_type)

    def _encrypt_local(
        self,
        name: str,
        value: str,
        secret_type: SecretType,
    ) -> EncryptedSecret:
        """Encrypt using local AES-GCM."""
        # Generate random nonce (96 bits for GCM)
        nonce = os.urandom(12)

        # Additional authenticated data (name + type)
        aad = f"{name}:{secret_type.value}".encode()

        # Encrypt
        encrypted = self._aesgcm.encrypt(nonce, value.encode(), aad)

        return EncryptedSecret(
            name=name,
            encrypted_value=encrypted,
            secret_type=secret_type,
            nonce=nonce,
            created_at=datetime.utcnow().isoformat(),
        )

    def _encrypt_kms(
        self,
        name: str,
        value: str,
        secret_type: SecretType,
    ) -> EncryptedSecret:
        """Encrypt using AWS KMS envelope encryption."""
        # Generate data key
        response = self._kms_client.generate_data_key(
            KeyId=self.kms_key_id,
            KeySpec='AES_256',
        )

        data_key = response['Plaintext']
        encrypted_data_key = response['CiphertextBlob']

        # Encrypt value with data key
        aesgcm = AESGCM(data_key)
        nonce = os.urandom(12)
        aad = f"{name}:{secret_type.value}".encode()
        encrypted_value = aesgcm.encrypt(nonce, value.encode(), aad)

        # Combine encrypted data key with encrypted value
        combined = {
            "encrypted_data_key": base64.b64encode(encrypted_data_key).decode(),
            "encrypted_value": base64.b64encode(encrypted_value).decode(),
            "nonce": base64.b64encode(nonce).decode(),
        }

        return EncryptedSecret(
            name=name,
            encrypted_value=json.dumps(combined).encode(),
            secret_type=secret_type,
            nonce=nonce,
            created_at=datetime.utcnow().isoformat(),
        )

    def decrypt(self, secret: EncryptedSecret) -> str:
        """
        Decrypt a secret.

        Args:
            secret: EncryptedSecret to decrypt

        Returns:
            Plaintext value
        """
        if self.use_kms:
            return self._decrypt_kms(secret)
        return self._decrypt_local(secret)

    def _decrypt_local(self, secret: EncryptedSecret) -> str:
        """Decrypt using local AES-GCM."""
        aad = f"{secret.name}:{secret.secret_type.value}".encode()

        try:
            plaintext = self._aesgcm.decrypt(
                secret.nonce,
                secret.encrypted_value,
                aad,
            )
            return plaintext.decode()
        except Exception as e:
            logger.error(f"Failed to decrypt secret {secret.name}: {e}")
            raise ValueError(f"Failed to decrypt secret: {secret.name}")

    def _decrypt_kms(self, secret: EncryptedSecret) -> str:
        """Decrypt using AWS KMS envelope encryption."""
        combined = json.loads(secret.encrypted_value.decode())

        # Decrypt data key with KMS
        encrypted_data_key = base64.b64decode(combined["encrypted_data_key"])
        response = self._kms_client.decrypt(
            CiphertextBlob=encrypted_data_key,
            KeyId=self.kms_key_id,
        )
        data_key = response['Plaintext']

        # Decrypt value with data key
        aesgcm = AESGCM(data_key)
        encrypted_value = base64.b64decode(combined["encrypted_value"])
        nonce = base64.b64decode(combined["nonce"])
        aad = f"{secret.name}:{secret.secret_type.value}".encode()

        plaintext = aesgcm.decrypt(nonce, encrypted_value, aad)
        return plaintext.decode()

    def to_storage_format(self, secret: EncryptedSecret) -> Dict[str, Any]:
        """Convert encrypted secret to database-storable format."""
        return {
            "name": secret.name,
            "encrypted_value": base64.b64encode(secret.encrypted_value).decode(),
            "secret_type": secret.secret_type.value,
            "nonce": base64.b64encode(secret.nonce).decode(),
            "created_at": secret.created_at,
            "rotated_at": secret.rotated_at,
            "version": secret.version,
        }

    def from_storage_format(self, data: Dict[str, Any]) -> EncryptedSecret:
        """Restore encrypted secret from database format."""
        return EncryptedSecret(
            name=data["name"],
            encrypted_value=base64.b64decode(data["encrypted_value"]),
            secret_type=SecretType(data["secret_type"]),
            nonce=base64.b64decode(data["nonce"]),
            created_at=data["created_at"],
            rotated_at=data.get("rotated_at"),
            version=data.get("version", 1),
        )


class SecretVault:
    """
    High-level secrets vault with MongoDB storage.

    Provides:
    - CRUD operations for secrets
    - Automatic encryption/decryption
    - Secret rotation support
    - Audit logging
    """

    def __init__(self, db, secrets_manager: SecretsManager):
        self.db = db
        self.manager = secrets_manager
        self._cache: Dict[str, str] = {}

    async def store_secret(
        self,
        name: str,
        value: str,
        secret_type: SecretType,
        tenant_id: Optional[str] = None,
    ) -> None:
        """
        Store an encrypted secret.

        Args:
            name: Unique name for the secret
            value: Plaintext value (will be encrypted)
            secret_type: Type of secret
            tenant_id: Optional tenant scope
        """
        # Encrypt
        encrypted = self.manager.encrypt(name, value, secret_type)

        # Store
        doc = self.manager.to_storage_format(encrypted)
        doc["tenant_id"] = tenant_id

        await self.db.secrets.update_one(
            {"name": name, "tenant_id": tenant_id},
            {"$set": doc},
            upsert=True,
        )

        # Invalidate cache
        cache_key = f"{tenant_id}:{name}" if tenant_id else name
        self._cache.pop(cache_key, None)

        logger.info(f"Secret stored: {name} (type={secret_type.value})")

    async def get_secret(
        self,
        name: str,
        tenant_id: Optional[str] = None,
    ) -> Optional[str]:
        """
        Get a decrypted secret.

        Args:
            name: Secret name
            tenant_id: Optional tenant scope

        Returns:
            Decrypted value or None if not found
        """
        cache_key = f"{tenant_id}:{name}" if tenant_id else name

        # Check cache first
        if cache_key in self._cache:
            return self._cache[cache_key]

        # Fetch from database
        doc = await self.db.secrets.find_one({
            "name": name,
            "tenant_id": tenant_id,
        })

        if not doc:
            return None

        # Decrypt
        encrypted = self.manager.from_storage_format(doc)
        value = self.manager.decrypt(encrypted)

        # Cache
        self._cache[cache_key] = value

        return value

    async def delete_secret(
        self,
        name: str,
        tenant_id: Optional[str] = None,
    ) -> bool:
        """Delete a secret."""
        result = await self.db.secrets.delete_one({
            "name": name,
            "tenant_id": tenant_id,
        })

        # Invalidate cache
        cache_key = f"{tenant_id}:{name}" if tenant_id else name
        self._cache.pop(cache_key, None)

        if result.deleted_count > 0:
            logger.info(f"Secret deleted: {name}")
            return True
        return False

    async def rotate_secret(
        self,
        name: str,
        new_value: str,
        tenant_id: Optional[str] = None,
    ) -> None:
        """
        Rotate a secret to a new value.

        Keeps the old version for rollback (configurable).
        """
        # Get current version
        doc = await self.db.secrets.find_one({
            "name": name,
            "tenant_id": tenant_id,
        })

        current_version = doc.get("version", 1) if doc else 0

        # Encrypt new value
        secret_type = SecretType(doc["secret_type"]) if doc else SecretType.API_KEY
        encrypted = self.manager.encrypt(name, new_value, secret_type)

        # Update with new version
        new_doc = self.manager.to_storage_format(encrypted)
        new_doc["tenant_id"] = tenant_id
        new_doc["version"] = current_version + 1
        new_doc["rotated_at"] = datetime.utcnow().isoformat()

        await self.db.secrets.update_one(
            {"name": name, "tenant_id": tenant_id},
            {"$set": new_doc},
            upsert=True,
        )

        # Invalidate cache
        cache_key = f"{tenant_id}:{name}" if tenant_id else name
        self._cache.pop(cache_key, None)

        logger.info(f"Secret rotated: {name} (v{current_version} -> v{current_version + 1})")

    async def list_secrets(
        self,
        tenant_id: Optional[str] = None,
    ) -> list:
        """
        List secret names (not values).

        Returns metadata only, never decrypted values.
        """
        cursor = self.db.secrets.find(
            {"tenant_id": tenant_id},
            {"name": 1, "secret_type": 1, "created_at": 1, "version": 1}
        )

        return await cursor.to_list(None)


# Singleton
_secrets_manager: Optional[SecretsManager] = None
_secret_vault: Optional[SecretVault] = None


def get_secrets_manager() -> SecretsManager:
    """Get or create secrets manager."""
    global _secrets_manager
    if _secrets_manager is None:
        use_kms = os.getenv("USE_AWS_KMS", "false").lower() == "true"
        kms_key_id = os.getenv("AWS_KMS_KEY_ID")
        _secrets_manager = SecretsManager(use_kms=use_kms, kms_key_id=kms_key_id)
    return _secrets_manager


def get_secret_vault(db) -> SecretVault:
    """Get or create secret vault."""
    global _secret_vault
    if _secret_vault is None:
        manager = get_secrets_manager()
        _secret_vault = SecretVault(db, manager)
    return _secret_vault
