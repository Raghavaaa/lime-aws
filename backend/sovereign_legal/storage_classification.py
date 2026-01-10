"""
Storage Classification - Pattern I: Infrastructure Semantic Split
==================================================================

Two mutually exclusive storage layers:
1. VolatilePerformanceLayer - Speed optimization ONLY (no legal significance)
2. LegalIdempotencyVault - Permanent legal proof (total legal significance)

BANNED TERM: "Cache" (implies disposable - legal records are sacred)

This module enforces the classification at the architecture level.
"""

from typing import Any, Dict, List, Optional
from enum import Enum

from .exceptions import IllegalStorageConfiguration


class DataClassification(str, Enum):
    """
    Data classification levels for storage routing.

    Legal significance determines storage layer:
    - EVIDENTIARY/IDEMPOTENCY/LEGAL_PROOF → LegalIdempotencyVault
    - PERFORMANCE/SESSION/TEMPORARY → VolatilePerformanceLayer
    """
    # Legal records - MUST go to Vault
    EVIDENTIARY = "EVIDENTIARY"           # Court-admissible records
    IDEMPOTENCY = "IDEMPOTENCY"           # Idempotency keys and results
    LEGAL_PROOF = "LEGAL_PROOF"           # Legal work product
    AUDIT_TRAIL = "AUDIT_TRAIL"           # Audit logs
    PRIVILEGED = "PRIVILEGED"             # Attorney-client privileged

    # Operational records - Can go to Volatile
    PERFORMANCE = "PERFORMANCE"            # API response cache
    SESSION = "SESSION"                    # User session state
    TEMPORARY = "TEMPORARY"               # Temporary computations
    RATE_LIMIT = "RATE_LIMIT"             # Rate limiting counters


class StorageType(str, Enum):
    """Storage layer types."""
    VOLATILE = "VOLATILE"                 # VolatilePerformanceLayer
    VAULT = "VAULT"                       # LegalIdempotencyVault


class StorageClassification:
    """
    Enforce semantic separation at architecture level.

    This class determines which storage layer data belongs to
    based on its classification. It prevents CRITICAL mistakes
    like storing legal records in volatile storage.
    """

    # Classifications that MUST go to Vault
    VAULT_REQUIRED_CLASSIFICATIONS = {
        DataClassification.EVIDENTIARY,
        DataClassification.IDEMPOTENCY,
        DataClassification.LEGAL_PROOF,
        DataClassification.AUDIT_TRAIL,
        DataClassification.PRIVILEGED,
    }

    # Classifications that CAN go to Volatile
    VOLATILE_ALLOWED_CLASSIFICATIONS = {
        DataClassification.PERFORMANCE,
        DataClassification.SESSION,
        DataClassification.TEMPORARY,
        DataClassification.RATE_LIMIT,
    }

    # Storage layer configurations
    VOLATILE = {
        'legal_name': 'VolatilePerformanceLayer',
        'purpose': 'speed_optimization',
        'durability': 'ephemeral',
        'deletion_allowed': True,
        'backup_required': False,
        'legal_significance': False,
        'court_discoverable': False,
        'max_ttl': 86400,  # 24 hours
        'description': (
            "For speed optimization ONLY. Zero legal significance. "
            "Can be cleared without legal consequence. "
            "If it dies, user waits 200ms longer (acceptable)."
        )
    }

    VAULT = {
        'legal_name': 'LegalIdempotencyVault',
        'purpose': 'permanent_legal_record',
        'durability': 'permanent',
        'deletion_allowed': False,  # Retention law only
        'backup_required': True,
        'legal_significance': True,
        'court_discoverable': True,
        'min_retention': 2555,  # 7 years (India legal requirement)
        'description': (
            "For permanent legal records. Total legal significance. "
            "Deletion FORBIDDEN (retention law only). "
            "If it dies, business STOPS (unacceptable)."
        )
    }

    @classmethod
    def validate_storage_choice(
        cls,
        data_classification: DataClassification,
        storage_type: StorageType
    ) -> bool:
        """
        Prevent storing legal records in volatile storage.
        This is a HARD CONSTRAINT enforced at runtime.

        Args:
            data_classification: The classification of the data
            storage_type: The storage layer being used

        Returns:
            True if valid configuration

        Raises:
            IllegalStorageConfiguration: If legal data targeted for volatile storage
        """
        # Convert strings to enums if needed
        if isinstance(data_classification, str):
            data_classification = DataClassification(data_classification)

        if isinstance(storage_type, str):
            storage_type = StorageType(storage_type)

        # Check if legal data is being stored in volatile storage
        if data_classification in cls.VAULT_REQUIRED_CLASSIFICATIONS:
            if storage_type != StorageType.VAULT:
                raise IllegalStorageConfiguration(
                    f"Legal records MUST be stored in LegalIdempotencyVault. "
                    f"VolatilePerformanceLayer is NOT acceptable for {data_classification.value}. "
                    f"This would destroy legal evidence and violate retention requirements.",
                    data_classification=data_classification.value,
                    attempted_storage='VolatilePerformanceLayer',
                    required_storage='LegalIdempotencyVault'
                )

        return True

    @classmethod
    def get_required_storage(
        cls,
        data_classification: DataClassification
    ) -> StorageType:
        """
        Determine the required storage layer for a classification.

        Args:
            data_classification: The classification of the data

        Returns:
            The required StorageType
        """
        if isinstance(data_classification, str):
            data_classification = DataClassification(data_classification)

        if data_classification in cls.VAULT_REQUIRED_CLASSIFICATIONS:
            return StorageType.VAULT

        return StorageType.VOLATILE

    @classmethod
    def get_storage_config(cls, storage_type: StorageType) -> Dict[str, Any]:
        """
        Get configuration for a storage layer.

        Args:
            storage_type: The storage layer type

        Returns:
            Configuration dictionary
        """
        if isinstance(storage_type, str):
            storage_type = StorageType(storage_type)

        if storage_type == StorageType.VAULT:
            return cls.VAULT.copy()

        return cls.VOLATILE.copy()

    @classmethod
    def list_vault_classifications(cls) -> List[str]:
        """List all classifications that require vault storage."""
        return [c.value for c in cls.VAULT_REQUIRED_CLASSIFICATIONS]

    @classmethod
    def list_volatile_classifications(cls) -> List[str]:
        """List all classifications that can use volatile storage."""
        return [c.value for c in cls.VOLATILE_ALLOWED_CLASSIFICATIONS]


def route_to_storage(
    data_classification: DataClassification,
    volatile_layer,
    legal_vault
):
    """
    Route data to the correct storage layer based on classification.

    This is a helper function for automatic storage routing.

    Args:
        data_classification: The classification of the data
        volatile_layer: VolatilePerformanceLayer instance
        legal_vault: LegalIdempotencyVault instance

    Returns:
        The appropriate storage layer instance
    """
    required_storage = StorageClassification.get_required_storage(data_classification)

    if required_storage == StorageType.VAULT:
        return legal_vault

    return volatile_layer
