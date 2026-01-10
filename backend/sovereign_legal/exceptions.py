"""
Sovereign Legal Infrastructure Exceptions
==========================================

Custom exceptions for legal-grade infrastructure failures.
These exceptions represent SERIOUS failures that must be:
1. Logged as evidentiary records
2. Escalated to security/compliance teams
3. NOT silently caught or ignored
"""

from typing import Optional, List, Dict, Any


class SovereignLegalError(Exception):
    """
    Base exception for all sovereign legal infrastructure errors.

    All sovereign legal exceptions:
    - Must be logged as critical events
    - Cannot be silently caught
    - May trigger system halt
    """

    def __init__(
        self,
        message: str,
        error_code: str = "SOVEREIGN_ERROR",
        severity: str = "CRITICAL",
        context: Optional[Dict[str, Any]] = None,
        notify_teams: Optional[List[str]] = None
    ):
        self.message = message
        self.error_code = error_code
        self.severity = severity
        self.context = context or {}
        self.notify_teams = notify_teams or ['security', 'compliance']

        super().__init__(self.message)

    def to_dict(self) -> Dict[str, Any]:
        """Convert exception to dictionary for logging."""
        return {
            'error_type': self.__class__.__name__,
            'error_code': self.error_code,
            'message': self.message,
            'severity': self.severity,
            'context': self.context,
            'notify_teams': self.notify_teams
        }


class IllegalStorageConfiguration(SovereignLegalError):
    """
    Raised when attempting to store legal records in volatile storage.

    Legal records MUST be stored in LegalIdempotencyVault.
    VolatilePerformanceLayer is NOT acceptable for evidentiary data.

    This is a CONFIGURATION error that must be fixed before deployment.
    """

    def __init__(
        self,
        message: str,
        data_classification: Optional[str] = None,
        attempted_storage: Optional[str] = None,
        required_storage: str = "LegalIdempotencyVault"
    ):
        context = {
            'data_classification': data_classification,
            'attempted_storage': attempted_storage,
            'required_storage': required_storage
        }

        super().__init__(
            message=message,
            error_code="ILLEGAL_STORAGE_CONFIG",
            severity="CRITICAL",
            context=context,
            notify_teams=['security', 'compliance', 'engineering']
        )


class OperationForbidden(SovereignLegalError):
    """
    Raised when attempting a forbidden operation on legal records.

    Examples:
    - Attempting to clear LegalIdempotencyVault
    - Attempting to modify WORM records
    - Attempting to delete evidentiary data

    This is an OPERATIONAL error that may indicate malicious activity.
    """

    def __init__(
        self,
        message: str,
        operation: Optional[str] = None,
        target: Optional[str] = None,
        attempted_by: Optional[str] = None
    ):
        context = {
            'forbidden_operation': operation,
            'target': target,
            'attempted_by': attempted_by
        }

        super().__init__(
            message=message,
            error_code="OPERATION_FORBIDDEN",
            severity="CRITICAL",
            context=context,
            notify_teams=['security', 'compliance', 'legal']
        )


class CryptographicPurposeViolation(SovereignLegalError):
    """
    Raised when decryption fails due to purpose mismatch.

    This is a MATHEMATICAL failure - the AAD (Additional Authenticated Data)
    used during decryption does not match the AAD used during encryption.

    This cannot be bypassed by code modification - it's cryptographic.

    Indicates potential:
    - Unauthorized access attempt
    - Purpose limitation bypass attempt
    - Data tampering
    """

    def __init__(
        self,
        message: str,
        requested_purpose: Optional[str] = None,
        tenant_id: Optional[str] = None,
        data_classification: Optional[str] = None
    ):
        context = {
            'requested_purpose': requested_purpose,
            'tenant_id': tenant_id,
            'data_classification': data_classification,
            'failure_type': 'AES-GCM_AUTHENTICATION_FAILED'
        }

        super().__init__(
            message=message,
            error_code="CRYPTOGRAPHIC_PURPOSE_VIOLATION",
            severity="CRITICAL",
            context=context,
            notify_teams=['security', 'compliance', 'legal']
        )


class SovereigntyViolation(SovereignLegalError):
    """
    Raised when data sovereignty would be violated.

    This is the KILL-SWITCH exception.

    When raised:
    1. All operations MUST abort
    2. In-flight data MUST be zeroized
    3. System MUST halt
    4. Security team MUST be alerted
    5. System MUST NOT restart without approval

    This exception protects against:
    - Data leaving authorized regions
    - Failover to unauthorized regions
    - DPDP Act violations (Section 16)
    - CLOUD Act exposure
    """

    def __init__(
        self,
        message: str,
        reason: str = "UNAUTHORIZED_REGION",
        operation: Optional[str] = None,
        current_region: Optional[str] = None,
        authorized_regions: Optional[List[str]] = None
    ):
        context = {
            'reason': reason,
            'operation': operation,
            'current_region': current_region,
            'authorized_regions': authorized_regions
        }

        super().__init__(
            message=message,
            error_code="SOVEREIGNTY_VIOLATION",
            severity="CRITICAL",
            context=context,
            notify_teams=['security', 'compliance', 'legal', 'cto']
        )


class RegionUnknownError(SovereignLegalError):
    """
    Raised when execution region cannot be determined.

    FAIL-SAFE behavior: If we cannot determine region, we DENY operation.
    This is the secure default - never assume we're in an authorized region.
    """

    def __init__(
        self,
        message: str = "Cannot determine execution region. Failing safe: Operation denied."
    ):
        super().__init__(
            message=message,
            error_code="REGION_UNKNOWN",
            severity="CRITICAL",
            context={'fail_safe': True},
            notify_teams=['security', 'ops']
        )


class CanonicalSerializationError(SovereignLegalError):
    """
    Raised when canonical serialization fails.

    Canonical serialization is required for deterministic idempotency.
    If serialization fails, we cannot guarantee idempotent behavior.

    Possible causes:
    - Unsupported data type
    - Circular reference
    - Non-serializable object
    """

    def __init__(
        self,
        message: str,
        data_type: Optional[str] = None,
        field: Optional[str] = None
    ):
        context = {
            'data_type': data_type,
            'problematic_field': field
        }

        super().__init__(
            message=message,
            error_code="CANONICAL_SERIALIZATION_FAILED",
            severity="HIGH",
            context=context,
            notify_teams=['engineering']
        )


class VaultIntegrityError(SovereignLegalError):
    """
    Raised when Legal Idempotency Vault integrity is compromised.

    This indicates:
    - Record tampering
    - Hash mismatch
    - Dual storage inconsistency
    """

    def __init__(
        self,
        message: str,
        idempotency_key: Optional[str] = None,
        expected_hash: Optional[str] = None,
        actual_hash: Optional[str] = None
    ):
        context = {
            'idempotency_key': idempotency_key,
            'expected_hash': expected_hash,
            'actual_hash': actual_hash
        }

        super().__init__(
            message=message,
            error_code="VAULT_INTEGRITY_ERROR",
            severity="CRITICAL",
            context=context,
            notify_teams=['security', 'compliance', 'legal']
        )


class KMSError(SovereignLegalError):
    """
    Raised when KMS/HSM operations fail.

    Without KMS, envelope encryption cannot function.
    System must halt until KMS is available.
    """

    def __init__(
        self,
        message: str,
        operation: Optional[str] = None,
        key_id: Optional[str] = None
    ):
        context = {
            'kms_operation': operation,
            'key_id': key_id
        }

        super().__init__(
            message=message,
            error_code="KMS_ERROR",
            severity="CRITICAL",
            context=context,
            notify_teams=['security', 'ops']
        )
