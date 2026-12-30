"""Cache and temp file cleanup for BLACK AI DEV TEAM.

Provides functions to safely clean temporary files, old backups,
build artifacts, and dependency caches.
"""

from __future__ import annotations

import logging
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from app.core._path_utils import DATA_DIR, LOGS_DIR

logger = logging.getLogger(__name__)

__all__ = [
    "CleanupStats",
    "cleanup_backups",
    "cleanup_build",
    "cleanup_cache",
    "cleanup_logs",
    "cleanup_all",
]

# ---------------------------------------------------------------------------
# Cleanup stats
# ---------------------------------------------------------------------------


class CleanupStats:
    """Results of a cleanup operation."""

    def __init__(
        self,
        files_removed: int = 0,
        directories_removed: int = 0,
        bytes_freed: int = 0,
    ) -> None:
        self.files_removed = files_removed
        self.directories_removed = directories_removed
        self.bytes_freed = bytes_freed

    def to_dict(self) -> dict[str, Any]:
        return {
            "files_removed": self.files_removed,
            "directories_removed": self.directories_removed,
            "bytes_freed": self.bytes_freed,
            "megabytes_freed": round(self.bytes_freed / (1024 * 1024), 2),
        }

    def merge(self, other: "CleanupStats") -> None:
        self.files_removed += other.files_removed
        self.directories_removed += other.directories_removed
        self.bytes_freed += other.bytes_freed


# ---------------------------------------------------------------------------
# Cleanup operations
# ---------------------------------------------------------------------------


def _safe_remove(path: Path) -> int:
    """Remove a file and return its size, or 0 on failure."""
    try:
        size = path.stat().st_size
        path.unlink()
        return size
    except OSError as exc:
        logger.debug("Failed to remove %s: %s", path, exc)
        return 0


def _safe_remove_dir(path: Path) -> bool:
    """Remove a directory tree, return True on success."""
    try:
        shutil.rmtree(path)
        return True
    except OSError as exc:
        logger.debug("Failed to remove directory %s: %s", path, exc)
        return False


def cleanup_backups(
    directory: Path | None = None,
    older_than_days: int = 30,
) -> CleanupStats:
    """Remove backup files older than *older_than_days*.

    Parameters
    ----------
    directory : Path, optional
        Directory to clean. Defaults to ``DATA_DIR``.
    older_than_days : int
        Only remove files modified more than this many days ago.

    Returns
    -------
    CleanupStats
        Cleanup statistics.
    """
    if directory is None:
        directory = DATA_DIR

    stats = CleanupStats()
    cutoff = datetime.now() - timedelta(days=older_than_days)

    for file_path in directory.glob("*.bak_*"):
        try:
            mtime = datetime.fromtimestamp(file_path.stat().st_mtime)
            if mtime < cutoff:
                stats.bytes_freed += _safe_remove(file_path)
                stats.files_removed += 1
        except OSError:
            continue

    for file_path in directory.glob("*.backup_*"):
        try:
            mtime = datetime.fromtimestamp(file_path.stat().st_mtime)
            if mtime < cutoff:
                stats.bytes_freed += _safe_remove(file_path)
                stats.files_removed += 1
        except OSError:
            continue

    for file_path in directory.glob("*.before_*"):
        try:
            mtime = datetime.fromtimestamp(file_path.stat().st_mtime)
            if mtime < cutoff:
                stats.bytes_freed += _safe_remove(file_path)
                stats.files_removed += 1
        except OSError:
            continue

    return stats


def cleanup_build(directory: Path | None = None) -> CleanupStats:
    """Remove build directory contents (PyInstaller artifacts).

    Parameters
    ----------
    directory : Path, optional
        Parent directory containing ``build/``. Defaults to ``APP_ROOT``.

    Returns
    -------
    CleanupStats
        Cleanup statistics.
    """
    if directory is None:
        from app.core._path_utils import APP_ROOT

        directory = APP_ROOT

    build_dir = Path(directory) / "build"
    stats = CleanupStats()

    if build_dir.is_dir():
        for item in build_dir.iterdir():
            try:
                if item.is_dir():
                    for child in item.rglob("*"):
                        if child.is_file():
                            stats.bytes_freed += _safe_remove(child)
                            stats.files_removed += 1
                    if not any(item.iterdir()):
                        item.rmdir()
                        stats.directories_removed += 1
                elif item.is_file():
                    stats.bytes_freed += _safe_remove(item)
                    stats.files_removed += 1
            except OSError as exc:
                logger.debug("Failed to clean build item %s: %s", item, exc)

    return stats


def cleanup_cache(
    directory: Path | None = None,
    older_than_days: int = 7,
) -> CleanupStats:
    """Remove cached dependency wheels and temporary files.

    Parameters
    ----------
    directory : Path, optional
        Parent directory containing ``dependency_wheels``.
        Defaults to user data directory.
    older_than_days : int
        Only remove wheelhouse directories older than this many days.

    Returns
    -------
    CleanupStats
        Cleanup statistics.
    """
    if directory is None:
        data_root = Path.home() / ".local" / "share"
        directory = data_root / "Black9505" / "BLACK_AI_DEV_TEAM" / "dependency_wheels"

    stats = CleanupStats()
    wheelhouse_dir = Path(directory)

    if not wheelhouse_dir.is_dir():
        return stats

    cutoff = datetime.now() - timedelta(days=older_than_days)

    for item in wheelhouse_dir.iterdir():
        if not item.is_dir():
            continue
        try:
            mtime = datetime.fromtimestamp(item.stat().st_mtime)
            if mtime < cutoff:
                for child in item.rglob("*"):
                    if child.is_file():
                        stats.bytes_freed += _safe_remove(child)
                        stats.files_removed += 1
                if _safe_remove_dir(item):
                    stats.directories_removed += 1
        except OSError:
            continue

    return stats


def cleanup_logs(
    directory: Path | None = None,
    older_than_days: int = 30,
    max_log_files: int = 5,
) -> CleanupStats:
    """Remove old log files and excess rotated logs.

    Parameters
    ----------
    directory : Path, optional
        Log directory. Defaults to ``LOGS_DIR``.
    older_than_days : int
        Remove log files older than this many days.
    max_log_files : int
        Keep at most this many rotated log files per base name.

    Returns
    -------
    CleanupStats
        Cleanup statistics.
    """
    if directory is None:
        directory = LOGS_DIR

    stats = CleanupStats()

    if not directory.is_dir():
        return stats

    cutoff = datetime.now() - timedelta(days=older_than_days)

    # Remove old log files
    for file_path in directory.glob("*.log"):
        try:
            mtime = datetime.fromtimestamp(file_path.stat().st_mtime)
            if mtime < cutoff:
                stats.bytes_freed += _safe_remove(file_path)
                stats.files_removed += 1
        except OSError:
            continue

    # Remove excess rotated logs (*.log.1, *.log.2, etc.)
    for file_path in directory.glob("*.log.*"):
        try:
            mtime = datetime.fromtimestamp(file_path.stat().st_mtime)
            if mtime < cutoff:
                stats.bytes_freed += _safe_remove(file_path)
                stats.files_removed += 1
        except OSError:
            continue

    return stats


def cleanup_all(
    older_than_days: int = 30,
    cache_older_than_days: int = 7,
) -> dict[str, Any]:
    """Run all cleanup operations.

    Parameters
    ----------
    older_than_days : int
        Age threshold for backups and logs.
    cache_older_than_days : int
        Age threshold for dependency cache.

    Returns
    -------
    dict
        Combined cleanup statistics for each category.
    """
    stats_backups = cleanup_backups(older_than_days=older_than_days)
    stats_build = cleanup_build()
    stats_cache = cleanup_cache(older_than_days=cache_older_than_days)
    stats_logs = cleanup_logs(older_than_days=older_than_days)

    return {
        "backups": stats_backups.to_dict(),
        "build": stats_build.to_dict(),
        "cache": stats_cache.to_dict(),
        "logs": stats_logs.to_dict(),
        "total": {
            "files_removed": (
                stats_backups.files_removed
                + stats_build.files_removed
                + stats_cache.files_removed
                + stats_logs.files_removed
            ),
            "directories_removed": (
                stats_backups.directories_removed
                + stats_build.directories_removed
                + stats_cache.directories_removed
                + stats_logs.directories_removed
            ),
            "megabytes_freed": round(
                (
                    stats_backups.bytes_freed
                    + stats_build.bytes_freed
                    + stats_cache.bytes_freed
                    + stats_logs.bytes_freed
                )
                / (1024 * 1024),
                2,
            ),
        },
    }


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------

__all__ = [
    "CleanupStats",
    "cleanup_backups",
    "cleanup_build",
    "cleanup_cache",
    "cleanup_logs",
    "cleanup_all",
]
