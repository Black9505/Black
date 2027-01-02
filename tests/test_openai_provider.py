"""Tests for OpenAI provider adapter."""

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))
from core.ai_providers.openai import OpenAIProvider


@pytest.fixture
def provider():
    return OpenAIProvider(api_key="test-key", api_url="https://api.openai.com/v1")


def test_provider_name(provider):
    assert provider.provider_name == "OpenAI"


def test_default_model():
    assert OpenAIProvider.DEFAULT_MODEL == "gpt-4o-mini"


def test_available_models():
    assert "gpt-4o" in OpenAIProvider.AVAILABLE_MODELS
    assert "gpt-4o-mini" in OpenAIProvider.AVAILABLE_MODELS


@pytest.mark.asyncio
async def test_format_messages(provider):
    messages = [
        {"role": "system", "content": "You are helpful"},
        {"role": "user", "content": "Hello"},
    ]
    result = provider.format_messages_for_provider(messages)
    assert result == messages


@pytest.mark.asyncio
async def test_chat_with_sdk_success(provider):
    mock_response = MagicMock()
    mock_response.choices = [MagicMock(message=MagicMock(content="Hello world"))]

    mock_client = AsyncMock()
    mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

    with patch("app.core.ai_providers.openai.AsyncOpenAI", return_value=mock_client):
        result = await provider.chat(
            messages=[{"role": "user", "content": "Hi"}],
            model="gpt-4o",
            temperature=0.7,
            max_tokens=100,
        )
        assert result == "Hello world"
        mock_client.chat.completions.create.assert_called_once()


@pytest.mark.asyncio
async def test_chat_with_http_success(provider):
    mock_resp = AsyncMock()
    mock_resp.status = 200
    mock_resp.json = AsyncMock(return_value={
        "choices": [{"message": {"content": "HTTP response"}}]
    })
    mock_resp.__aenter__ = AsyncMock(return_value=mock_resp)
    mock_resp.__aexit__ = AsyncMock(return_value=None)

    mock_session = AsyncMock()
    mock_session.post = MagicMock(return_value=mock_resp)
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)

    with patch("app.core.ai_providers.openai.aiohttp.ClientSession", return_value=mock_session):
        result = await provider.chat(
            messages=[{"role": "user", "content": "Hi"}],
            model="gpt-4o",
        )
        assert result == "HTTP response"


@pytest.mark.asyncio
async def test_chat_auth_error(provider):
    mock_resp = AsyncMock()
    mock_resp.status = 401
    mock_resp.__aenter__ = AsyncMock(return_value=mock_resp)
    mock_resp.__aexit__ = AsyncMock(return_value=None)

    mock_session = AsyncMock()
    mock_session.post = MagicMock(return_value=mock_resp)
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)

    from core.ai_provider_base import AIProviderAuthError

    with patch("app.core.ai_providers.openai.aiohttp.ClientSession", return_value=mock_session):
        with pytest.raises(AIProviderAuthError):
            await provider.chat(
                messages=[{"role": "user", "content": "Hi"}],
                model="gpt-4o",
            )


@pytest.mark.asyncio
async def test_list_models_with_sdk(provider):
    mock_model = MagicMock(id="gpt-4o")
    mock_response = MagicMock(data=[mock_model])

    mock_client = AsyncMock()
    mock_client.models.list = AsyncMock(return_value=mock_response)

    with patch("app.core.ai_providers.openai.AsyncOpenAI", return_value=mock_client):
        models = await provider.list_models()
        assert "gpt-4o" in models


@pytest.mark.asyncio
async def test_list_models_fallback(provider):
    with patch.object(provider, "_chat_with_sdk", side_effect=ImportError):
        models = await provider.list_models()
        assert len(models) > 0


@pytest.mark.asyncio
async def test_validate_key_success(provider):
    mock_client = AsyncMock()
    mock_client.models.list = AsyncMock(return_value=MagicMock(data=[]))

    with patch("app.core.ai_providers.openai.AsyncOpenAI", return_value=mock_client):
        result = await provider.validate_key("test-key")
        assert result is True


@pytest.mark.asyncio
async def test_validate_key_failure(provider):
    with patch("app.core.ai_providers.openai.AsyncOpenAI", side_effect=Exception("Error")):
        result = await provider.validate_key("bad-key")
        assert result is False
