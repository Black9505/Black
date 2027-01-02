"""Full-text search across project files.

Provides fast recursive search with Ctrl+Shift+F shortcut.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from threading import Lock
from typing import Any

from PySide6.QtCore import QThread, Signal

logger = logging.getLogger(__name__)

__all__ = ["FullTextSearchWorker", "SEARCH_IGNORE_DIRS", "SEARCH_IGNORE_FILES"]

SEARCH_IGNORE_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".pytest_cache", ".mypy_cache"}
SEARCH_IGNORE_FILES = {".DS_Store", "Thumbs.db"}


class FullTextSearchWorker(QThread):
    """Worker thread that performs full-text search."""

    result_found = Signal(dict)  # {file, line_number, line_text, match_text}
    search_complete = Signal(int)  # total_matches

    def __init__(self, search_dir: Path, query: str, case_sensitive: bool = False, max_results: int = 1000):
        super().__init__()
        self.search_dir = search_dir
        self.query = query
        self.case_sensitive = case_sensitive
        self.max_results = max_results
        self._cancelled = False
        self._lock = Lock()

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True

    def is_cancelled(self) -> bool:
        with self._lock:
            return self._cancelled

    def run(self) -> None:
        total_matches = 0
        try:
            pattern = re.compile(re.escape(self.query), 0 if self.case_sensitive else re.IGNORECASE)
        except re.error as exc:
            logger.warning("Invalid regex for search: %s", exc)
            self.search_complete.emit(0)
            return

        for root, dirs, files in self._walk_safe(self.search_dir):
            if self.is_cancelled():
                break

            for fname in sorted(files):
                if self.is_cancelled():
                    break
                if fname in SEARCH_IGNORE_FILES:
                    continue

                fpath = root / fname
                try:
                    if fpath.stat().st_size > 10 * 1024 * 1024:  # Skip >10MB
                        continue
                    text = fpath.read_text(encoding="utf-8", errors="ignore")
                except (OSError, UnicodeDecodeError):
                    continue

                for line_no, line_text in enumerate(text.splitlines(), 1):
                    if self.is_cancelled():
                        break
                    if pattern.search(line_text):
                        total_matches += 1
                        self.result_found.emit({
                            "file": str(fpath.relative_to(self.search_dir)),
                            "line_number": line_no,
                            "line_text": line_text.strip(),
                            "match_text": pattern.search(line_text).group(),
                        })
                        if total_matches >= self.max_results:
                            self._cancelled = True
                            break

        self.search_complete.emit(total_matches)

    @staticmethod
    def _walk_safe(root: Path):
        """Walk directory, skipping ignored directories."""
        for current, dirs, files in __import__("os").walk(root, topdown=True, followlinks=False):
            dirs[:] = [d for d in dirs if d not in SEARCH_IGNORE_DIRS and not Path(current, d).is_symlink()]
            yield Path(current), dirs, files
