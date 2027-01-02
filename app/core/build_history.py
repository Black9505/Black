"""Build history service — track, list, and rollback EXE builds.

Provides persistent build history with rollback capability.
"""

from __future__ import annotations

import json
import logging
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

__all__ = ["BuildHistoryService", "BuildRecord", "BuildHistoryError"]


class BuildHistoryError(Exception):
    """Raised when a build history operation fails."""


class BuildRecord:
    """Metadata about a single build."""

    def __init__(
        self,
        project_name: str,
        app_name: str,
        timestamp: datetime,
        build_id: str,
        entry_file: str = "main.py",
        onefile: bool = True,
        windowed: bool = True,
        output_dir: Path | None = None,
        success: bool = True,
        error: str = "",
        size_bytes: int = 0,
    ):
        self.project_name = project_name
        self.app_name = app_name
        self.timestamp = timestamp
        self.build_id = build_id
        self.entry_file = entry_file
        self.onefile = onefile
        self.windowed = windowed
        self.output_dir = output_dir
        self.success = success
        self.error = error
        self.size_bytes = size_bytes

    @property
    def size_mb(self) -> float:
        return round(self.size_bytes / (1024 * 1024), 2)

    @property
    def name(self) -> str:
        return f"{self.app_name} — {self.timestamp.strftime('%Y-%m-%d %H:%M')}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_name": self.project_name,
            "app_name": self.app_name,
            "timestamp": self.timestamp.isoformat(),
            "build_id": self.build_id,
            "entry_file": self.entry_file,
            "onefile": self.onefile,
            "windowed": self.windowed,
            "output_dir": str(self.output_dir) if self.output_dir else "",
            "success": self.success,
            "error": self.error,
            "size_bytes": self.size_bytes,
            "size_mb": self.size_mb,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BuildRecord:
        return cls(
            project_name=data["project_name"],
            app_name=data["app_name"],
            timestamp=datetime.fromisoformat(data["timestamp"]),
            build_id=data["build_id"],
            entry_file=data.get("entry_file", "main.py"),
            onefile=data.get("onefile", True),
            windowed=data.get("windowed", True),
            output_dir=Path(data["output_dir"]) if data.get("output_dir") else None,
            success=data.get("success", True),
            error=data.get("error", ""),
            size_bytes=data.get("size_bytes", 0),
        )


class BuildHistoryService:
    """Manages build history with rollback capability.

    Features:
    - Track all builds with metadata
    - List builds sorted by time
    - Rollback to any previous build
    - Persistent history stored in JSON
    """

    HISTORY_FILE = "build_history.json"

    def __init__(self, data_dir: Path, max_records: int = 50) -> None:
        self.data_dir = data_dir
        self.max_records = max_records
        self.history_file = data_dir / self.HISTORY_FILE
        self.history_file.parent.mkdir(parents=True, exist_ok=True)
        self._records: list[BuildRecord] = []
        self._load_history()

    def _load_history(self) -> None:
        """Load build history from disk."""
        if not self.history_file.exists():
            return
        try:
            data = json.loads(self.history_file.read_text(encoding="utf-8"))
            self._records = [BuildRecord.from_dict(record) for record in data.get("builds", [])]
            logger.info("Loaded %d build records", len(self._records))
        except Exception as exc:
            logger.warning("Failed to load build history: %s", exc)
            self._records = []

    def _save_history(self) -> None:
        """Persist build history to disk."""
        try:
            data = {"builds": [r.to_dict() for r in self._records]}
            self.history_file.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception as exc:
            logger.error("Failed to save build history: %s", exc)

    def add_record(self, record: BuildRecord) -> None:
        """Add a build record and enforce retention."""
        self._records.append(record)
        self._records.sort(key=lambda r: r.timestamp, reverse=True)
        # Enforce max records
        if len(self._records) > self.max_records:
            self._records = self._records[:self.max_records]
        self._save_history()

    def list_records(self, project_name: str | None = None) -> list[BuildRecord]:
        """List build records, optionally filtered by project."""
        if project_name:
            return [r for r in self._records if r.project_name == project_name]
        return list(self._records)

    def get_latest(self, project_name: str | None = None) -> BuildRecord | None:
        """Get the most recent build record."""
        records = self.list_records(project_name)
        return records[0] if records else None

    def rollback_to(self, record: BuildRecord, target_dir: Path) -> bool:
        """Rollback to a previous build by copying its output files.

        Parameters
        ----------
        record : BuildRecord
            The build to rollback to.
        target_dir : Path
            Directory where files will be restored (usually dist/{project}).

        Returns
        -------
        bool
            True on success.
        """
        if not record.output_dir or not record.output_dir.exists():
            logger.error("Rollback source not found: %s", record.output_dir)
            return False

        target_dir.mkdir(parents=True, exist_ok=True)

        try:
            # Remove current build files
            for item in target_dir.iterdir():
                if item.is_file():
                    item.unlink()
                elif item.is_dir():
                    shutil.rmtree(item)

            # Copy rollback build files
            for item in record.output_dir.iterdir():
                shutil.copy2(item, target_dir)

            logger.info("Rollback completed: %s -> %s", record.build_id, target_dir)
            return True

        except Exception as exc:
            logger.error("Rollback failed: %s", exc)
            return False

    def delete_record(self, record: BuildRecord) -> bool:
        """Delete a build record (and optionally its files)."""
        try:
            self._records = [r for r in self._records if r.build_id != record.build_id]
            self._save_history()
            return True
        except Exception as exc:
            logger.error("Failed to delete build record: %s", exc)
            return False
