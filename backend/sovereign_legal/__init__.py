"""
SOVEREIGN LEGAL INFRASTRUCTURE GENE CODE
=========================================

Five Non-Negotiable Patterns for Legal-Grade Systems:

1. Infrastructure Semantic Split (VolatilePerformanceLayer vs LegalIdempotencyVault)
2. Cryptographic Purpose Binding (AAD - Additional Authenticated Data)
3. Envelope Encryption (Keys Never Touch App)
4. Canonicalization (Deterministic Truth)
5. Residency Kill-Switch (Fail-Closed)

FOUNDATIONAL PRINCIPLE:
    Legal infrastructure is NOT web infrastructure.

    Web Infrastructure:
        Goal: Uptime, speed, scale
        Tolerance: Best effort (99.9% acceptable)
        Failure mode: Service degradation
        Recovery: Patch and resume

    Legal Infrastructure:
        Goal: Correctness, defensibility, sovereignty
        Tolerance: Zero compromise (100% or inadmissible)
        Failure mode: Kill-switch activation
        Recovery: Fix root cause before restart

These patterns are MANDATORY. They are not optimizations.
"""

from .exceptions import (
    SovereignLegalError,
    IllegalStorageConfiguration,
    OperationForbidden,
    CryptographicPurposeViolation,
    SovereigntyViolation,
    RegionUnknownError,
    CanonicalSerializationError,
)

from .storage_classification import (
    StorageClassification,
    DataClassification,
    StorageType,
)
from .volatile_performance_layer import VolatilePerformanceLayer
from .legal_idempotency_vault import LegalIdempotencyVault
from .purpose_bound_encryption import (
    PurposeBoundEncryption,
    Purpose,
    PurposeBindingContext,
    DataClassificationLevel,
)
from .envelope_encryption import (
    EnvelopeEncryption,
    LocalKMSProvider,
    AWSKMSProvider,
    serialize_envelope,
    deserialize_envelope,
)
from .canonical_serializer import (
    CanonicalSerializer,
    generate_idempotency_key,
    generate_content_hash,
)
from .residency_kill_switch import (
    ResidencyKillSwitch,
    requires_sovereignty,
    SovereigntyGuard,
)
from .audit import SovereignAuditLogger, audit, AuditEventType, AuditSeverity
from .sovereign_legal_system import (
    SovereignLegalSystem,
    SovereignLegalSystemConfig,
    create_sovereign_system,
)

__all__ = [
    # Exceptions
    'SovereignLegalError',
    'IllegalStorageConfiguration',
    'OperationForbidden',
    'CryptographicPurposeViolation',
    'SovereigntyViolation',
    'RegionUnknownError',
    'CanonicalSerializationError',

    # Pattern I: Infrastructure Semantic Split
    'StorageClassification',
    'DataClassification',
    'StorageType',
    'VolatilePerformanceLayer',
    'LegalIdempotencyVault',

    # Pattern II: Cryptographic Purpose Binding
    'PurposeBoundEncryption',
    'Purpose',
    'PurposeBindingContext',
    'DataClassificationLevel',

    # Pattern III: Envelope Encryption
    'EnvelopeEncryption',
    'LocalKMSProvider',
    'AWSKMSProvider',
    'serialize_envelope',
    'deserialize_envelope',

    # Pattern IV: Canonicalization
    'CanonicalSerializer',
    'generate_idempotency_key',
    'generate_content_hash',

    # Pattern V: Residency Kill-Switch
    'ResidencyKillSwitch',
    'requires_sovereignty',
    'SovereigntyGuard',

    # Audit
    'SovereignAuditLogger',
    'audit',
    'AuditEventType',
    'AuditSeverity',

    # Integration
    'SovereignLegalSystem',
    'SovereignLegalSystemConfig',
    'create_sovereign_system',
]

__version__ = '1.0.0'
