"""Tests for API Keyring manager."""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))


def test_keyring_manager_creation():
    from core.api_keyring import KeyringManager

    mgr = KeyringManager()
    assert mgr.service == "BLACK_AI_DEV_TEAM"


def test_keyring_manager_singleton():
    from core.api_keyring import get_keyring_manager

    mgr1 = get_keyring_manager()
    mgr2 = get_keyring_manager()
    assert mgr1 is mgr2


def test_get_api_key_not_found():
    from core.api_keyring import KeyringManager

    mgr = KeyringManager()
    mgr._keyring = None
    result = mgr.get_api_key("test_unique_get_xyz")
    assert result is None


def test_set_and_get_api_key_fallback():
    from core.api_keyring import KeyringManager

    mgr = KeyringManager()
    mgr._keyring = None

    test_key = "sk-test-123456"
    result = mgr.set_api_key("test_set_get_xyz", test_key)
    assert result is True

    retrieved = mgr.get_api_key("test_set_get_xyz")
    assert retrieved == test_key


def test_delete_api_key_fallback():
    from core.api_keyring import KeyringManager

    mgr = KeyringManager()
    mgr._keyring = None

    mgr.set_api_key("test_delete_xyz", "sk-test-123")
    assert mgr.has_api_key("test_delete_xyz") is True

    deleted = mgr.delete_api_key("test_delete_xyz")
    assert deleted is True
    assert mgr.has_api_key("test_delete_xyz") is False


def test_has_api_key():
    from core.api_keyring import KeyringManager

    mgr = KeyringManager()
    mgr._keyring = None

    assert mgr.has_api_key("test_has_unique_xyz") is False

    mgr.set_api_key("test_has_unique_xyz", "sk-claude-123")
    assert mgr.has_api_key("test_has_unique_xyz") is True


def test_list_providers():
    from core.api_keyring import KeyringManager

    mgr = KeyringManager()
    mgr._keyring = None

    mgr.set_api_key("test_list_a_unique_xyz", "sk-a-123")
    mgr.set_api_key("test_list_b_unique_xyz", "sk-b-123")

    providers = mgr.list_providers()
    assert "test_list_a_unique_xyz" in providers
    assert "test_list_b_unique_xyz" in providers


def test_clear_all():
    from core.api_keyring import KeyringManager

    mgr = KeyringManager()
    mgr._keyring = None

    mgr.set_api_key("test_clear_a_unique_xyz", "sk-1")
    mgr.set_api_key("test_clear_b_unique_xyz", "sk-2")
    mgr.set_api_key("test_clear_c_unique_xyz", "sk-3")

    count = mgr.clear_all()
    assert count == 3
    assert mgr.list_providers() == []


@pytest.mark.parametrize("provider", ["test_openai_xyz", "test_anthropic_xyz", "test_gemini_xyz"])
def test_multiple_providers(provider):
    from core.api_keyring import KeyringManager

    mgr = KeyringManager()
    mgr._keyring = None

    mgr.set_api_key(provider, f"sk-{provider}-123")
    assert mgr.get_api_key(provider) == f"sk-{provider}-123"


def test_keyring_mock_success():
    mock_keyring = MagicMock()
    mock_keyring.get_password.return_value = "mock-key-123"

    with patch("core.api_keyring._get_keyring", return_value=mock_keyring):
        from core.api_keyring import KeyringManager

        mgr = KeyringManager()
        result = mgr.get_api_key("openai")
        assert result == "mock-key-123"
        mock_keyring.get_password.assert_called_once()


def test_keyring_set_mock_success():
    mock_keyring = MagicMock()

    with patch("core.api_keyring._get_keyring", return_value=mock_keyring):
        from core.api_keyring import KeyringManager

        mgr = KeyringManager()
        result = mgr.set_api_key("openai", "sk-test-123")
        assert result is True
        mock_keyring.set_password.assert_called_once()
