"""Chat service - handles all chat and session-related operations.

This service encapsulates chat session management logic extracted from MainWindow.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class ChatService:
    """Service class handling chat and session operations.

    Responsibilities:
    - Chat session saving, loading, and deletion
    - Session list management
    - Chat history parsing

    Parameters
    ----------
    session_manager : Any, optional
        A session manager object with ``save_session``, ``load_session``,
        ``delete_session``, and ``list_sessions`` methods.
    language_manager : Any, optional
        A language manager with a ``get(key, fallback)`` method for
        internationalization support.
    """

    session_manager: Any
    language_manager: Any

    def __init__(self, session_manager: Any = None, language_manager: Any = None) -> None:
        """Initialize the ChatService.

        Parameters
        ----------
        session_manager : Any, optional
            A session manager object.
        language_manager : Any, optional
            An i18n language manager.
        """
        self.session_manager = session_manager
        self.language_manager = language_manager

    # ------------------------------------------------------------------ #
    # SESSION MANAGEMENT
    # ------------------------------------------------------------------ #

    def save_session(self, chat_history: str, session_name: str) -> dict[str, Any]:
        """Save current chat history as a session.

        Parses the raw chat history text into structured messages and
        delegates to the session manager for persistence.

        Parameters
        ----------
        chat_history : str
            Raw chat history text (e.g. ``"User: hello\\nAI: hi"``).
        session_name : str
            Human-readable name for the session.

        Returns
        -------
        dict
            Dictionary with keys:
            - ``"success"`` (bool): Whether the save succeeded.
            - ``"message"`` (str): Success message, or ``"error"`` (str) on failure.
        """
        if self.session_manager is None:
            return {
                "success": False,
                "error": self._t("session.manager_not_available"),
            }

        if not chat_history.strip():
            return {
                "success": False,
                "error": self._t("session.no_history_body"),
            }

        # Parse messages from history
        messages = self._parse_chat_history(chat_history)

        if not messages:
            messages = [
                {"role": "user", "content": chat_history[:1000]},
            ]

        result = self.session_manager.save_session(session_name.strip(), messages)

        if result.get("success"):
            return {
                "success": True,
                "message": self._t("session.saved_body").format(name=session_name.strip(), count=len(messages)),
            }
        else:
            return {
                "success": False,
                "error": f"Failed to save session:\n{result.get('error', 'Unknown error')}",
            }

    def load_session(self, session_path: Path) -> dict[str, Any]:
        """Load a session and return its history text.

        Parameters
        ----------
        session_path : Path
            Path to the session JSON file.

        Returns
        -------
        dict
            Dictionary with keys:
            - ``"success"`` (bool): Whether the load succeeded.
            - ``"history"`` (str): Formatted history text, or ``"error"`` (str) on failure.
            - ``"session_name"`` (str): The loaded session name.
            - ``"message_count"`` (int): Number of messages in the session.
        """
        if self.session_manager is None:
            return {
                "success": False,
                "error": self._t("session.manager_not_available"),
            }

        result = self.session_manager.load_session(session_path)

        if result.get("success"):
            session_data = result.get("session", {})
            messages = session_data.get("messages", [])

            # Build history text
            history = f"SESSION: {session_data.get('name', 'Unknown')}\n"
            history += f"MESSAGES: {len(messages)}\n"
            history += "=" * 50 + "\n\n"

            for msg in messages:
                role = msg.get("role", "unknown").upper()
                content = msg.get("content", "")
                history += f"{role}:\n{content}\n\n"

            return {
                "success": True,
                "history": history,
                "session_name": session_data.get("name", ""),
                "message_count": len(messages),
            }
        else:
            return {
                "success": False,
                "error": f"Failed to load session:\n{result.get('error', 'Unknown error')}",
            }

    def delete_session(self, session_path: Path) -> dict[str, Any]:
        """Delete a session.

        Parameters
        ----------
        session_path : Path
            Path to the session JSON file to delete.

        Returns
        -------
        dict
            Dictionary with keys:
            - ``"success"`` (bool): Whether the deletion succeeded.
            - ``"message"`` (str): Success message, or ``"error"`` (str) on failure.
        """
        if self.session_manager is None:
            return {
                "success": False,
                "error": self._t("session.manager_not_available"),
            }

        result = self.session_manager.delete_session(session_path)

        if result.get("success"):
            return {
                "success": True,
                "message": self._t("session.deleted_body"),
            }
        else:
            return {
                "success": False,
                "error": f"Failed to delete session:\n{result.get('error', 'Unknown error')}",
            }

    def list_sessions(self) -> list[dict]:
        """List all available sessions.

        Returns
        -------
        list[dict]
            A list of session dictionaries. Returns an empty list if the
            session manager is not available or an error occurs.
        """
        if self.session_manager is None:
            return []

        try:
            return self.session_manager.list_sessions()
        except (OSError, RuntimeError, PermissionError) as error:
            logger.error("Failed to list sessions: %s", error)
            return []

    # ------------------------------------------------------------------ #
    # CHAT HISTORY PARSING
    # ------------------------------------------------------------------ #

    def _parse_chat_history(self, history_text: str) -> list[dict[str, str]]:
        """Parse chat history text into structured messages.

        Recognised formats:
        - ``"User: message"`` / ``"Пользователь: message"``
        - ``"AI: message"`` / ``"Assistant: message"``

        Empty lines between messages are ignored and not included in content.

        Parameters
        ----------
        history_text : str
            Raw chat history text.

        Returns
        -------
        list[dict[str, str]]
            A list of ``{"role": str, "content": str}`` dictionaries.
        """
        messages = []
        lines = history_text.split("\n")
        current_role = None
        current_content = []

        for line in lines:
            # Skip empty lines — they are just visual separators in the UI
            if not line.strip():
                continue

            if line.startswith("User:") or line.startswith("Пользователь:"):
                if current_role and current_content:
                    messages.append(
                        {
                            "role": current_role,
                            "content": "\n".join(current_content).strip(),
                        }
                    )
                current_role = "user"
                current_content = [line.split(":", 1)[1].strip() if ":" in line else ""]
            elif line.startswith("AI:") or line.startswith("Assistant:"):
                if current_role and current_content:
                    messages.append(
                        {
                            "role": current_role,
                            "content": "\n".join(current_content).strip(),
                        }
                    )
                current_role = "assistant"
                current_content = [line.split(":", 1)[1].strip() if ":" in line else ""]
            elif current_role:
                current_content.append(line)

        if current_role and current_content:
            messages.append(
                {
                    "role": current_role,
                    "content": "\n".join(current_content).strip(),
                }
            )

        return messages

    # ------------------------------------------------------------------ #
    # HELPERS
    # ------------------------------------------------------------------ #

    def _t(self, key: str, **kwargs: Any) -> str:
        """Translate a key using the language manager, falling back to the key itself.

        Parameters
        ----------
        key : str
            Translation key (e.g. ``"session.saved_body"``).
        **kwargs
            Format arguments for the translated string.

        Returns
        -------
        str
            The translated string, or *key* if no translation is available.
        """
        if self.language_manager:
            return self.language_manager.get(key, key).format(**kwargs)
        return key.format(**kwargs) if kwargs else key
