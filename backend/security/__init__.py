"""
Security Module
===============

- Encrypted secrets storage (AES-256-GCM)
- AWS KMS integration (optional)
- Secret rotation support
"""

from .secrets_manager import (
    SecretsManager,
    SecretVault,
    SecretType,
    EncryptedSecret,
    get_secrets_manager,
    get_secret_vault,
)

__all__ = [
    "SecretsManager",
    "SecretVault",
    "SecretType",
    "EncryptedSecret",
    "get_secrets_manager",
    "get_secret_vault",
]
