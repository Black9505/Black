"""Logging configuration for BLACK AI DEV TEAM."""

from __future__ import annotations

import logging
import sys
import tempfile
from pathlib import Path
from typing import Optional

from .config import LOG_BACKUP_COUNT, LOG_MAX_BYTES, LOG_MAX_RETRIES  # noqa: F401

_MAX_BYTES = LOG_MAX_BYTES
_BACKUP_COUNT = LOG_BACKUP_COUNT
_MAX_LOG_RETRIES = LOG_MAX_RETRIES

__all__ = ["setup_logging"]


def _get_rotating_file_handler_class():
    """Return RotatingFileHandler or a fallback if unavailable."""
    try:
        from logging.handlers import RotatingFileHandler
        return RotatingFileHandler
    except ImportError:
        import logging

        class FallbackHandler(logging.FileHandler):
            """Fallback handler that ignores rotation parameters."""

            def __init__(self, filename, mode="a", encoding=None, delay=False,
                         maxBytes=0, backupCount=0):
                logging.FileHandler.__init__(self, filename, mode, encoding, delay)

        return FallbackHandler


def setup_logging(
    level: int = logging.INFO,
    log_dir: Optional[Path] = None,
) -> None:
    """Configure root logger with console and optional file handler.

    If the primary log directory is unavailable, retries up to _MAX_LOG_RETRIES
    times with fallback directories (parent, then %TEMP%).  If all fail,
    falls back to console-only logging.
    """
    RotatingFileHandler = _get_rotating_file_handler_class()

    if log_dir is None:
        log_dir = Path(__file__).resolve().parent.parent / "logs"

    # Try primary log_dir with retries and fallbacks.
    file_handler: Optional[object] = None
    candidates: list[Path] = [log_dir]

    # Add fallback directories.
    try:
        candidates.append(log_dir.parent / "logs")
    except OSError:
        pass
    try:
        candidates.append(Path(tempfile.gettempdir()) / "black_dev_team_logs")
    except OSError:
        pass

    for candidate in candidates:
        for _ in range(_MAX_LOG_RETRIES):
            try:
                candidate.mkdir(parents=True, exist_ok=True)
                # Test write access.
                test_file = candidate / ".write_test"
                test_file.write_text("ok", encoding="utf-8")
                test_file.unlink(missing_ok=True)
                log_file = candidate / "app.log"
                file_handler = RotatingFileHandler(
                    log_file,
                    maxBytes=_MAX_BYTES,
                    backupCount=_BACKUP_COUNT,
                    encoding="utf-8",
                )
                break
            except OSError:
                file_handler = None
                continue
        if file_handler is not None:
            break

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    root = logging.getLogger()
    root.setLevel(level)

    # Avoid duplicate handlers on repeated calls.
    if root.handlers:
        return

    # Console handler (always available).
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    root.addHandler(console)

    # File handler (if available).
    if file_handler is not None:
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
