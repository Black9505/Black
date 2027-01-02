"""Chat session manager for BLACK AI DEV TEAM.

Provides session saving, loading, and management for AI Chat.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class ChatSessionManager:
    """Manages chat sessions with save, load, and list capabilities."""

    def __init__(self, data_root: Path):
        self.data_root = data_root.resolve()
        self.sessions_dir = self.data_root / "chat_sessions"
        self.sessions_dir.mkdir(parents=True, exist_ok=True)

    def save_session(self, name: str, messages: list[dict[str, Any]]) -> dict[str, Any]:
        """Save a chat session to disk.

        Args:
            name: Session name.
            messages: List of message dicts with 'role' and 'content'.

        Returns:
            dict with 'success' status and 'path' or 'error'.
        """
        if not isinstance(name, str) or not name.strip():
            name = f"Session_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in name)
        filename = f"{safe_name}_{timestamp}.json"
        filepath = self.sessions_dir / filename

        session = {
            "name": name.strip(),
            "created": timestamp,
            "message_count": len(messages),
            "messages": messages,
        }

        try:
            filepath.write_text(
                json.dumps(session, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            return {
                "success": True,
                "path": str(filepath),
                "name": name.strip(),
                "message_count": len(messages),
            }
        except Exception as error:
            logger.error("Failed to save session: %s", error)
            return {
                "success": False,
                "error": str(error),
            }

    def load_session(self, filepath: Path) -> dict[str, Any]:
        """Load a chat session from disk.

        Args:
            filepath: Path to the session JSON file.

        Returns:
            dict with 'success' status and 'session' data or 'error'.
        """
        try:
            if not filepath.exists():
                return {
                    "success": False,
                    "error": f"Session file not found: {filepath}",
                }

            data = json.loads(filepath.read_text(encoding="utf-8"))
            return {
                "success": True,
                "session": data,
                "name": data.get("name", filepath.stem),
                "message_count": data.get("message_count", len(data.get("messages", []))),
            }
        except json.JSONDecodeError as error:
            logger.error("Failed to parse session file: %s", error)
            return {
                "success": False,
                "error": f"Invalid session file: {error}",
            }
        except Exception as error:
            logger.error("Failed to load session: %s", error)
            return {
                "success": False,
                "error": str(error),
            }

    def list_sessions(self) -> list[dict[str, Any]]:
        """List all saved chat sessions.

        Returns:
            List of session info dicts sorted by date (newest first).
        """
        sessions = []

        try:
            for filepath in sorted(
                self.sessions_dir.glob("*.json"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            ):
                try:
                    data = json.loads(filepath.read_text(encoding="utf-8"))
                    sessions.append(
                        {
                            "name": data.get("name", filepath.stem),
                            "created": data.get("created", ""),
                            "message_count": data.get("message_count", 0),
                            "path": str(filepath),
                            "file_size": filepath.stat().st_size,
                        }
                    )
                except (json.JSONDecodeError, OSError):
                    continue
        except Exception as error:
            logger.error("Failed to list sessions: %s", error)

        return sessions

    def delete_session(self, filepath: Path) -> dict[str, Any]:
        """Delete a session file.

        Args:
            filepath: Path to the session JSON file.

        Returns:
            dict with 'success' status.
        """
        try:
            # Resolve to absolute path and verify it's within sessions_dir (path traversal protection)
            filepath = Path(filepath).resolve()
            sessions_dir = self.sessions_dir.resolve()

            if not str(filepath).startswith(str(sessions_dir)):
                logger.warning("Path traversal attempt blocked: %s (outside %s)", filepath, sessions_dir)
                return {
                    "success": False,
                    "error": "Access denied: path outside sessions directory",
                }

            if not filepath.exists():
                return {
                    "success": False,
                    "error": f"Session file not found: {filepath}",
                }

            filepath.unlink()
            return {
                "success": True,
                "message": f"Session deleted: {filepath.name}",
            }
        except Exception as error:
            logger.error("Failed to delete session: %s", error)
            return {
                "success": False,
                "error": str(error),
            }

    def clear_all_sessions(self) -> dict[str, Any]:
        """Delete all saved sessions.

        Returns:
            dict with 'success' status and 'deleted_count'.
        """
        deleted = 0
        try:
            for filepath in self.sessions_dir.glob("*.json"):
                try:
                    filepath.unlink()
                    deleted += 1
                except OSError:
                    continue
        except Exception as error:
            return {
                "success": False,
                "error": str(error),
                "deleted_count": deleted,
            }

        return {
            "success": True,
            "deleted_count": deleted,
            "message": f"Deleted {deleted} sessions",
        }

    def get_session_stats(self) -> dict[str, Any]:
        """Get statistics about saved sessions.

        Returns:
            dict with session statistics.
        """
        sessions = self.list_sessions()
        total_messages = sum(s.get("message_count", 0) for s in sessions)

        return {
            "total_sessions": len(sessions),
            "total_messages": total_messages,
            "sessions": sessions,
        }
