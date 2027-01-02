"""Secure API key storage using OS keyring.

Provides secure credential storage using the system keyring:
- Windows: Windows Credential Manager
- macOS: Keychain
- Linux: Secret Service (KWallet/KDE Wallet)

Falls back to encrypted file storage using Fernet if keyring is unavailable.
"""

from __future__ import annotations

import logging
import os
from base64 import urlsafe_b64encode
from cryptography.fernet import Fernet, InvalidToken
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

# Application identifier for keyring
_APP_NAME = "BLACK_AI_DEV_TEAM"

# Fernet key for file-based fallback encryption
# In production, this should be generated once and stored securely
_FALLTER_KEY: Optional[bytes] = None


def _get_fernet() -> Fernet:
    """Get or create a Fernet instance for file-based encryption."""
    global _FERNET_KEY
    if _FERNET_KEY is None:
        # Derive a stable key from the app name
        import hashlib
        key = hashlib.sha256(_APP_NAME.encode()).digest()
        _FERNET_KEY = urlsafe_b64encode(key)
    return Fernet(_FERNET_KEY)


def _get_keyring() -> Any:
    """Import and return the keyring module.

    Returns None if keyring is not installed.
    """
    try:
        import keyring

        return keyring
    except ImportError:
        return None


def _get_credential_key(service: str, key: str) -> str:
    """Build a unique keyring key for the service."""
    return f"{_APP_NAME}.{service}.{key}"


class KeyringManager:
    """Manages secure storage of API keys using OS keyring.

    Parameters
    ----------
    service : str, optional
        Keyring service name. Defaults to ``"BLACK_AI_DEV_TEAM"``.
    """

    def __init__(self, service: str = _APP_NAME) -> None:
        self.service = service
        self._keyring = _get_keyring()
        self._fallback_dir = self._get_fallback_dir()

    def _get_fallback_dir(self) -> Path:
        """Get directory for encrypted file fallback storage."""
        try:
            from app.core._path_utils import DATA_DIR

            return DATA_DIR / "secure_keys"
        except ImportError:
            # Fallback to a local directory
            cache = Path(os.environ.get("APPDATA") or str(Path.home())) / _APP_NAME
            return cache / "secure_keys"

    def get_api_key(self, provider: str) -> Optional[str]:
        """Retrieve an API key from the keyring.

        Parameters
        ----------
        provider : str
            Provider name (e.g. ``"openai"``, ``"anthropic"``, ``"gemini"``).

        Returns
        -------
        str or None
            The API key if found, ``None`` otherwise.
        """
        key = _get_credential_key(self.service, provider)

        # Try keyring first
        if self._keyring:
            try:
                password = self._keyring.get_password(self.service, key)
                if password:
                    return password
            except Exception as exc:
                logger.warning("keyring.get_password failed for %s: %s", key, exc)

        # Fallback to encrypted file
        return self._get_fallback(provider)

    def set_api_key(self, provider: str, api_key: str) -> bool:
        """Store an API key in the keyring.

        Parameters
        ----------
        provider : str
            Provider name.
        api_key : str
            The API key to store.

        Returns
        -------
        bool
            ``True`` if stored successfully, ``False`` otherwise.
        """
        key = _get_credential_key(self.service, provider)

        # Try keyring first
        if self._keyring:
            try:
                self._keyring.set_password(self.service, key, api_key)
                logger.info("API key stored in keyring for '%s'", provider)
                return True
            except Exception as exc:
                logger.warning("keyring.set_password failed for %s: %s", key, exc)

        # Fallback to encrypted file
        return self._set_fallback(provider, api_key)

    def delete_api_key(self, provider: str) -> bool:
        """Delete an API key from the keyring.

        Parameters
        ----------
        provider : str
            Provider name.

        Returns
        -------
        bool
            ``True`` if deleted successfully, ``False`` otherwise.
        """
        key = _get_credential_key(self.service, provider)

        # Try keyring first
        if self._keyring:
            try:
                self._keyring.delete_password(self.service, key)
                logger.info("API key deleted from keyring for '%s'", provider)
                return True
            except Exception as exc:
                logger.warning("keyring.delete_password failed for %s: %s", key, exc)

        # Fallback to encrypted file
        return self._delete_fallback(provider)

    def has_api_key(self, provider: str) -> bool:
        """Check if an API key exists for the provider.

        Parameters
        ----------
        provider : str
            Provider name.

        Returns
        -------
        bool
            ``True`` if an API key exists.
        """
        return self.get_api_key(provider) is not None

    def list_providers(self) -> list[str]:
        """List all providers that have stored API keys.

        Returns
        -------
        list[str]
            Provider names with stored keys.
        """
        providers = []
        for provider in ["openai", "anthropic", "gemini"]:
            if self.has_api_key(provider):
                providers.append(provider)
        return providers

    # ---- Fallback: encrypted file storage ----

    def _get_fallback(self, provider: str) -> Optional[str]:
        """Read API key from Fernet-encrypted file fallback."""
        key_file = self._fallback_dir / f"{provider}.key"
        if not key_file.exists():
            return None
        try:
            fernet = _get_fernet()
            encrypted_data = key_file.read_bytes()
            decrypted = fernet.decrypt(encrypted_data)
            return decrypted.decode("utf-8")
        except InvalidToken:
            logger.warning("Failed to decrypt fallback key for %s (wrong key?)", provider)
            return None
        except Exception as exc:
            logger.warning("Failed to read fallback key for %s: %s", provider, exc)
            return None

    def _set_fallback(self, provider: str, api_key: str) -> bool:
        """Write API key to Fernet-encrypted file fallback."""
        try:
            self._fallback_dir.mkdir(parents=True, exist_ok=True)
            fernet = _get_fernet()
            encrypted_data = fernet.encrypt(api_key.encode("utf-8"))
            key_file = self._fallback_dir / f"{provider}.key"
            key_file.write_bytes(encrypted_data)
            # Set restrictive permissions (Windows-only, silent on Unix)
            if os.name == "nt":
                os.chmod(key_file, 0o600)
            logger.info("API key stored in fallback file for '%s'", provider)
            return True
        except Exception as exc:
            logger.error("Failed to write fallback key for %s: %s", provider, exc)
            return False

    def _delete_fallback(self, provider: str) -> bool:
        """Delete API key from encrypted file fallback."""
        key_file = self._fallback_dir / f"{provider}.key"
        try:
            if key_file.exists():
                key_file.unlink()
                return True
            return False
        except Exception as exc:
            logger.warning("Failed to delete fallback key for %s: %s", provider, exc)
            return False

    def clear_all(self) -> int:
        """Delete all stored API keys.

        Returns
        -------
        int
            Number of keys deleted.
        """
        count = 0
        for provider in ["openai", "anthropic", "gemini"]:
            if self.delete_api_key(provider):
                count += 1
        return count


# Module-level singleton instance
_keyring_instance: Optional[KeyringManager] = None


def get_keyring_manager() -> KeyringManager:
    """Return the global KeyringManager singleton."""
    global _keyring_instance
    if _keyring_instance is None:
        _keyring_instance = KeyringManager()
    return _keyring_instance
