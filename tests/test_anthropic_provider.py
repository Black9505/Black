"""Tests for Anthropic provider adapter."""

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))
from core.ai_providers.anthropic import AnthropicProvider


@pytest.fixture
def provider():
    return AnthropicProvider(api_key="test-key", api_url="https://api.anthropic.com")


def test_provider_name(provider):
    assert provider.provider_name == "Anthropic"


def test_default_model():
    assert AnthropicProvider.DEFAULT_MODEL == "claude-3-5-sonnet-20241022"


def test_available_models():
    assert "claude-3-5-sonnet-20241022" in AnthropicProvider.AVAILABLE_MODELS
    assert "claude-3-opus-20240229" in AnthropicProvider.AVAILABLE_MODELS


@pytest.mark.asyncio
async def test_format_messages(provider):
    messages = [
        {"role": "system", "content": "You are helpful"},
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi there"},
    ]
    result = provider.format_messages_for_provider(messages)
    assert result["system"] == "You are helpful"
    assert len(result["messages"]) == 2
    assert result["messages"][0] == {"role": "user", "content": "Hello"}
    assert result["messages"][1] == {"role": "assistant", "content": "Hi there"}


@pytest.mark.asyncio
async def test_chat_with_sdk_success(provider):
    mock_response = MagicMock()
    mock_response.content = [MagicMock(text="Claude response")]

    mock_client = AsyncMock()
    mock_client.messages.create = AsyncMock(return_value=mock_response)

    with patch("core.ai_providers.anthropic.AsyncAnthropic", return_value=mock_client):
        result = await provider.chat(
            messages=[{"role": "user", "content": "Hi"}],
            model="claude-3-5-sonnet-20241022",
            temperature=0.7,
            max_tokens=100,
        )
        assert result == "Claude response"


@pytest.mark.asyncio
async def test_chat_with_http_success(provider):
    mock_resp = AsyncMock()
    mock_resp.status = 200
    mock_resp.json = AsyncMock(return_value={
        "content": [{"text": "HTTP Claude response"}]
    })
    mock_resp.__aenter__ = AsyncMock(return_value=mock_resp)
    mock_resp.__aexit__ = AsyncMock(return_value=None)

    mock_session = AsyncMock()
    mock_session.post = MagicMock(return_value=mock_resp)
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)

    with patch("core.ai_providers.anthropic.aiohttp.ClientSession", return_value=mock_session):
        result = await provider.chat(
            messages=[{"role": "user", "content": "Hi"}],
            model="claude-3-5-sonnet-20241022",
        )
        assert result == "HTTP Claude response"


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

    with patch("core.ai_providers.anthropic.aiohttp.ClientSession", return_value=mock_session):
        with pytest.raises(AIProviderAuthError):
            await provider.chat(
                messages=[{"role": "user", "content": "Hi"}],
                model="claude-3-5-sonnet-20241022",
            )


@pytest.mark.asyncio
async def test_validate_key_success(provider):
    mock_client = AsyncMock()
    mock_client.models.list = AsyncMock(return_value=MagicMock(data=[]))

    with patch("core.ai_providers.anthropic.AsyncAnthropic", return_value=mock_client):
        result = await provider.validate_key("test-key")
        assert result is True


@pytest.mark.asyncio
async def test_validate_key_failure(provider):
    with patch("core.ai_providers.anthropic.AsyncAnthropic", side_effect=Exception("Error")):
        result = await provider.validate_key("bad-key")
        assert result is False
