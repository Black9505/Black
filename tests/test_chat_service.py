"""Unit tests for ChatService.

Tests cover:
- Session save, load, delete
- Session listing
- Chat history parsing
- Edge cases and error handling
"""

import logging
from pathlib import Path
from unittest.mock import MagicMock

import pytest

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_session_manager():
    """Return a mock session manager."""
    manager = MagicMock()
    manager.save_session.return_value = {"success": True}
    manager.load_session.return_value = {
        "success": True,
        "session": {"name": "test_session", "messages": [
            {"role": "user", "content": "hello"},
            {"role": "assistant", "content": "hi there"},
        ]},
    }
    manager.delete_session.return_value = {"success": True}
    manager.list_sessions.return_value = [
        {"name": "session1", "path": "/tmp/s1.json", "messages": 5},
    ]
    return manager


@pytest.fixture
def chat_service(mock_session_manager):
    """Create a ChatService instance."""
    from app.core.chat_service import ChatService

    return ChatService(session_manager=mock_session_manager)


@pytest.fixture
def chat_service_no_manager():
    """Create a ChatService without session manager."""
    from app.core.chat_service import ChatService

    return ChatService(session_manager=None)


# ---------------------------------------------------------------------------
# Test save_session
# ---------------------------------------------------------------------------


class TestSaveSession:
    """Test session saving."""

    def test_save_session_success(self, chat_service):
        result = chat_service.save_session("User: hello\nAI: hi", "my_session")

        assert result["success"] is True
        assert "message" in result

    def test_save_session_empty_history(self, chat_service):
        result = chat_service.save_session("", "session")

        assert result["success"] is False
        assert "error" in result

    def test_save_session_no_manager(self, chat_service_no_manager):
        result = chat_service_no_manager.save_session("hello", "session")

        assert result["success"] is False
        assert "manager_not_available" in result.get("error", "")

    def test_save_session_parses_messages(self, chat_service):
        chat_service.save_session("User: hello\nAI: hi", "session")

        # Verify session_manager.save_session was called with parsed messages
        call_args = chat_service.session_manager.save_session.call_args
        assert call_args[0][1] is not None  # messages list
        assert len(call_args[0][1]) >= 1


# ---------------------------------------------------------------------------
# Test load_session
# ---------------------------------------------------------------------------


class TestLoadSession:
    """Test session loading."""

    def test_load_session_success(self, chat_service):
        result = chat_service.load_session(Path("/tmp/session.json"))

        assert result["success"] is True
        assert "history" in result
        assert result["session_name"] == "test_session"
        assert result["message_count"] == 2

    def test_load_session_no_manager(self, chat_service_no_manager):
        result = chat_service_no_manager.load_session(Path("/tmp/session.json"))

        assert result["success"] is False
        assert "manager_not_available" in result.get("error", "")

    def test_load_session_failure(self, chat_service):
        chat_service.session_manager.load_session.return_value = {
            "success": False,
            "error": "File not found",
        }

        result = chat_service.load_session(Path("/tmp/missing.json"))

        assert result["success"] is False
        assert "error" in result


# ---------------------------------------------------------------------------
# Test delete_session
# ---------------------------------------------------------------------------


class TestDeleteSession:
    """Test session deletion."""

    def test_delete_session_success(self, chat_service):
        result = chat_service.delete_session(Path("/tmp/session.json"))

        assert result["success"] is True
        assert "message" in result

    def test_delete_session_no_manager(self, chat_service_no_manager):
        result = chat_service_no_manager.delete_session(Path("/tmp/session.json"))

        assert result["success"] is False
        assert "manager_not_available" in result.get("error", "")


# ---------------------------------------------------------------------------
# Test list_sessions
# ---------------------------------------------------------------------------


class TestListSessions:
    """Test session listing."""

    def test_list_sessions_success(self, chat_service):
        sessions = chat_service.list_sessions()

        assert len(sessions) == 1
        assert sessions[0]["name"] == "session1"

    def test_list_sessions_no_manager(self, chat_service_no_manager):
        sessions = chat_service_no_manager.list_sessions()

        assert sessions == []

    def test_list_sessions_exception(self, chat_service):
        chat_service.session_manager.list_sessions.side_effect = RuntimeError("DB error")

        sessions = chat_service.list_sessions()

        assert sessions == []


# ---------------------------------------------------------------------------
# Test _parse_chat_history
# ---------------------------------------------------------------------------


class TestParseChatHistory:
    """Test chat history parsing."""

    def test_parse_user_ai(self, chat_service):
        history = "User: hello\nAI: hi there"
        messages = chat_service._parse_chat_history(history)

        assert len(messages) == 2
        assert messages[0]["role"] == "user"
        assert messages[0]["content"] == "hello"
        assert messages[1]["role"] == "assistant"
        assert messages[1]["content"] == "hi there"

    def test_parse_user_assistant(self, chat_service):
        history = "User: question\nAssistant: answer"
        messages = chat_service._parse_chat_history(history)

        assert len(messages) == 2
        assert messages[0]["role"] == "user"
        assert messages[1]["role"] == "assistant"

    def test_parse_multiline(self, chat_service):
        history = "User: line1\nline2\nAI: reply"
        messages = chat_service._parse_chat_history(history)

        assert len(messages) == 2
        assert "line1" in messages[0]["content"]
        assert "line2" in messages[0]["content"]

    def test_parse_empty(self, chat_service):
        messages = chat_service._parse_chat_history("")
        assert messages == []

    def test_parse_only_user(self, chat_service):
        history = "User: only user message"
        messages = chat_service._parse_chat_history(history)

        assert len(messages) == 1
        assert messages[0]["role"] == "user"

    def test_parse_russian_user(self, chat_service):
        history = "Пользователь: привет\nAI: здравствуй"
        messages = chat_service._parse_chat_history(history)

        assert len(messages) == 2
        assert messages[0]["role"] == "user"
        assert messages[1]["role"] == "assistant"


# ---------------------------------------------------------------------------
# Test _t (translation)
# ---------------------------------------------------------------------------


class TestTranslation:
    """Test translation helper."""

    def test_translate_with_manager(self, chat_service):
        chat_service.language_manager = MagicMock()
        chat_service.language_manager.get.return_value = "Translated"

        result = chat_service._t("some.key")
        assert result == "Translated"

    def test_translate_without_manager(self, chat_service):
        chat_service.language_manager = None
        result = chat_service._t("fallback.key")
        assert result == "fallback.key"

    def test_translate_with_format(self, chat_service):
        chat_service.language_manager = MagicMock()
        chat_service.language_manager.get.return_value = "Saved {name}"

        result = chat_service._t("session.saved_body", name="test")
        assert result == "Saved test"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
