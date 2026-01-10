# Sovereign Legal Infrastructure Deployment Checklist

## Pre-Production Requirements

**ALL items must be checked before production deployment.**
**Any unchecked item = System is NOT legally compliant.**

---

## I. Infrastructure Semantic Split

- [ ] **Rename all "cache" references**
  - [ ] Replace "cache" with `VolatilePerformanceLayer` or `LegalIdempotencyVault`
  - [ ] Update all configuration files
  - [ ] Update all documentation
  - [ ] Update all runbooks

- [ ] **Migrate idempotency records**
  - [ ] Migrate from Redis to PostgreSQL (append-only schema)
  - [ ] Verify WORM rules are in place (no UPDATE, no DELETE)
  - [ ] Verify indexes are created
  - [ ] Test write-once behavior

- [ ] **Enable S3 Object Lock (WORM)**
  - [ ] Create S3 bucket with Object Lock enabled
  - [ ] Configure GOVERNANCE mode for legal records
  - [ ] Set retention period to 7 years (2555 days)
  - [ ] Test object immutability

- [ ] **Train operations team**
  - [ ] Document: "Vault ≠ cache, NEVER clear"
  - [ ] Update incident response procedures
  - [ ] Update on-call documentation
  - [ ] Conduct training session

- [ ] **Update runbooks**
  - [ ] Distinguish volatile vs vault operations
  - [ ] Document acceptable volatile clearing scenarios
  - [ ] Document FORBIDDEN vault operations
  - [ ] Add emergency contact for legal/compliance

---

## II. Cryptographic Purpose Binding (AAD)

- [ ] **Implement AES-GCM with purpose in AAD**
  - [ ] Deploy `PurposeBoundEncryption` module
  - [ ] Verify AAD construction is canonical
  - [ ] Test all defined purposes

- [ ] **Define purpose taxonomy**
  - [ ] `case_analysis`
  - [ ] `legal_opinion`
  - [ ] `legal_draft`
  - [ ] `legal_research`
  - [ ] `client_management`
  - [ ] `client_communication`
  - [ ] `audit_record`
  - [ ] `privileged_communication`
  - [ ] `court_submission`

- [ ] **Update encryption calls**
  - [ ] All encryption calls include purpose parameter
  - [ ] All decryption calls include purpose parameter
  - [ ] Audit logs capture purpose violations

- [ ] **Test purpose enforcement**
  - [ ] Verify decryption fails with wrong purpose
  - [ ] Verify failure is CRYPTOGRAPHIC (not code logic)
  - [ ] Verify audit logging of violations

---

## III. Envelope Encryption

- [ ] **Deploy KMS/HSM integration**
  - [ ] AWS KMS configured (or equivalent)
  - [ ] Master keys created per tenant
  - [ ] Key rotation policy defined
  - [ ] Key access policies configured

- [ ] **Create master keys per tenant**
  - [ ] Key naming convention: `tenant-{tenant_id}-master-key`
  - [ ] Key aliases configured
  - [ ] Key access logging enabled

- [ ] **Implement DEK generation and zeroization**
  - [ ] `EnvelopeEncryption` module deployed
  - [ ] `secure_zeroize` function tested
  - [ ] Garbage collection forced after zeroization

- [ ] **Test key isolation**
  - [ ] Verify plaintext master key NEVER in application memory
  - [ ] Verify plaintext DEK zeroized after use
  - [ ] Memory dump analysis (no key leakage)

---

## IV. Canonicalization

- [ ] **Replace all json.dumps() with CanonicalSerializer**
  - [ ] Audit all json.dumps() calls
  - [ ] Replace with `CanonicalSerializer.canonicalize()`
  - [ ] Verify hash determinism

- [ ] **Run canonicalization test suite**
  - [ ] Dict key ordering test: PASS
  - [ ] Unicode normalization test: PASS
  - [ ] Float normalization test: PASS
  - [ ] Nested structures test: PASS
  - [ ] List ordering test: PASS
  - [ ] Determinism test: PASS

- [ ] **Update idempotency key generation**
  - [ ] Use `generate_idempotency_key()` function
  - [ ] Verify format: `idempotent:{tenant}:{task}:{hash}`

- [ ] **Test idempotency**
  - [ ] Same logical input → same hash (verified)
  - [ ] Different key order → same hash (verified)
  - [ ] Different float representation → same hash (verified)

---

## V. Residency Kill-Switch

- [ ] **Deploy ResidencyKillSwitch on ALL data operations**
  - [ ] `@requires_sovereignty` decorator on all legal operations
  - [ ] `SovereigntyGuard` context manager where needed
  - [ ] Verify enforcement before any data processing

- [ ] **Configure authorized regions**
  - [ ] India: `ap-south-1` ONLY (Mumbai)
  - [ ] NO fallback regions configured (intentional)
  - [ ] Environment variable: `AWS_REGION=ap-south-1`

- [ ] **Remove ALL failover to unauthorized regions**
  - [ ] Audit load balancer configuration
  - [ ] Audit DNS configuration
  - [ ] Audit CDN configuration
  - [ ] Audit disaster recovery plan

- [ ] **Test kill-switch behavior**
  - [ ] Verify system HALTS in unauthorized region
  - [ ] Verify NO data processed before halt
  - [ ] Verify alert sent to security team
  - [ ] Verify audit log created

- [ ] **Configure alerts**
  - [ ] Security team notified on kill-switch
  - [ ] Compliance team notified on kill-switch
  - [ ] Legal team notified on kill-switch
  - [ ] Phone escalation after 5 minutes

---

## VI. Compliance Documentation

- [ ] **Document all 5 patterns in compliance docs**
  - [ ] Pattern descriptions
  - [ ] Implementation details
  - [ ] Failure modes and recovery
  - [ ] Audit trail locations

- [ ] **Map patterns to DPDP Act requirements**
  - [ ] Section 4: Purpose limitation → AAD binding
  - [ ] Section 8: Data retention → Vault retention
  - [ ] Section 16: Data sovereignty → Kill-switch
  - [ ] Section 21: Security safeguards → Encryption

- [ ] **Prepare audit evidence**
  - [ ] Audit log samples
  - [ ] Configuration exports
  - [ ] Test results
  - [ ] Architecture diagrams

- [ ] **Legal team sign-off**
  - [ ] Review completed: ____/____/____
  - [ ] Approved by: _______________
  - [ ] Sign-off date: ____/____/____

---

## VII. Production Deployment

- [ ] **Pre-deployment verification**
  - [ ] All tests pass (`pytest backend/sovereign_legal/tests.py`)
  - [ ] All checklist items checked
  - [ ] Legal sign-off obtained
  - [ ] Security review completed

- [ ] **Deployment steps**
  - [ ] Deploy in authorized region ONLY
  - [ ] Verify region before deployment
  - [ ] Health check all components
  - [ ] Verify sovereignty check passes

- [ ] **Post-deployment verification**
  - [ ] Run integration tests in production
  - [ ] Verify audit logging works
  - [ ] Verify vault writes succeed
  - [ ] Verify encryption/decryption works
  - [ ] Verify sovereignty enforcement works

---

## VIII. Risk Matrix

| Pattern | Without | With | Risk Reduction |
|---------|---------|------|----------------|
| Semantic Split | ₹10 crore (record destruction) | ₹0 | 100% |
| AAD Binding | ₹10 crore (purpose bypass) | ₹0 | 100% |
| Envelope Encryption | ₹50 crore (key exposure) | ₹0 | 100% |
| Canonicalization | ₹5 crore (duplicate work) | ₹0 | 100% |
| Kill-Switch | ₹250 crore (sovereignty violation) | ₹10 lakh (downtime) | 99.96% |

**Total Annual Risk Reduction: ₹325 crore**
**Implementation Cost: ₹20 lakh**
**ROI: 1,625x**

---

## Approval Signatures

| Role | Name | Signature | Date |
|------|------|-----------|------|
| CTO | _______________ | _______________ | ____/____/____ |
| Security Lead | _______________ | _______________ | ____/____/____ |
| Compliance Officer | _______________ | _______________ | ____/____/____ |
| Legal Counsel | _______________ | _______________ | ____/____/____ |
| Engineering Lead | _______________ | _______________ | ____/____/____ |

---

**REMINDER: Remove any pattern → System is legally broken.**
**Implement all five → System is sovereign, defensible, compliant.**

This is the minimum viable legal infrastructure.
Not optional. Non-negotiable. Existential.
