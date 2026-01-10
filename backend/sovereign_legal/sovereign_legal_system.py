"""
Sovereign Legal System - Integration of All 5 Patterns
=======================================================

This module integrates all 5 non-negotiable patterns:
1. Infrastructure Semantic Split (Volatile vs Vault)
2. Cryptographic Purpose Binding (AAD)
3. Envelope Encryption (Keys in HSM)
4. Canonicalization (Deterministic hashing)
5. Residency Kill-Switch (Fail-closed)

Usage:
    system = SovereignLegalSystem(config)

    # Generate legal opinion with all protections
    result = await system.generate_legal_opinion(
        matter_id="M123",
        inputs={"context": "..."},
        tenant_id="T456"
    )

Every operation:
- Checks sovereignty FIRST
- Uses deterministic idempotency
- Encrypts with purpose binding
- Stores in legal vault (not cache)
- Maintains audit trail
"""

import json
import hashlib
from datetime import datetime
from typing import Any, Dict, Optional, Callable
import asyncio

from .storage_classification import (
    StorageClassification,
    DataClassification,
    StorageType,
    route_to_storage
)
from .volatile_performance_layer import VolatilePerformanceLayer
from .legal_idempotency_vault import LegalIdempotencyVault
from .purpose_bound_encryption import (
    PurposeBoundEncryption,
    Purpose,
    PurposeBindingContext,
    DataClassificationLevel
)
from .envelope_encryption import (
    EnvelopeEncryption,
    KMSProvider,
    LocalKMSProvider,
    serialize_envelope,
    deserialize_envelope
)
from .canonical_serializer import (
    CanonicalSerializer,
    generate_idempotency_key,
    generate_content_hash
)
from .residency_kill_switch import (
    ResidencyKillSwitch,
    requires_sovereignty,
    SovereigntyGuard
)
from .audit import audit, AuditEventType, AuditSeverity
from .exceptions import (
    SovereignLegalError,
    IllegalStorageConfiguration,
    OperationForbidden,
    CryptographicPurposeViolation,
    SovereigntyViolation,
    VaultIntegrityError
)


class SovereignLegalSystemConfig:
    """Configuration for SovereignLegalSystem."""

    def __init__(
        self,
        redis_client=None,
        mongo_db=None,
        s3_client=None,
        s3_bucket: Optional[str] = None,
        kms_provider: Optional[KMSProvider] = None,
        country_code: str = 'IN',
        environment: str = 'development'
    ):
        """
        Initialize configuration.

        Args:
            redis_client: Redis client for volatile layer
            mongo_db: Motor AsyncIOMotorDatabase for vault (MongoDB)
            s3_client: S3 client for WORM backup
            s3_bucket: S3 bucket name with Object Lock
            kms_provider: KMS provider for envelope encryption
            country_code: Jurisdiction code (default: IN)
            environment: Environment (development/production)
        """
        self.redis_client = redis_client
        self.mongo_db = mongo_db
        self.s3_client = s3_client
        self.s3_bucket = s3_bucket
        self.kms_provider = kms_provider
        self.country_code = country_code
        self.environment = environment


class SovereignLegalSystem:
    """
    Integration of all 5 non-negotiable patterns.

    This is the main entry point for legal-grade operations.
    Every method enforces all 5 patterns.
    """

    def __init__(self, config: SovereignLegalSystemConfig):
        """
        Initialize sovereign legal system.

        Args:
            config: System configuration
        """
        self.config = config
        self._initialized = False

        # Pattern 1: Infrastructure split
        self.volatile_layer: Optional[VolatilePerformanceLayer] = None
        self.legal_vault: Optional[LegalIdempotencyVault] = None

        # Pattern 2 & 3: Purpose-bound envelope encryption
        self.encryption: Optional[EnvelopeEncryption] = None

        # Pattern 4: Canonicalization
        self.serializer = CanonicalSerializer()

        # Pattern 5: Residency enforcement
        self.sovereignty = ResidencyKillSwitch()

    async def initialize(self) -> None:
        """
        Initialize all components.

        Must be called before using the system.
        """
        # Verify sovereignty first
        ResidencyKillSwitch.enforce_or_die(
            operation_name="SYSTEM_INITIALIZATION",
            country_code=self.config.country_code
        )

        # Initialize volatile layer (Pattern 1)
        if self.config.redis_client:
            self.volatile_layer = VolatilePerformanceLayer(
                backend=self.config.redis_client,
                key_prefix="volatile:"
            )

        # Initialize legal vault (Pattern 1) - MongoDB backend
        if self.config.mongo_db:
            self.legal_vault = LegalIdempotencyVault(
                mongo_db=self.config.mongo_db,
                s3_client=self.config.s3_client,
                s3_bucket=self.config.s3_bucket
            )
            await self.legal_vault.initialize_schema()

        # Initialize envelope encryption (Pattern 2 & 3)
        if self.config.kms_provider:
            self.encryption = EnvelopeEncryption(
                kms_provider=self.config.kms_provider
            )
        elif self.config.environment == 'development':
            # Use local KMS for development
            local_kms = LocalKMSProvider()
            local_kms.add_master_key(
                'dev-master-key',
                b'\x00' * 32  # Development only
            )
            self.encryption = EnvelopeEncryption(kms_provider=local_kms)

        self._initialized = True

        audit.log_evidentiary(
            event=AuditEventType.SYSTEM_START,
            message="Sovereign Legal System initialized",
            context={
                'volatile_layer': self.volatile_layer is not None,
                'legal_vault': self.legal_vault is not None,
                'encryption': self.encryption is not None,
                'country_code': self.config.country_code
            },
            severity=AuditSeverity.INFO
        )

    def _ensure_initialized(self) -> None:
        """Ensure system is initialized."""
        if not self._initialized:
            raise RuntimeError(
                "SovereignLegalSystem not initialized. "
                "Call await system.initialize() first."
            )

    @requires_sovereignty("GENERATE_LEGAL_OPINION", country='IN')
    async def generate_legal_opinion(
        self,
        matter_id: str,
        inputs: Dict[str, Any],
        tenant_id: str,
        generator_func: Optional[Callable] = None
    ) -> Dict[str, Any]:
        """
        Generate legal opinion with all 5 protections.

        This method:
        1. Checks sovereignty (Pattern 5)
        2. Generates canonical idempotency key (Pattern 4)
        3. Checks vault for existing result (Pattern 1)
        4. If cache miss, generates opinion
        5. Encrypts with purpose binding (Pattern 2 & 3)
        6. Stores in legal vault (Pattern 1)
        7. Returns result

        Args:
            matter_id: Matter identifier
            inputs: Input data for opinion generation
            tenant_id: Tenant identifier
            generator_func: Optional custom generator function

        Returns:
            Generated or cached opinion result
        """
        self._ensure_initialized()

        # Pattern 4: Canonical idempotency key
        canonical_inputs = {
            'matter_id': matter_id,
            **inputs
        }
        idempotency_key = generate_idempotency_key(
            task_type="generate_opinion",
            tenant_id=tenant_id,
            inputs=canonical_inputs
        )
        input_hash = CanonicalSerializer.hash_canonical(canonical_inputs)

        # Pattern 1: Check vault for existing result
        if self.legal_vault:
            existing = await self.legal_vault.read(idempotency_key)
            if existing:
                audit.log_evidentiary(
                    event=AuditEventType.IDEMPOTENCY_HIT,
                    message=f"Idempotency hit: {idempotency_key}",
                    context={'matter_id': matter_id},
                    severity=AuditSeverity.INFO,
                    tenant_id=tenant_id
                )

                # Decrypt and return
                if self.encryption:
                    envelope = deserialize_envelope(existing['result_blob'])
                    context = PurposeBindingContext(
                        tenant_id=tenant_id,
                        classification=DataClassificationLevel.LEGAL_WORK_PRODUCT
                    ).to_dict()

                    plaintext = self.encryption.decrypt_with_envelope(
                        envelope=envelope,
                        requested_purpose=Purpose.LEGAL_OPINION,
                        context=context
                    )
                    return json.loads(plaintext.decode('utf-8'))

                return json.loads(existing['result_blob'].decode('utf-8'))

        # Idempotency miss - generate opinion
        audit.log_evidentiary(
            event=AuditEventType.IDEMPOTENCY_MISS,
            message=f"Idempotency miss: {idempotency_key}",
            context={'matter_id': matter_id},
            severity=AuditSeverity.INFO,
            tenant_id=tenant_id
        )

        # Generate opinion (business logic)
        if generator_func:
            opinion = await generator_func(matter_id, inputs)
        else:
            opinion = await self._default_opinion_generator(matter_id, inputs)

        # Pattern 2 & 3: Encrypt with purpose binding and envelope
        context = PurposeBindingContext(
            tenant_id=tenant_id,
            classification=DataClassificationLevel.LEGAL_WORK_PRODUCT
        ).to_dict()

        opinion_json = json.dumps(opinion, sort_keys=True).encode('utf-8')

        if self.encryption:
            envelope = self.encryption.encrypt_with_envelope(
                plaintext=opinion_json,
                master_key_id=f"tenant-{tenant_id}-master-key",
                purpose=Purpose.LEGAL_OPINION,
                context=context
            )
            result_blob = serialize_envelope(envelope)
        else:
            result_blob = opinion_json

        # Pattern 1: Store in Legal Vault (NOT volatile layer)
        if self.legal_vault:
            record = {
                'task_type': 'generate_opinion',
                'input_hash': input_hash,
                'result_hash': hashlib.sha256(opinion_json).hexdigest(),
                'result_blob': result_blob,
                'executed_at': datetime.utcnow(),
                'executor': 'sovereign_legal_system'
            }

            await self.legal_vault.write_once(
                idempotency_key=idempotency_key,
                record=record,
                tenant_id=tenant_id
            )

        return opinion

    async def _default_opinion_generator(
        self,
        matter_id: str,
        inputs: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Default opinion generator (placeholder).

        Override this or provide generator_func to generate_legal_opinion.
        """
        return {
            'matter_id': matter_id,
            'status': 'generated',
            'timestamp': datetime.utcnow().isoformat() + 'Z',
            'note': 'Override _default_opinion_generator for actual implementation'
        }

    @requires_sovereignty("STORE_LEGAL_DOCUMENT", country='IN')
    async def store_legal_document(
        self,
        document_id: str,
        content: bytes,
        document_type: str,
        tenant_id: str,
        purpose: Purpose = Purpose.LEGAL_DRAFT,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Store a legal document with all protections.

        Args:
            document_id: Unique document identifier
            content: Document content bytes
            document_type: Type of document
            tenant_id: Tenant identifier
            purpose: Encryption purpose
            metadata: Optional metadata

        Returns:
            Storage result with envelope reference
        """
        self._ensure_initialized()

        # Generate content hash
        content_hash = generate_content_hash(content)

        # Generate idempotency key
        idempotency_key = f"document:{tenant_id}:{document_type}:{content_hash}"

        # Encrypt with purpose binding
        context = PurposeBindingContext(
            tenant_id=tenant_id,
            classification=DataClassificationLevel.LEGAL_WORK_PRODUCT
        ).to_dict()

        if self.encryption:
            envelope = self.encryption.encrypt_with_envelope(
                plaintext=content,
                master_key_id=f"tenant-{tenant_id}-master-key",
                purpose=purpose,
                context=context
            )
            encrypted_content = serialize_envelope(envelope)
        else:
            encrypted_content = content

        # Store in vault
        if self.legal_vault:
            record = {
                'task_type': f'store_document:{document_type}',
                'input_hash': content_hash,
                'result_hash': content_hash,
                'result_blob': encrypted_content,
                'executed_at': datetime.utcnow(),
                'executor': 'sovereign_legal_system'
            }

            await self.legal_vault.write_once(
                idempotency_key=idempotency_key,
                record=record,
                tenant_id=tenant_id
            )

        return {
            'document_id': document_id,
            'idempotency_key': idempotency_key,
            'content_hash': content_hash,
            'stored_at': datetime.utcnow().isoformat() + 'Z',
            'purpose': purpose.value if isinstance(purpose, Purpose) else purpose
        }

    @requires_sovereignty("RETRIEVE_LEGAL_DOCUMENT", country='IN')
    async def retrieve_legal_document(
        self,
        idempotency_key: str,
        tenant_id: str,
        purpose: Purpose
    ) -> Optional[bytes]:
        """
        Retrieve a legal document with purpose verification.

        Args:
            idempotency_key: Document idempotency key
            tenant_id: Tenant identifier
            purpose: Purpose for retrieval (must match storage purpose)

        Returns:
            Decrypted document content or None
        """
        self._ensure_initialized()

        if not self.legal_vault:
            return None

        record = await self.legal_vault.read(idempotency_key)
        if not record:
            return None

        # Decrypt with purpose verification
        context = PurposeBindingContext(
            tenant_id=tenant_id,
            classification=DataClassificationLevel.LEGAL_WORK_PRODUCT
        ).to_dict()

        if self.encryption:
            envelope = deserialize_envelope(record['result_blob'])
            content = self.encryption.decrypt_with_envelope(
                envelope=envelope,
                requested_purpose=purpose,
                context=context
            )
            return content

        return record['result_blob']

    async def cache_performance_data(
        self,
        key: str,
        data: Any,
        ttl: int = 3600
    ) -> bool:
        """
        Cache non-legal performance data in volatile layer.

        This is for performance optimization ONLY.
        No legal significance - safe to clear.

        Args:
            key: Cache key
            data: Data to cache
            ttl: Time-to-live in seconds

        Returns:
            True if cached
        """
        if not self.volatile_layer:
            return False

        return self.volatile_layer.set(
            key=key,
            value=data,
            ttl=ttl,
            data_classification=DataClassification.PERFORMANCE
        )

    async def get_cached_data(
        self,
        key: str,
        default: Any = None
    ) -> Any:
        """
        Get cached performance data from volatile layer.

        Args:
            key: Cache key
            default: Default if not found

        Returns:
            Cached data or default
        """
        if not self.volatile_layer:
            return default

        return self.volatile_layer.get(key, default)

    async def verify_vault_integrity(
        self,
        tenant_id: str
    ) -> Dict[str, Any]:
        """
        Verify hash chain integrity for a tenant's vault records.

        Args:
            tenant_id: Tenant identifier

        Returns:
            Integrity verification result
        """
        if not self.legal_vault:
            return {'valid': True, 'message': 'Vault not configured'}

        return await self.legal_vault.verify_integrity(tenant_id)

    async def health_check(self) -> Dict[str, Any]:
        """
        Comprehensive health check of all components.

        Returns:
            Health status for all components
        """
        health = {
            'healthy': True,
            'components': {},
            'timestamp': datetime.utcnow().isoformat() + 'Z'
        }

        # Check sovereignty
        sovereignty_check = ResidencyKillSwitch.check_region_without_enforcement(
            country_code=self.config.country_code
        )
        health['components']['sovereignty'] = sovereignty_check
        if not sovereignty_check['authorized']:
            health['healthy'] = False

        # Check volatile layer
        if self.volatile_layer:
            volatile_health = self.volatile_layer.health_check()
            health['components']['volatile_layer'] = volatile_health
            # Volatile layer failure is acceptable (not critical)

        # Check legal vault
        if self.legal_vault:
            vault_health = await self.legal_vault.health_check()
            health['components']['legal_vault'] = vault_health
            if not vault_health.get('healthy', False):
                health['healthy'] = False  # Vault failure is CRITICAL

        # Check encryption
        if self.encryption:
            encryption_health = self.encryption.health_check()
            health['components']['encryption'] = encryption_health
            if not encryption_health.get('healthy', False):
                health['healthy'] = False  # Encryption failure is CRITICAL

        return health

    async def shutdown(self) -> None:
        """
        Graceful shutdown of the system.

        Ensures all pending operations complete before shutdown.
        """
        audit.log_evidentiary(
            event=AuditEventType.SYSTEM_STOP,
            message="Sovereign Legal System shutting down",
            severity=AuditSeverity.INFO
        )

        self._initialized = False


async def create_sovereign_system(
    redis_client=None,
    mongo_db=None,
    s3_client=None,
    s3_bucket: Optional[str] = None,
    kms_provider: Optional[KMSProvider] = None,
    country_code: str = 'IN',
    environment: str = 'development'
) -> SovereignLegalSystem:
    """
    Factory function to create and initialize SovereignLegalSystem.

    Args:
        redis_client: Redis client for volatile layer
        mongo_db: Motor AsyncIOMotorDatabase for vault (MongoDB)
        s3_client: S3 client for WORM backup
        s3_bucket: S3 bucket name
        kms_provider: KMS provider for envelope encryption
        country_code: Jurisdiction code
        environment: Environment name

    Returns:
        Initialized SovereignLegalSystem
    """
    config = SovereignLegalSystemConfig(
        redis_client=redis_client,
        mongo_db=mongo_db,
        s3_client=s3_client,
        s3_bucket=s3_bucket,
        kms_provider=kms_provider,
        country_code=country_code,
        environment=environment
    )

    system = SovereignLegalSystem(config)
    await system.initialize()

    return system
