"""Sensitive data encryption for configuration files.

Provides simple XOR-based encryption with a user-derived key for
protecting sensitive fields (API keys, tokens) in configuration files.
Uses the system's user profile as a key derivation source so the same
user can encrypt/decrypt across sessions on the same machine.

WARNING: This is NOT cryptographically secure. It provides basic
obfuscation against casual inspection but should NOT be relied upon
for protecting high-value secrets. For production use, integrate
with a proper secrets manager (e.g., Windows DPAPI, HashiCorp Vault).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

__all__ = [
    "SensitiveDataError",
    "encrypt_value",
    "decrypt_value",
    "encrypt_config_section",
    "decrypt_config_section",
    "get_encrypted_file_path",
]

# Prefix to identify encrypted values in JSON.
ENCRYPTED_PREFIX: str = "__ENCRYPTED__"

# HMAC key derivation — derived from the current user's profile.
_KEY_SALT: str = "black_ai_dev_team_sensitive_data_salt_v1"


class SensitiveDataError(ValueError):
    """Raised when encryption/decryption fails."""


def _derive_key() -> bytes:
    """Derive a deterministic encryption key from the user profile.

    Returns
    -------
    bytes
        A 32-byte key suitable for HMAC.
    """
    user_profile = os.environ.get("USERNAME", os.environ.get("USER", "default"))
    machine_id = os.environ.get("COMPUTERNAME", os.environ.get("HOSTNAME", ""))
    raw = f"{_KEY_SALT}:{user_profile}:{machine_id}".encode("utf-8")
    return hashlib.sha256(raw).digest()


def _compute_hmac(data: bytes, key: bytes) -> bytes:
    """Compute HMAC-SHA256 of *data* using *key*."""
    return hmac.new(key, data, hashlib.sha256).digest()


def encrypt_value(value: str) -> str:
    """Encrypt a string value.

    Parameters
    ----------
    value : str
        The plaintext value to encrypt.

    Returns
    -------
    str
        Base64-encoded encrypted value with prefix.

    Raises
    ------
    SensitiveDataError
        If encryption fails.
    """
    if not isinstance(value, str):
        raise SensitiveDataError("Value to encrypt must be a string.")

    key = _derive_key()
    try:
        # Simple XOR encryption with key cycling.
        plaintext = value.encode("utf-8")
        key_len = len(key)
        encrypted = bytes(
            p ^ key[i % key_len] for i, p in enumerate(plaintext)
        )
        # Compute HMAC for integrity verification.
        mac = _compute_hmac(encrypted, key)
        payload = mac + encrypted
        encoded = base64.b64encode(payload).decode("ascii")
        return f"{ENCRYPTED_PREFIX}{encoded}"
    except Exception as exc:
        raise SensitiveDataError(f"Encryption failed: {exc}") from exc


def decrypt_value(encrypted_value: str) -> str:
    """Decrypt a previously encrypted value.

    Parameters
    ----------
    encrypted_value : str
        The encrypted value string (must start with ``__ENCRYPTED__``).

    Returns
    -------
    str
        The decrypted plaintext.

    Raises
    ------
    SensitiveDataError
        If the value is not encrypted or decryption/integrity check fails.
    """
    if not isinstance(encrypted_value, str):
        raise SensitiveDataError("Encrypted value must be a string.")

    if not encrypted_value.startswith(ENCRYPTED_PREFIX):
        raise SensitiveDataError("Value is not encrypted.")

    key = _derive_key()
    try:
        encoded = encrypted_value[len(ENCRYPTED_PREFIX):]
        payload = base64.b64decode(encoded)
        mac_size = 32  # SHA-256
        mac = payload[:mac_size]
        encrypted = payload[mac_size:]
        # Verify HMAC.
        expected_mac = _compute_hmac(encrypted, key)
        if not hmac.compare_digest(mac, expected_mac):
            raise SensitiveDataError("Integrity check failed — value may be tampered or key mismatch.")
        # Decrypt.
        key_len = len(key)
        plaintext = bytes(
            c ^ key[i % key_len] for i, c in enumerate(encrypted)
        )
        return plaintext.decode("utf-8")
    except SensitiveDataError:
        raise
    except Exception as exc:
        raise SensitiveDataError(f"Decryption failed: {exc}") from exc


def encrypt_config_section(
    config: dict[str, Any],
    sensitive_keys: list[str],
) -> dict[str, Any]:
    """Encrypt specified keys in a config dictionary.

    Parameters
    ----------
    config : dict
        The configuration dictionary.
    sensitive_keys : list[str]
        Dot-separated key paths to encrypt (e.g. ``["api_key"]``).

    Returns
    -------
    dict
        A new dictionary with specified values encrypted.
    """
    import copy

    result = copy.deepcopy(config)
    for key_path in sensitive_keys:
        parts = key_path.split(".")
        current = result
        for part in parts[:-1]:
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                break
        else:
            last_key = parts[-1]
            if last_key in current and isinstance(current[last_key], str):
                try:
                    current[last_key] = encrypt_value(current[last_key])
                except SensitiveDataError as exc:
                    logger.warning("Failed to encrypt key '%s': %s", key_path, exc)
    return result


def decrypt_config_section(
    config: dict[str, Any],
    sensitive_keys: list[str],
) -> dict[str, Any]:
    """Decrypt specified keys in a config dictionary.

    Parameters
    ----------
    config : dict
        The configuration dictionary.
    sensitive_keys : list[str]
        Dot-separated key paths to decrypt.

    Returns
    -------
    dict
        A new dictionary with specified values decrypted.
    """
    import copy

    result = copy.deepcopy(config)
    for key_path in sensitive_keys:
        parts = key_path.split(".")
        current = result
        for part in parts[:-1]:
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                break
        else:
            last_key = parts[-1]
            if last_key in current and isinstance(current[last_key], str):
                if current[last_key].startswith(ENCRYPTED_PREFIX):
                    try:
                        current[last_key] = decrypt_value(current[last_key])
                    except SensitiveDataError as exc:
                        logger.warning("Failed to decrypt key '%s': %s", key_path, exc)
    return result


def get_encrypted_file_path(project_root: Path | None = None) -> Path:
    """Return the path to the encrypted secrets file.

    Parameters
    ----------
    project_root : Path, optional
        Project root. Defaults to global data directory.

    Returns
    -------
    Path
        Path to ``data/encrypted_secrets.json``.
    """
    if project_root is None:
        from app.core._path_utils import DATA_DIR

        return DATA_DIR / "encrypted_secrets.json"
    return project_root / "data" / "encrypted_secrets.json"


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------

__all__ = [
    "ENCRYPTED_PREFIX",
    "SensitiveDataError",
    "encrypt_value",
    "decrypt_value",
    "encrypt_config_section",
    "decrypt_config_section",
    "get_encrypted_file_path",
]
