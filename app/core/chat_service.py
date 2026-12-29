"""Chat service — handles all chat and session-related operations.

This service encapsulates chat session management logic extracted from MainWindow.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import QMessageBox

logger = logging.getLogger(__name__)


class ChatService:
    """Service class handling chat and session operations.
    
    Responsibilities:
    - Chat session saving, loading, and deletion
    - Session list management
    - Chat history parsing
    """

    def __init__(self, session_manager=None, language_manager=None) -> None:
        self.session_manager = session_manager
        self.language_manager = language_manager

    # ------------------------------------------------------------------ #
    # SESSION MANAGEMENT
    # ------------------------------------------------------------------ #

    def save_session(self, chat_history: str, session_name: str) -> dict:
        """Save current chat history as a session.
        
        Returns dict with success status and message.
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
                "message": self._t("session.saved_body").format(
                    name=session_name.strip(),
                    count=len(messages)
                ),
            }
        else:
            return {
                "success": False,
                "error": f"Failed to save session:\n{result.get('error', 'Unknown error')}",
            }

    def load_session(self, session_path: Path) -> dict:
        """Load a session and return its history text.
        
        Returns dict with success status and history text.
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

    def delete_session(self, session_path: Path) -> dict:
        """Delete a session.
        
        Returns dict with success status and message.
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
        
        Returns list of session dicts.
        """
        if self.session_manager is None:
            return []

        try:
            return self.session_manager.list_sessions()
        except Exception as error:
            logger.error("Failed to list sessions: %s", error)
            return []

    # ------------------------------------------------------------------ #
    # CHAT HISTORY PARSING
    # ------------------------------------------------------------------ #

    def _parse_chat_history(self, history_text: str) -> list[dict]:
        """Parse chat history text into structured messages.
        
        Handles formats:
        - "User: message" / "Пользователь: message"
        - "AI: message" / "Assistant: message"
        """
        messages = []
        lines = history_text.split('\n')
        current_role = None
        current_content = []

        for line in lines:
            if line.startswith('User:') or line.startswith('Пользователь:'):
                if current_role and current_content:
                    messages.append({
                        "role": current_role,
                        "content": '\n'.join(current_content).strip(),
                    })
                current_role = "user"
                current_content = [line.split(':', 1)[1].strip() if ':' in line else '']
            elif line.startswith('AI:') or line.startswith('Assistant:'):
                if current_role and current_content:
                    messages.append({
                        "role": current_role,
                        "content": '\n'.join(current_content).strip(),
                    })
                current_role = "assistant"
                current_content = [line.split(':', 1)[1].strip() if ':' in line else '']
            elif current_role:
                current_content.append(line)

        if current_role and current_content:
            messages.append({
                "role": current_role,
                "content": '\n'.join(current_content).strip(),
            })

        return messages

    # ------------------------------------------------------------------ #
    # HELPERS
    # ------------------------------------------------------------------ #

    def _t(self, key: str, **kwargs) -> str:
        """Translate a key using language manager, fallback to key."""
        if self.language_manager:
            return self.language_manager.get(key, key).format(**kwargs)
        return key.format(**kwargs) if kwargs else key
