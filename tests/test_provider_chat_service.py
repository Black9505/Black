"""Tests for ProviderChatService."""

import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))


def _make_profile(provider="ollama", name="test-model", **kwargs):
    profile = MagicMock()
    profile.provider = provider
    profile.model_name = name
    profile.api_url = kwargs.get("api_url", "http://localhost:11434")
    profile.temperature = kwargs.get("temperature", 0.7)
    profile.max_tokens = kwargs.get("max_tokens", 4096)
    profile.num_ctx = kwargs.get("num_ctx", 8192)
    return profile


@pytest.fixture
def model_manager():
    return MagicMock()


@pytest.fixture
def lang_manager():
    manager = MagicMock()
    manager.get.side_effect = lambda key, default: default
    return manager


def test_service_creation(model_manager, lang_manager):
    from core.provider_chat_service import ProviderChatService

    service = ProviderChatService(model_manager=model_manager, language_manager=lang_manager)
    assert service.model_manager is model_manager


def _run(coro):
    try:
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(coro)
        finally:
            loop.close()
    except RuntimeError:
        return asyncio.run(coro)


def test_service_no_manager(model_manager, lang_manager):
    from core.provider_chat_service import ProviderChatService

    service = ProviderChatService()
    result = _run(service.chat("test", [{"role": "user", "content": "Hi"}]))
    assert result["success"] is False


def test_service_profile_not_found(model_manager, lang_manager):
    from core.provider_chat_service import ProviderChatService

    model_manager.get_profile.return_value = None
    service = ProviderChatService(model_manager=model_manager, language_manager=lang_manager)
    result = _run(service.chat("nonexistent", [{"role": "user", "content": "Hi"}]))
    assert result["success"] is False


def test_chat_ollama_success(model_manager, lang_manager):
    from core.provider_chat_service import ProviderChatService

    profile = _make_profile("ollama", "llama3")
    model_manager.get_profile.return_value = profile
    mock_result = {"message": {"content": "Ollama response"}}

    with patch("app.core.http_client.OllamaClient") as mock_cls:
        mock_client = MagicMock()
        mock_client.__enter__ = MagicMock(return_value=mock_client)
        mock_client.__exit__ = MagicMock(return_value=None)
        mock_client.chat = MagicMock(return_value=mock_result)
        mock_cls.return_value = mock_client

        service = ProviderChatService(model_manager=model_manager, language_manager=lang_manager)
        result = _run(service.chat("test", [{"role": "user", "content": "Hi"}]))

        assert result["success"] is True
        assert result["provider"] == "ollama"
        assert result["model"] == "llama3"


def test_chat_openai_no_key(model_manager, lang_manager):
    from core.provider_chat_service import ProviderChatService

    profile = _make_profile("openai", "gpt-4o")
    model_manager.get_profile.return_value = profile

    with patch("app.core.api_keyring.get_keyring_manager") as mock_keyring:
        km = MagicMock()
        km.get_api_key.return_value = None
        mock_keyring.return_value = km

        service = ProviderChatService(model_manager=model_manager, language_manager=lang_manager)
        result = _run(service.chat("test", [{"role": "user", "content": "Hi"}]))
        assert result["success"] is False


def test_chat_openai_success(model_manager, lang_manager):
    from core.provider_chat_service import ProviderChatService

    profile = _make_profile("openai", "gpt-4o")
    model_manager.get_profile.return_value = profile

    with patch("app.core.api_keyring.get_keyring_manager") as mock_keyring, \
         patch("app.core.ai_providers.OpenAIProvider") as mock_cls:

        km = MagicMock()
        km.get_api_key.return_value = "sk-test-123"
        mock_keyring.return_value = km

        mock_provider = MagicMock()
        mock_provider.chat = AsyncMock(return_value="GPT-4 response")
        mock_cls.return_value = mock_provider

        service = ProviderChatService(model_manager=model_manager, language_manager=lang_manager)
        result = _run(service.chat("test", [{"role": "user", "content": "Hi"}]))

        assert result["success"] is True
        assert result["provider"] == "openai"
        assert result["model"] == "gpt-4o"


def test_chat_anthropic_success(model_manager, lang_manager):
    from core.provider_chat_service import ProviderChatService

    profile = _make_profile("anthropic", "claude-3-5-sonnet")
    model_manager.get_profile.return_value = profile

    with patch("app.core.api_keyring.get_keyring_manager") as mock_keyring, \
         patch("app.core.ai_providers.AnthropicProvider") as mock_cls:

        km = MagicMock()
        km.get_api_key.return_value = "sk-claude-123"
        mock_keyring.return_value = km

        mock_provider = MagicMock()
        mock_provider.chat = AsyncMock(return_value="Claude response")
        mock_cls.return_value = mock_provider

        service = ProviderChatService(model_manager=model_manager, language_manager=lang_manager)
        result = _run(service.chat("test", [{"role": "user", "content": "Hi"}]))

        assert result["success"] is True
        assert result["provider"] == "anthropic"


def test_chat_gemini_success(model_manager, lang_manager):
    from core.provider_chat_service import ProviderChatService

    profile = _make_profile("gemini", "gemini-1.5-pro")
    model_manager.get_profile.return_value = profile

    with patch("app.core.api_keyring.get_keyring_manager") as mock_keyring, \
         patch("app.core.ai_providers.GeminiProvider") as mock_cls:

        km = MagicMock()
        km.get_api_key.return_value = "ai-gemini-123"
        mock_keyring.return_value = km

        mock_provider = MagicMock()
        mock_provider.chat = AsyncMock(return_value="Gemini response")
        mock_cls.return_value = mock_provider

        service = ProviderChatService(model_manager=model_manager, language_manager=lang_manager)
        result = _run(service.chat("test", [{"role": "user", "content": "Hi"}]))

        assert result["success"] is True
        assert result["provider"] == "gemini"


def test_chat_unknown_provider(model_manager, lang_manager):
    from core.provider_chat_service import ProviderChatService

    profile = _make_profile("unknown", "some-model")
    model_manager.get_profile.return_value = profile

    service = ProviderChatService(model_manager=model_manager, language_manager=lang_manager)
    result = _run(service.chat("test", [{"role": "user", "content": "Hi"}]))
    assert result["success"] is False
