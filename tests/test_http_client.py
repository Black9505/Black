"""Tests for app/core/http_client.py."""
import sys
from pathlib import Path
import unittest
from unittest.mock import patch, MagicMock

# Ensure app/ is importable
_app_dir = Path(__file__).resolve().parent.parent / "app"
if str(_app_dir) not in sys.path:
    sys.path.insert(0, str(_app_dir))

from core.http_client import OllamaClient


class TestOllamaClient(unittest.TestCase):
    """Tests for OllamaClient."""

    def test_init_default(self):
        client = OllamaClient()
        self.assertEqual(client.base_url, "http://localhost:11434")
        self.assertEqual(client.timeout, 240)

    def test_init_custom(self):
        client = OllamaClient(
            base_url="http://192.168.1.100:11434",
            timeout=60,
        )
        self.assertEqual(client.base_url, "http://192.168.1.100:11434")
        self.assertEqual(client.timeout, 60)

    def test_init_trailing_slash(self):
        client = OllamaClient(base_url="http://localhost:11434/")
        self.assertEqual(client.base_url, "http://localhost:11434")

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

            self.assertEqual(result["message"]["content"], "Hello")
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

            self.assertEqual(result["models"][0]["name"], "qwen2.5-coder:7b")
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

    def test_close_without_context_manager(self):
        """Test that close() works when not using context manager."""
        with patch("core.http_client.Session") as mock_session:
            mock_session_instance = MagicMock()
            mock_session.return_value = mock_session_instance

            client = OllamaClient()
            client.close()

            mock_session_instance.close.assert_called_once()

    def test_session_is_none_after_close(self):
        """Test that _session is set to None after close."""
        with patch("core.http_client.Session") as mock_session:
            mock_session_instance = MagicMock()
            mock_session.return_value = mock_session_instance

            client = OllamaClient()
            self.assertIsNotNone(client._session)
            client.close()
            self.assertIsNone(client._session)


if __name__ == "__main__":
    unittest.main()
