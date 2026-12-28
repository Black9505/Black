"""Tests for app/core/http_client.py."""
import pytest
from unittest.mock import patch, MagicMock

from core.http_client import OllamaClient


class TestOllamaClient:
    """Tests for OllamaClient."""

    def test_init_default(self):
        client = OllamaClient()
        assert client.base_url == "http://localhost:11434"
        assert client.timeout == 240

    def test_init_custom(self):
        client = OllamaClient(
            base_url="http://192.168.1.100:11434",
            timeout=60,
        )
        assert client.base_url == "http://192.168.1.100:11434"
        assert client.timeout == 60

    def test_init_trailing_slash(self):
        client = OllamaClient(base_url="http://localhost:11434/")
        assert client.base_url == "http://localhost:11434"

    def test_chat_calls_post(self):
        with patch("core.http_client.Session") as mock_session:
            mock_response = MagicMock()
            mock_response.json.return_value = {
                "model": "qwen2.5-coder:7b",
                "message": {"role": "assistant", "content": "Hello"},
            }
            mock_session_instance = MagicMock()
            mock_session_instance.post.return_value = mock_response
            mock_session.return_value = mock_session_instance

            client = OllamaClient()
            result = client.chat(
                model="qwen2.5-coder:7b",
                messages=[{"role": "user", "content": "Hi"}],
            )

            assert result["message"]["content"] == "Hello"
            mock_session_instance.post.assert_called_once()

    def test_tags_calls_get(self):
        with patch("core.http_client.Session") as mock_session:
            mock_response = MagicMock()
            mock_response.json.return_value = {
                "models": [{"name": "qwen2.5-coder:7b"}]
            }
            mock_session_instance = MagicMock()
            mock_session_instance.get.return_value = mock_response
            mock_session.return_value = mock_session_instance

            client = OllamaClient()
            result = client.tags()

            assert result["models"][0]["name"] == "qwen2.5-coder:7b"
            mock_session_instance.get.assert_called_once()

    def test_context_manager(self):
        with patch("core.http_client.Session") as mock_session:
            mock_session_instance = MagicMock()
            mock_session.return_value = mock_session_instance

            with OllamaClient() as client:
                pass

            mock_session_instance.close.assert_called_once()

    def test_headers_set(self):
        with patch("core.http_client.Session") as mock_session:
            mock_session_instance = MagicMock()
            mock_session.return_value = mock_session_instance

            OllamaClient()

            mock_session_instance.headers.update.assert_called_once_with(
                {"Content-Type": "application/json"}
            )
