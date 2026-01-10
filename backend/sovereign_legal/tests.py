"""
Sovereign Legal Infrastructure Tests
=====================================

Comprehensive test suite for all 5 non-negotiable patterns.
ALL tests MUST pass before production deployment.

Run with: pytest backend/sovereign_legal/tests.py -v
"""

import os
import json
import pytest
import asyncio
from datetime import datetime
from decimal import Decimal
from unittest.mock import Mock, AsyncMock, patch
import unicodedata

# Import all modules
from .exceptions import (
    SovereignLegalError,
    IllegalStorageConfiguration,
    OperationForbidden,
    CryptographicPurposeViolation,
    SovereigntyViolation,
    RegionUnknownError,
)
from .storage_classification import (
    StorageClassification,
    DataClassification,
    StorageType,
)
from .canonical_serializer import (
    CanonicalSerializer,
    generate_idempotency_key,
    CanonicalTestSuite,
)
from .purpose_bound_encryption import (
    PurposeBoundEncryption,
    Purpose,
    PurposeBindingContext,
    DataClassificationLevel,
)
from .envelope_encryption import (
    EnvelopeEncryption,
    LocalKMSProvider,
    secure_zeroize,
)
from .residency_kill_switch import (
    ResidencyKillSwitch,
    requires_sovereignty,
    SovereigntyGuard,
)
from .audit import (
    SovereignAuditLogger,
    AuditEventType,
    AuditSeverity,
    audit,
)


# =============================================================================
# Pattern I: Infrastructure Semantic Split Tests
# =============================================================================

class TestStorageClassification:
    """Tests for Pattern I: Infrastructure Semantic Split."""

    def test_vault_required_for_evidentiary_data(self):
        """Legal records MUST go to vault."""
        with pytest.raises(IllegalStorageConfiguration):
            StorageClassification.validate_storage_choice(
                data_classification=DataClassification.EVIDENTIARY,
                storage_type=StorageType.VOLATILE
            )

    def test_vault_required_for_idempotency_data(self):
        """Idempotency records MUST go to vault."""
        with pytest.raises(IllegalStorageConfiguration):
            StorageClassification.validate_storage_choice(
                data_classification=DataClassification.IDEMPOTENCY,
                storage_type=StorageType.VOLATILE
            )

    def test_vault_allowed_for_evidentiary(self):
        """Vault storage is valid for legal data."""
        result = StorageClassification.validate_storage_choice(
            data_classification=DataClassification.EVIDENTIARY,
            storage_type=StorageType.VAULT
        )
        assert result is True

    def test_volatile_allowed_for_performance(self):
        """Volatile storage is valid for performance data."""
        result = StorageClassification.validate_storage_choice(
            data_classification=DataClassification.PERFORMANCE,
            storage_type=StorageType.VOLATILE
        )
        assert result is True

    def test_get_required_storage_legal(self):
        """Legal data requires vault storage."""
        storage = StorageClassification.get_required_storage(
            DataClassification.LEGAL_PROOF
        )
        assert storage == StorageType.VAULT

    def test_get_required_storage_performance(self):
        """Performance data can use volatile storage."""
        storage = StorageClassification.get_required_storage(
            DataClassification.PERFORMANCE
        )
        assert storage == StorageType.VOLATILE

    def test_storage_config_vault_legal_significance(self):
        """Vault config must have legal significance."""
        config = StorageClassification.get_storage_config(StorageType.VAULT)
        assert config['legal_significance'] is True
        assert config['court_discoverable'] is True
        assert config['deletion_allowed'] is False

    def test_storage_config_volatile_no_legal_significance(self):
        """Volatile config must NOT have legal significance."""
        config = StorageClassification.get_storage_config(StorageType.VOLATILE)
        assert config['legal_significance'] is False
        assert config['court_discoverable'] is False
        assert config['deletion_allowed'] is True


# =============================================================================
# Pattern II: Cryptographic Purpose Binding Tests
# =============================================================================

class TestPurposeBoundEncryption:
    """Tests for Pattern II: Cryptographic Purpose Binding."""

    def setup_method(self):
        """Setup test fixtures."""
        self.crypto = PurposeBoundEncryption()
        self.key = os.urandom(32)
        self.context = {
            'tenant_id': 'test_tenant',
            'classification': 'LEGAL_WORK_PRODUCT'
        }

    def test_encrypt_decrypt_same_purpose(self):
        """Encryption and decryption with same purpose succeeds."""
        plaintext = b"Legal opinion content"

        encrypted = self.crypto.encrypt_for_purpose(
            plaintext=plaintext,
            key=self.key,
            purpose=Purpose.LEGAL_OPINION,
            context=self.context
        )

        decrypted = self.crypto.decrypt_for_purpose(
            encrypted_blob=encrypted,
            key=self.key,
            requested_purpose=Purpose.LEGAL_OPINION,
            context=self.context
        )

        assert decrypted == plaintext

    def test_decrypt_wrong_purpose_fails(self):
        """Decryption with wrong purpose MUST fail (mathematical)."""
        plaintext = b"Legal opinion content"

        encrypted = self.crypto.encrypt_for_purpose(
            plaintext=plaintext,
            key=self.key,
            purpose=Purpose.LEGAL_OPINION,
            context=self.context
        )

        # Try to decrypt with different purpose
        with pytest.raises(CryptographicPurposeViolation):
            self.crypto.decrypt_for_purpose(
                encrypted_blob=encrypted,
                key=self.key,
                requested_purpose=Purpose.CLIENT_MANAGEMENT,  # Wrong purpose
                context=self.context
            )

    def test_decrypt_wrong_tenant_fails(self):
        """Decryption with wrong tenant MUST fail."""
        plaintext = b"Legal opinion content"

        encrypted = self.crypto.encrypt_for_purpose(
            plaintext=plaintext,
            key=self.key,
            purpose=Purpose.LEGAL_OPINION,
            context=self.context
        )

        # Try to decrypt with different tenant
        wrong_context = {
            'tenant_id': 'different_tenant',  # Wrong tenant
            'classification': 'LEGAL_WORK_PRODUCT'
        }

        with pytest.raises(CryptographicPurposeViolation):
            self.crypto.decrypt_for_purpose(
                encrypted_blob=encrypted,
                key=self.key,
                requested_purpose=Purpose.LEGAL_OPINION,
                context=wrong_context
            )

    def test_purpose_binding_is_cryptographic(self):
        """Verify purpose binding cannot be bypassed by code."""
        plaintext = b"Sensitive data"

        encrypted = self.crypto.encrypt_for_purpose(
            plaintext=plaintext,
            key=self.key,
            purpose=Purpose.CASE_ANALYSIS,
            context=self.context
        )

        # Even with correct key, wrong purpose = failure
        # This is MATHEMATICAL enforcement
        with pytest.raises(CryptographicPurposeViolation):
            self.crypto.decrypt_for_purpose(
                encrypted_blob=encrypted,
                key=self.key,
                requested_purpose=Purpose.LEGAL_DRAFT,
                context=self.context
            )

    def test_invalid_key_size_rejected(self):
        """Keys must be exactly 32 bytes."""
        with pytest.raises(ValueError):
            self.crypto.encrypt_for_purpose(
                plaintext=b"data",
                key=b"short_key",  # Wrong size
                purpose=Purpose.LEGAL_OPINION,
                context=self.context
            )


# =============================================================================
# Pattern III: Envelope Encryption Tests
# =============================================================================

class TestEnvelopeEncryption:
    """Tests for Pattern III: Envelope Encryption."""

    def setup_method(self):
        """Setup test fixtures."""
        # Use local KMS for testing
        self.kms = LocalKMSProvider()
        self.kms.add_master_key('test-key', os.urandom(32))
        self.encryption = EnvelopeEncryption(self.kms)

    def test_envelope_encrypt_decrypt(self):
        """Envelope encryption and decryption works."""
        plaintext = b"Sensitive legal document"
        context = {'tenant_id': 'T123', 'classification': 'PRIVILEGED'}

        envelope = self.encryption.encrypt_with_envelope(
            plaintext=plaintext,
            master_key_id='test-key',
            purpose=Purpose.LEGAL_OPINION,
            context=context
        )

        assert 'encrypted_data' in envelope
        assert 'encrypted_dek' in envelope
        assert envelope['purpose'] == 'legal_opinion'

        decrypted = self.encryption.decrypt_with_envelope(
            envelope=envelope,
            requested_purpose=Purpose.LEGAL_OPINION,
            context=context
        )

        assert decrypted == plaintext

    def test_envelope_purpose_binding(self):
        """Envelope respects purpose binding."""
        plaintext = b"Sensitive legal document"
        context = {'tenant_id': 'T123', 'classification': 'PRIVILEGED'}

        envelope = self.encryption.encrypt_with_envelope(
            plaintext=plaintext,
            master_key_id='test-key',
            purpose=Purpose.CASE_ANALYSIS,
            context=context
        )

        # Wrong purpose fails
        with pytest.raises(CryptographicPurposeViolation):
            self.encryption.decrypt_with_envelope(
                envelope=envelope,
                requested_purpose=Purpose.CLIENT_MANAGEMENT,
                context=context
            )

    def test_dek_never_persisted(self):
        """DEK should only exist in memory temporarily."""
        plaintext = b"Test data"
        context = {'tenant_id': 'T123'}

        envelope = self.encryption.encrypt_with_envelope(
            plaintext=plaintext,
            master_key_id='test-key',
            purpose=Purpose.LEGAL_OPINION,
            context=context
        )

        # Envelope should not contain plaintext DEK
        assert 'plaintext_dek' not in envelope


# =============================================================================
# Pattern IV: Canonicalization Tests
# =============================================================================

class TestCanonicalization:
    """Tests for Pattern IV: Canonicalization (Deterministic Truth)."""

    def test_dict_key_order_invariant(self):
        """Same logical dict = same hash regardless of key order."""
        obj1 = {"a": 1, "b": 2}
        obj2 = {"b": 2, "a": 1}

        hash1 = CanonicalSerializer.hash_canonical(obj1)
        hash2 = CanonicalSerializer.hash_canonical(obj2)

        assert hash1 == hash2

    def test_float_int_equivalence(self):
        """1.0 and 1 should produce same hash."""
        obj1 = {"value": 1}
        obj2 = {"value": 1.0}

        hash1 = CanonicalSerializer.hash_canonical(obj1)
        hash2 = CanonicalSerializer.hash_canonical(obj2)

        assert hash1 == hash2

    def test_decimal_normalization(self):
        """Decimal values should normalize correctly."""
        obj1 = {"value": Decimal("1")}
        obj2 = {"value": Decimal("1.0")}
        obj3 = {"value": 1}

        hash1 = CanonicalSerializer.hash_canonical(obj1)
        hash2 = CanonicalSerializer.hash_canonical(obj2)
        hash3 = CanonicalSerializer.hash_canonical(obj3)

        assert hash1 == hash2 == hash3

    def test_unicode_normalization(self):
        """Unicode NFC/NFD forms should produce same hash."""
        # Composed form
        obj1 = {"name": unicodedata.normalize('NFC', "café")}
        # Decomposed form
        obj2 = {"name": unicodedata.normalize('NFD', "café")}

        hash1 = CanonicalSerializer.hash_canonical(obj1)
        hash2 = CanonicalSerializer.hash_canonical(obj2)

        assert hash1 == hash2

    def test_nested_structure_ordering(self):
        """Nested structures should be canonicalized."""
        obj1 = {
            "outer": {"a": 1, "b": 2},
            "list": [1, 2, 3]
        }
        obj2 = {
            "list": [1, 2, 3],
            "outer": {"b": 2, "a": 1}
        }

        hash1 = CanonicalSerializer.hash_canonical(obj1)
        hash2 = CanonicalSerializer.hash_canonical(obj2)

        assert hash1 == hash2

    def test_list_order_preserved(self):
        """List order SHOULD affect hash (order matters)."""
        obj1 = {"items": [1, 2, 3]}
        obj2 = {"items": [3, 2, 1]}

        hash1 = CanonicalSerializer.hash_canonical(obj1)
        hash2 = CanonicalSerializer.hash_canonical(obj2)

        assert hash1 != hash2

    def test_deterministic_output(self):
        """Same input always produces same output."""
        obj = {"key": "value", "number": 42}

        hashes = [CanonicalSerializer.hash_canonical(obj) for _ in range(100)]

        assert len(set(hashes)) == 1

    def test_idempotency_key_generation(self):
        """Idempotency keys should be deterministic."""
        inputs = {"matter_id": "M123", "context": {"key": "value"}}

        key1 = generate_idempotency_key(
            task_type="generate_opinion",
            tenant_id="T456",
            inputs=inputs
        )

        key2 = generate_idempotency_key(
            task_type="generate_opinion",
            tenant_id="T456",
            inputs=inputs
        )

        assert key1 == key2

    def test_canonical_test_suite_passes(self):
        """All canonical test suite tests must pass."""
        suite = CanonicalTestSuite()
        suite.assert_all_pass()


# =============================================================================
# Pattern V: Residency Kill-Switch Tests
# =============================================================================

class TestResidencyKillSwitch:
    """Tests for Pattern V: Residency Kill-Switch."""

    def test_authorized_region_passes(self):
        """Operations in authorized region should pass."""
        with patch.dict(os.environ, {'AWS_REGION': 'ap-south-1'}):
            # Should not raise
            ResidencyKillSwitch.enforce_or_die(
                operation_name="test_operation",
                country_code='IN'
            )

    def test_unauthorized_region_triggers_kill_switch(self):
        """Operations in unauthorized region MUST trigger kill-switch."""
        with patch.dict(os.environ, {'AWS_REGION': 'us-east-1'}):
            with pytest.raises(SovereigntyViolation) as exc_info:
                ResidencyKillSwitch.enforce_or_die(
                    operation_name="test_operation",
                    country_code='IN'
                )

            assert "KILL-SWITCH ACTIVATED" in str(exc_info.value)
            assert "us-east-1" in str(exc_info.value)

    def test_unknown_region_fails_safe(self):
        """Unknown region should fail safe (deny by default)."""
        with patch.dict(os.environ, {}, clear=True):
            # Remove all region environment variables
            for key in ['AWS_REGION', 'AWS_DEFAULT_REGION', 'CLOUD_REGION', 'REGION']:
                os.environ.pop(key, None)

            with pytest.raises(RegionUnknownError):
                ResidencyKillSwitch.enforce_or_die(
                    operation_name="test_operation",
                    country_code='IN'
                )

    def test_decorator_enforces_sovereignty(self):
        """@requires_sovereignty decorator must enforce check."""
        @requires_sovereignty("TEST_OP", country='IN')
        def protected_function():
            return "executed"

        with patch.dict(os.environ, {'AWS_REGION': 'ap-south-1'}):
            result = protected_function()
            assert result == "executed"

        with patch.dict(os.environ, {'AWS_REGION': 'us-west-2'}):
            with pytest.raises(SovereigntyViolation):
                protected_function()

    def test_check_without_enforcement(self):
        """Non-enforcement check for monitoring."""
        with patch.dict(os.environ, {'AWS_REGION': 'ap-south-1'}):
            result = ResidencyKillSwitch.check_region_without_enforcement('IN')
            assert result['authorized'] is True
            assert result['current_region'] == 'ap-south-1'

        with patch.dict(os.environ, {'AWS_REGION': 'us-east-1'}):
            result = ResidencyKillSwitch.check_region_without_enforcement('IN')
            assert result['authorized'] is False


# =============================================================================
# Audit Tests
# =============================================================================

class TestAuditLogger:
    """Tests for audit logging."""

    def test_hash_chain_integrity(self):
        """Audit records should have hash chain integrity."""
        logger = SovereignAuditLogger()

        records = []
        for i in range(5):
            record = logger.log_evidentiary(
                event=AuditEventType.VAULT_WRITE,
                message=f"Test record {i}",
                context={'index': i}
            )
            records.append(record)

        # Verify chain integrity
        assert logger.verify_chain_integrity(records) is True

    def test_tampered_record_detected(self):
        """Tampered records should be detected."""
        logger = SovereignAuditLogger()

        records = []
        for i in range(3):
            record = logger.log_evidentiary(
                event=AuditEventType.VAULT_WRITE,
                message=f"Test record {i}"
            )
            records.append(record)

        # Tamper with a record
        records[1]['message'] = "Tampered message"

        # Should detect tampering
        assert logger.verify_chain_integrity(records) is False


# =============================================================================
# Integration Tests
# =============================================================================

class TestIntegration:
    """Integration tests combining multiple patterns."""

    def test_full_legal_workflow(self):
        """Test complete legal workflow with all patterns."""
        with patch.dict(os.environ, {'AWS_REGION': 'ap-south-1'}):
            # Pattern 5: Sovereignty check passes
            ResidencyKillSwitch.enforce_or_die("INTEGRATION_TEST", 'IN')

            # Pattern 4: Generate canonical idempotency key
            inputs = {"matter_id": "M123", "context": {"key": "value"}}
            idempotency_key = generate_idempotency_key(
                task_type="test",
                tenant_id="T456",
                inputs=inputs
            )
            assert idempotency_key.startswith("idempotent:")

            # Pattern 1: Validate storage classification
            StorageClassification.validate_storage_choice(
                DataClassification.LEGAL_PROOF,
                StorageType.VAULT
            )

            # Pattern 2 & 3: Encrypt with envelope and purpose
            kms = LocalKMSProvider()
            kms.add_master_key('test-key', os.urandom(32))
            encryption = EnvelopeEncryption(kms)

            plaintext = b"Legal document content"
            context = {'tenant_id': 'T456', 'classification': 'PRIVILEGED'}

            envelope = encryption.encrypt_with_envelope(
                plaintext=plaintext,
                master_key_id='test-key',
                purpose=Purpose.LEGAL_OPINION,
                context=context
            )

            # Verify decryption with correct purpose
            decrypted = encryption.decrypt_with_envelope(
                envelope=envelope,
                requested_purpose=Purpose.LEGAL_OPINION,
                context=context
            )

            assert decrypted == plaintext


# =============================================================================
# Run Tests
# =============================================================================

if __name__ == '__main__':
    pytest.main([__file__, '-v'])
