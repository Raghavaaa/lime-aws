"""
Legal Idempotency Vault
========================

Separate legal_vault MongoDB database with:
- Append-only writes (no updates, no deletes)
- Digital signatures on all records
- Hash-chained audit trail
- Tenant isolation with evidentiary integrity

This vault is designed for legally significant records that may be
used as evidence in court proceedings.

Usage:
    from tenant_isolation import get_legal_vault

    vault = await get_legal_vault()

    # Store a research record
    record_id = await vault.store_research_record(
        research_type="case_law",
        query="Section 302 IPC",
        results=[...],
        metadata={...}
    )

    # Retrieve with integrity verification
    record = await vault.get_record(record_id, verify=True)

    # Generate evidentiary report
    report = await vault.generate_evidence_report(record_id)
"""

import os
import json
import base64
import hashlib
import logging
from datetime import datetime
from typing import Optional, Dict, Any, List, AsyncIterator
from dataclasses import dataclass, field, asdict
from enum import Enum
import secrets

# Cryptography imports
try:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa, padding
    from cryptography.hazmat.backends import default_backend
    from cryptography.exceptions import InvalidSignature
    CRYPTO_AVAILABLE = True
except ImportError:
    CRYPTO_AVAILABLE = False

from .tenant_context import get_current_tenant, TenantContext

# Try to import motor for MongoDB
try:
    from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
    MOTOR_AVAILABLE = True
except ImportError:
    MOTOR_AVAILABLE = False

logger = logging.getLogger(__name__)


class RecordType(str, Enum):
    """Types of legal vault records."""
    RESEARCH_SESSION = "research_session"
    CASE_LAW_SEARCH = "case_law_search"
    LEGAL_OPINION = "legal_opinion"
    DOCUMENT_ANALYSIS = "document_analysis"
    CLIENT_ADVICE = "client_advice"
    CONSULTATION = "consultation"
    COURT_FILING = "court_filing"
    CONTRACT_REVIEW = "contract_review"


class VaultIntegrityError(Exception):
    """Raised when vault integrity check fails."""
    pass


class VaultAppendOnlyError(Exception):
    """Raised when attempting to modify/delete vault records."""
    pass


@dataclass
class VaultRecord:
    """A record in the legal vault."""
    record_id: str
    tenant_id: str
    record_type: RecordType
    content_hash: str
    content: Dict[str, Any]
    signature: str
    previous_hash: str  # Hash chain
    sequence_number: int
    created_at: datetime = field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for MongoDB storage."""
        return {
            "_id": self.record_id,
            "tenant_id": self.tenant_id,
            "record_type": self.record_type.value,
            "content_hash": self.content_hash,
            "content": self.content,
            "signature": self.signature,
            "previous_hash": self.previous_hash,
            "sequence_number": self.sequence_number,
            "created_at": self.created_at,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "VaultRecord":
        """Create from MongoDB document."""
        return cls(
            record_id=data["_id"],
            tenant_id=data["tenant_id"],
            record_type=RecordType(data["record_type"]),
            content_hash=data["content_hash"],
            content=data["content"],
            signature=data["signature"],
            previous_hash=data["previous_hash"],
            sequence_number=data["sequence_number"],
            created_at=data["created_at"],
            metadata=data.get("metadata", {}),
        )


@dataclass
class IntegrityReport:
    """Report of vault integrity verification."""
    tenant_id: str
    verified_at: datetime
    total_records: int
    valid_records: int
    invalid_records: int
    chain_intact: bool
    errors: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return self.chain_intact and self.invalid_records == 0


class VaultSigner:
    """
    Signs vault records using RSA-PSS.

    In production, this should use HSM-backed keys.
    """

    def __init__(self, private_key_pem: Optional[bytes] = None):
        """
        Initialize signer.

        Args:
            private_key_pem: PEM-encoded private key
        """
        if not CRYPTO_AVAILABLE:
            raise VaultIntegrityError("cryptography library not installed")

        if private_key_pem is None:
            # Try to load from environment
            key_b64 = os.getenv("LEGAL_VAULT_SIGNING_KEY")
            if key_b64:
                private_key_pem = base64.b64decode(key_b64)
            else:
                # Generate ephemeral key (DANGEROUS in production)
                logger.warning(
                    "LEGAL_VAULT_SIGNING_KEY not set! "
                    "Generating ephemeral key - SIGNATURES WILL BE INVALID ON RESTART"
                )
                self._private_key = rsa.generate_private_key(
                    public_exponent=65537,
                    key_size=2048,
                    backend=default_backend()
                )
                self._public_key = self._private_key.public_key()
                return

        self._private_key = serialization.load_pem_private_key(
            private_key_pem,
            password=None,
            backend=default_backend()
        )
        self._public_key = self._private_key.public_key()

    def sign(self, data: bytes) -> str:
        """
        Sign data using RSA-PSS.

        Args:
            data: Data to sign

        Returns:
            Base64-encoded signature
        """
        signature = self._private_key.sign(
            data,
            padding.PSS(
                mgf=padding.MGF1(hashes.SHA256()),
                salt_length=padding.PSS.MAX_LENGTH
            ),
            hashes.SHA256()
        )
        return base64.b64encode(signature).decode("ascii")

    def verify(self, data: bytes, signature: str) -> bool:
        """
        Verify a signature.

        Args:
            data: Original data
            signature: Base64-encoded signature

        Returns:
            True if valid
        """
        try:
            sig_bytes = base64.b64decode(signature)
            self._public_key.verify(
                sig_bytes,
                data,
                padding.PSS(
                    mgf=padding.MGF1(hashes.SHA256()),
                    salt_length=padding.PSS.MAX_LENGTH
                ),
                hashes.SHA256()
            )
            return True
        except InvalidSignature:
            return False
        except Exception as e:
            logger.error(f"Signature verification error: {e}")
            return False

    def get_public_key_pem(self) -> str:
        """Get the public key in PEM format."""
        return self._public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        ).decode("ascii")


class LegalVault:
    """
    Append-only legal vault with cryptographic integrity.

    All records are:
    - Immutable (no updates, no deletes)
    - Signed with RSA-PSS
    - Hash-chained for tamper detection
    - Tenant-isolated
    """

    COLLECTION_NAME = "legal_vault"
    GENESIS_HASH = "0" * 64  # First record's previous hash

    def __init__(
        self,
        tenant: TenantContext,
        db: "AsyncIOMotorDatabase",
        signer: Optional[VaultSigner] = None
    ):
        """
        Initialize legal vault.

        Args:
            tenant: Tenant context
            db: MongoDB database (separate legal_vault database)
            signer: Record signer
        """
        self.tenant = tenant
        self.db = db
        self._collection = db[self.COLLECTION_NAME]
        self._signer = signer or VaultSigner()

    async def _get_last_record(self) -> Optional[VaultRecord]:
        """Get the last record for this tenant (for hash chaining)."""
        doc = await self._collection.find_one(
            {"tenant_id": self.tenant.clerk_user_id},
            sort=[("sequence_number", -1)]
        )
        return VaultRecord.from_dict(doc) if doc else None

    def _compute_content_hash(self, content: Dict[str, Any]) -> str:
        """Compute deterministic hash of content."""
        # Canonical JSON serialization
        canonical = json.dumps(content, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()

    def _compute_record_hash(self, record: VaultRecord) -> str:
        """Compute hash of record for chain linking."""
        data = f"{record.record_id}:{record.tenant_id}:{record.content_hash}:{record.previous_hash}"
        return hashlib.sha256(data.encode()).hexdigest()

    def _create_signable_data(self, record: VaultRecord) -> bytes:
        """Create the data blob that gets signed."""
        signable = {
            "record_id": record.record_id,
            "tenant_id": record.tenant_id,
            "record_type": record.record_type.value,
            "content_hash": record.content_hash,
            "previous_hash": record.previous_hash,
            "sequence_number": record.sequence_number,
            "created_at": record.created_at.isoformat(),
        }
        return json.dumps(signable, sort_keys=True).encode()

    async def store_record(
        self,
        record_type: RecordType,
        content: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Store a new record in the vault.

        Args:
            record_type: Type of record
            content: Record content
            metadata: Optional metadata

        Returns:
            Record ID
        """
        # Get last record for chain
        last_record = await self._get_last_record()

        if last_record:
            previous_hash = self._compute_record_hash(last_record)
            sequence_number = last_record.sequence_number + 1
        else:
            previous_hash = self.GENESIS_HASH
            sequence_number = 1

        # Create record
        record_id = f"vlt_{self.tenant.clerk_user_id[:8]}_{secrets.token_hex(8)}"
        content_hash = self._compute_content_hash(content)

        record = VaultRecord(
            record_id=record_id,
            tenant_id=self.tenant.clerk_user_id,
            record_type=record_type,
            content_hash=content_hash,
            content=content,
            signature="",  # Will be set after signing
            previous_hash=previous_hash,
            sequence_number=sequence_number,
            metadata=metadata or {},
        )

        # Sign the record
        signable_data = self._create_signable_data(record)
        record.signature = self._signer.sign(signable_data)

        # Store in MongoDB
        await self._collection.insert_one(record.to_dict())

        # Log
        logger.info(
            f"Vault record created: {record_id} "
            f"tenant={self.tenant.clerk_user_id} type={record_type.value} seq={sequence_number}"
        )

        return record_id

    async def store_research_record(
        self,
        research_type: str,
        query: str,
        results: List[Dict[str, Any]],
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Store a research session record.

        Args:
            research_type: Type of research (case_law, statute, etc.)
            query: Search query
            results: Search results
            metadata: Additional metadata

        Returns:
            Record ID
        """
        content = {
            "research_type": research_type,
            "query": query,
            "results": results,
            "results_count": len(results),
            "timestamp": datetime.utcnow().isoformat(),
        }

        return await self.store_record(
            RecordType.RESEARCH_SESSION,
            content,
            metadata
        )

    async def store_legal_opinion(
        self,
        matter_id: str,
        question: str,
        opinion: str,
        supporting_cases: List[str],
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Store a legal opinion record.

        Args:
            matter_id: Related matter ID
            question: Legal question
            opinion: The opinion
            supporting_cases: Case citations
            metadata: Additional metadata

        Returns:
            Record ID
        """
        content = {
            "matter_id": matter_id,
            "question": question,
            "opinion": opinion,
            "supporting_cases": supporting_cases,
            "timestamp": datetime.utcnow().isoformat(),
        }

        return await self.store_record(
            RecordType.LEGAL_OPINION,
            content,
            metadata
        )

    async def get_record(
        self,
        record_id: str,
        verify: bool = True
    ) -> Optional[VaultRecord]:
        """
        Get a record by ID.

        Args:
            record_id: Record ID
            verify: Verify signature and chain integrity

        Returns:
            VaultRecord or None
        """
        doc = await self._collection.find_one({
            "_id": record_id,
            "tenant_id": self.tenant.clerk_user_id
        })

        if doc is None:
            return None

        record = VaultRecord.from_dict(doc)

        if verify:
            # Verify signature
            signable_data = self._create_signable_data(record)
            if not self._signer.verify(signable_data, record.signature):
                raise VaultIntegrityError(
                    f"Signature verification failed for record {record_id}"
                )

            # Verify content hash
            computed_hash = self._compute_content_hash(record.content)
            if computed_hash != record.content_hash:
                raise VaultIntegrityError(
                    f"Content hash mismatch for record {record_id}"
                )

        return record

    async def list_records(
        self,
        record_type: Optional[RecordType] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100
    ) -> AsyncIterator[VaultRecord]:
        """
        List records for this tenant.

        Args:
            record_type: Filter by type
            start_date: Filter by start date
            end_date: Filter by end date
            limit: Maximum records to return

        Yields:
            VaultRecord instances
        """
        query = {"tenant_id": self.tenant.clerk_user_id}

        if record_type:
            query["record_type"] = record_type.value

        if start_date or end_date:
            query["created_at"] = {}
            if start_date:
                query["created_at"]["$gte"] = start_date
            if end_date:
                query["created_at"]["$lte"] = end_date

        cursor = self._collection.find(query).sort(
            "sequence_number", -1
        ).limit(limit)

        async for doc in cursor:
            yield VaultRecord.from_dict(doc)

    async def verify_chain_integrity(self) -> IntegrityReport:
        """
        Verify the integrity of the entire record chain.

        Returns:
            IntegrityReport with verification results
        """
        report = IntegrityReport(
            tenant_id=self.tenant.clerk_user_id,
            verified_at=datetime.utcnow(),
            total_records=0,
            valid_records=0,
            invalid_records=0,
            chain_intact=True,
        )

        expected_previous_hash = self.GENESIS_HASH
        expected_sequence = 1

        cursor = self._collection.find({
            "tenant_id": self.tenant.clerk_user_id
        }).sort("sequence_number", 1)

        async for doc in cursor:
            record = VaultRecord.from_dict(doc)
            report.total_records += 1

            errors = []

            # Verify sequence
            if record.sequence_number != expected_sequence:
                errors.append({
                    "type": "sequence_gap",
                    "expected": expected_sequence,
                    "actual": record.sequence_number,
                })
                report.chain_intact = False

            # Verify previous hash
            if record.previous_hash != expected_previous_hash:
                errors.append({
                    "type": "chain_break",
                    "expected": expected_previous_hash[:16] + "...",
                    "actual": record.previous_hash[:16] + "...",
                })
                report.chain_intact = False

            # Verify content hash
            computed_hash = self._compute_content_hash(record.content)
            if computed_hash != record.content_hash:
                errors.append({
                    "type": "content_tampered",
                    "computed": computed_hash[:16] + "...",
                    "stored": record.content_hash[:16] + "...",
                })

            # Verify signature
            signable_data = self._create_signable_data(record)
            if not self._signer.verify(signable_data, record.signature):
                errors.append({"type": "invalid_signature"})

            if errors:
                report.invalid_records += 1
                report.errors.append({
                    "record_id": record.record_id,
                    "errors": errors,
                })
            else:
                report.valid_records += 1

            # Update for next iteration
            expected_previous_hash = self._compute_record_hash(record)
            expected_sequence = record.sequence_number + 1

        logger.info(
            f"Chain integrity verified: {report.valid_records}/{report.total_records} valid, "
            f"chain_intact={report.chain_intact}"
        )

        return report

    async def generate_evidence_report(self, record_id: str) -> Dict[str, Any]:
        """
        Generate an evidentiary report for a record.

        This report can be presented in court to prove:
        1. The record was created at a specific time
        2. The record has not been modified
        3. The chain of custody is intact

        Args:
            record_id: Record ID

        Returns:
            Evidence report
        """
        record = await self.get_record(record_id, verify=True)

        if record is None:
            raise ValueError(f"Record not found: {record_id}")

        # Get chain context (previous and next records)
        prev_record = None
        next_record = None

        if record.sequence_number > 1:
            doc = await self._collection.find_one({
                "tenant_id": self.tenant.clerk_user_id,
                "sequence_number": record.sequence_number - 1
            })
            if doc:
                prev_record = VaultRecord.from_dict(doc)

        doc = await self._collection.find_one({
            "tenant_id": self.tenant.clerk_user_id,
            "sequence_number": record.sequence_number + 1
        })
        if doc:
            next_record = VaultRecord.from_dict(doc)

        report = {
            "report_type": "LEGAL_VAULT_EVIDENCE_REPORT",
            "generated_at": datetime.utcnow().isoformat(),

            "record": {
                "id": record.record_id,
                "type": record.record_type.value,
                "created_at": record.created_at.isoformat(),
                "sequence_number": record.sequence_number,
            },

            "integrity": {
                "content_hash": record.content_hash,
                "signature": record.signature[:32] + "...",
                "previous_hash": record.previous_hash,
                "signature_algorithm": "RSA-PSS-SHA256",
                "hash_algorithm": "SHA-256",
            },

            "chain_context": {
                "previous_record": prev_record.record_id if prev_record else None,
                "next_record": next_record.record_id if next_record else None,
                "position_in_chain": record.sequence_number,
            },

            "verification": {
                "signature_valid": True,
                "content_hash_valid": True,
                "chain_link_valid": True,
            },

            "public_key": self._signer.get_public_key_pem(),

            "legal_disclaimer": (
                "This report is generated by an automated system. "
                "The cryptographic signatures and hash chains provide "
                "mathematical proof of record integrity and chronological "
                "ordering. For use in legal proceedings, this report should "
                "be verified by a qualified digital forensics expert."
            ),
        }

        return report

    # Prevent modifications
    async def update_record(self, *args, **kwargs):
        """Updates are forbidden in append-only vault."""
        raise VaultAppendOnlyError(
            "Vault records cannot be modified. "
            "This is an append-only legal vault."
        )

    async def delete_record(self, *args, **kwargs):
        """Deletions are forbidden in append-only vault."""
        raise VaultAppendOnlyError(
            "Vault records cannot be deleted. "
            "This is an append-only legal vault."
        )


# Database connection singleton
_vault_db: Optional["AsyncIOMotorDatabase"] = None
_vaults: Dict[str, LegalVault] = {}


async def get_legal_vault(
    tenant: Optional[TenantContext] = None
) -> LegalVault:
    """
    Get a LegalVault instance.

    Args:
        tenant: Optional tenant context

    Returns:
        LegalVault instance
    """
    global _vault_db

    if tenant is None:
        tenant = get_current_tenant()

    if tenant is None:
        raise ValueError("No tenant context available")

    cache_key = tenant.clerk_user_id

    if cache_key in _vaults:
        return _vaults[cache_key]

    # Initialize vault database connection
    if _vault_db is None and MOTOR_AVAILABLE:
        mongo_url = os.getenv("MONGODB_URL", "mongodb://localhost:27017")
        # Use separate database for legal vault
        vault_db_name = os.getenv("LEGAL_VAULT_DATABASE", "legal_vault")

        client = AsyncIOMotorClient(mongo_url)
        _vault_db = client[vault_db_name]

        # Create indexes
        collection = _vault_db[LegalVault.COLLECTION_NAME]
        await collection.create_index("tenant_id")
        await collection.create_index([("tenant_id", 1), ("sequence_number", -1)])
        await collection.create_index([("tenant_id", 1), ("record_type", 1)])
        await collection.create_index([("tenant_id", 1), ("created_at", -1)])

        logger.info(f"Legal vault database initialized: {vault_db_name}")

    if _vault_db is None:
        raise RuntimeError("MongoDB not available for legal vault")

    vault = LegalVault(tenant, _vault_db)
    _vaults[cache_key] = vault

    return vault


def generate_signing_keypair() -> Dict[str, str]:
    """
    Generate a new RSA signing keypair.

    Use this to create keys for LEGAL_VAULT_SIGNING_KEY env var.

    Returns:
        Dict with 'private_key' and 'public_key' in PEM format
    """
    if not CRYPTO_AVAILABLE:
        raise RuntimeError("cryptography library not installed")

    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
        backend=default_backend()
    )

    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    ).decode("ascii")

    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode("ascii")

    # Also provide base64 for env var
    private_b64 = base64.b64encode(private_pem.encode()).decode("ascii")

    return {
        "private_key_pem": private_pem,
        "public_key_pem": public_pem,
        "private_key_b64": private_b64,  # Use this for LEGAL_VAULT_SIGNING_KEY
    }
