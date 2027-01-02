"""Tests for Gemini provider adapter."""

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))
from core.ai_providers.gemini import GeminiProvider


@pytest.fixture
def provider():
    return GeminiProvider(api_key="test-key", api_url="https://generativelanguage.googleapis.com/v1beta")


def test_provider_name(provider):
    assert provider.provider_name == "Gemini"


def test_default_model():
    assert GeminiProvider.DEFAULT_MODEL == "gemini-1.5-pro"


def test_available_models():
    assert "gemini-1.5-pro" in GeminiProvider.AVAILABLE_MODELS
    assert "gemini-1.5-flash" in GeminiProvider.AVAILABLE_MODELS


@pytest.mark.asyncio
async def test_format_messages(provider):
    messages = [
        {"role": "system", "content": "You are helpful"},
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi there"},
    ]
    system, formatted = provider.format_messages_for_provider(messages)
    assert system == "You are helpful"
    assert len(formatted) == 2
    assert formatted[0] == {"role": "user", "parts": ["Hello"]}
    assert formatted[1] == {"role": "model", "parts": ["Hi there"]}


@pytest.mark.asyncio
async def test_chat_with_http_success(provider):
    mock_resp = AsyncMock()
    mock_resp.status = 200
    mock_resp.json = AsyncMock(return_value={
        "candidates": [{
            "content": {"parts": [{"text": "Gemini response"}]}
        }]
    })
    mock_resp.__aenter__ = AsyncMock(return_value=mock_resp)
    mock_resp.__aexit__ = AsyncMock(return_value=None)

    mock_session = AsyncMock()
    mock_session.post = MagicMock(return_value=mock_resp)
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)

    with patch("core.ai_providers.gemini.aiohttp.ClientSession", return_value=mock_session):
        result = await provider.chat(
            messages=[{"role": "user", "content": "Hi"}],
            model="gemini-1.5-pro",
        )
        assert result == "Gemini response"


@pytest.mark.asyncio
async def test_chat_auth_error(provider):
    mock_resp = AsyncMock()
    mock_resp.status = 404
    mock_resp.text = AsyncMock(return_value="API key not valid")
    mock_resp.__aenter__ = AsyncMock(return_value=mock_resp)
    mock_resp.__aexit__ = AsyncMock(return_value=None)

    mock_session = AsyncMock()
    mock_session.post = MagicMock(return_value=mock_resp)
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)

    from core.ai_provider_base import AIProviderAuthError

    with patch("core.ai_providers.gemini.aiohttp.ClientSession", return_value=mock_session):
        with pytest.raises(AIProviderAuthError):
            await provider.chat(
                messages=[{"role": "user", "content": "Hi"}],
                model="gemini-1.5-pro",
            )


@pytest.mark.asyncio
async def test_validate_key_success(provider):
    mock_models = [MagicMock(name="models/gemini-pro")]

    with patch("core.ai_providers.gemini.genai", MagicMock(
        list_models=MagicMock(return_value=mock_models),
        configure=MagicMock(),
    )):
        result = await provider.validate_key("test-key")
        assert result is True


@pytest.mark.asyncio
async def test_validate_key_failure(provider):
    with patch("core.ai_providers.gemini.genai", side_effect=Exception("Error")):
        result = await provider.validate_key("bad-key")
        assert result is False


@pytest.mark.asyncio
async def test_list_models_fallback(provider):
    models = await provider.list_models()
    assert len(models) > 0
    assert "gemini-1.5-pro" in models
