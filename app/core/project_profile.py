"""Project profiles — metadata management for AI-generated projects.

Each project directory contains a ``project.json`` file with metadata:
- ``created_at`` — ISO timestamp of project creation
- ``modified_at`` — ISO timestamp of last modification
- ``model_used`` — Ollama model used for generation
- ``tags`` — user-defined tags for filtering
- ``description`` — optional project description
- ``task`` — original task prompt
- ``version`` — project profile schema version
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

__all__ = [
    "ProjectProfileError",
    "ProjectProfile",
]

PROFILE_FILENAME: str = "project.json"
PROFILE_SCHEMA_VERSION: int = 1

_REQUIRED_PROFILE_KEYS: set[str] = {"version", "created_at", "modified_at"}


class ProjectProfileError(ValueError):
    """Raised when project profile validation fails."""


class ProjectProfile:
    """Manages metadata stored in a project's ``project.json`` file."""

    def __init__(self, project_root: str | Path) -> None:
        self.project_root = Path(project_root).resolve()
        self._profile_path = self.project_root / PROFILE_FILENAME
        self._data: dict[str, Any] = {}
        self._load()

    # ------------------------------------------------------------------
    # Load / Save
    # ------------------------------------------------------------------

    def _load(self) -> None:
        """Load profile from disk, or initialise defaults if missing."""
        if self._profile_path.exists():
            try:
                self._data = json.loads(
                    self._profile_path.read_text(encoding="utf-8")
                )
                self._validate(self._data)
            except (OSError, json.JSONDecodeError, ProjectProfileError) as exc:
                logger.warning("Failed to load profile for %s: %s", self.project_root, exc)
                self._data = self._default_data()
        else:
            self._data = self._default_data()

    @staticmethod
    def _default_data() -> dict[str, Any]:
        now = datetime.now().isoformat(timespec="seconds")
        return {
            "version": PROFILE_SCHEMA_VERSION,
            "created_at": now,
            "modified_at": now,
            "model_used": "",
            "tags": [],
            "description": "",
            "task": "",
        }

    def save(self) -> None:
        """Persist the current profile to disk."""
        self._data["modified_at"] = datetime.now().isoformat(timespec="seconds")
        self._profile_path.parent.mkdir(parents=True, exist_ok=True)
        self._profile_path.write_text(
            json.dumps(self._data, ensure_ascii=False, indent=4) + "\n",
            encoding="utf-8",
        )

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    @staticmethod
    def _validate(data: dict[str, Any]) -> None:
        """Validate profile structure."""
        if not isinstance(data, dict):
            raise ProjectProfileError("Profile must be a JSON object.")

        for key in _REQUIRED_PROFILE_KEYS:
            if key not in data:
                raise ProjectProfileError(f"Missing required key: {key!r}")

        if not isinstance(data.get("tags"), list):
            raise ProjectProfileError("'tags' must be a list.")

        if not isinstance(data.get("model_used"), str):
            raise ProjectProfileError("'model_used' must be a string.")

    # ------------------------------------------------------------------
    # Property accessors
    # ------------------------------------------------------------------

    @property
    def created_at(self) -> str:
        return self._data["created_at"]

    @property
    def modified_at(self) -> str:
        return self._data["modified_at"]

    @property
    def model_used(self) -> str:
        return self._data.get("model_used", "")

    @model_used.setter
    def model_used(self, value: str) -> None:
        self._data["model_used"] = value

    @property
    def tags(self) -> list[str]:
        return self._data.get("tags", [])

    def add_tag(self, tag: str) -> None:
        if tag not in self._data["tags"]:
            self._data["tags"].append(tag)

    def remove_tag(self, tag: str) -> None:
        self._data["tags"] = [t for t in self._data["tags"] if t != tag]

    @property
    def description(self) -> str:
        return self._data.get("description", "")

    @description.setter
    def description(self, value: str) -> None:
        self._data["description"] = value

    @property
    def task(self) -> str:
        return self._data.get("task", "")

    @task.setter
    def task(self, value: str) -> None:
        self._data["task"] = value

    def to_dict(self) -> dict[str, Any]:
        return dict(self._data)

    @staticmethod
    def load(project_root: str | Path) -> "ProjectProfile":
        return ProjectProfile(project_root)


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------

__all__ = [
    "PROFILE_FILENAME",
    "PROFILE_SCHEMA_VERSION",
    "ProjectProfileError",
    "ProjectProfile",
]
