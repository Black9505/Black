"""Centralized path and environment utilities for BLACK AI DEV TEAM.

This module provides a single source of truth for:
- Detecting whether the app is running as a frozen (PyInstaller) binary
- Resolving APP_ROOT in both frozen and development modes
- Building consistent paths to data, projects, config directories
- Windows path safety (symlinks, junctions)
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Iterator

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Frozen / development detection
# ---------------------------------------------------------------------------

_IS_FROZEN: bool = getattr(sys, "frozen", False)

# Resolve once at module import time - all other modules import from here.
if _IS_FROZEN:
    # When bundled with PyInstaller, sys.executable points to the .exe
    # The app package lives inside the _internal or same directory.
    APP_ROOT: Path = Path(sys.executable).resolve().parent
else:
    # Development mode: app/ is a sub-package of the project root.
    # __file__ is .../app/core/_path_utils.py -> parent.parent.parent = project root.
    APP_ROOT: Path = Path(__file__).resolve().parent.parent.parent

# ---------------------------------------------------------------------------
# Derived standard directories (relative to APP_ROOT)
# ---------------------------------------------------------------------------

DATA_DIR: Path = APP_ROOT / "data"
PROJECTS_DIR: Path = APP_ROOT / "projects"
CONFIG_DIR: Path = APP_ROOT / "config"
LOGS_DIR: Path = APP_ROOT / "logs"
BACKUPS_DIR: Path = DATA_DIR / "backups"
TRANSLATIONS_DIR: Path = DATA_DIR / "translations"
CHAT_SESSIONS_DIR: Path = DATA_DIR / "chat_sessions"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def is_frozen() -> bool:
    """Return ``True`` if the application is running as a frozen binary."""
    return _IS_FROZEN


def get_app_root() -> Path:
    """Return the project root directory (APP_ROOT).

    Returns
    -------
    Path
        The absolute path to the project root directory.
    """
    return APP_ROOT


def get_data_dir() -> Path:
    """Return the data directory path.

    The data directory stores application settings, chat sessions,
    backups, translations, and other persistent runtime data.

    Returns
    -------
    Path
        The absolute path to the ``data`` directory (``<APP_ROOT>/data``).
    """
    return DATA_DIR


def get_projects_dir() -> Path:
    """Return the projects directory path.

    Projects directory stores all AI-generated project directories.

    Returns
    -------
    Path
        The absolute path to the ``projects`` directory (``<APP_ROOT>/projects``).
    """
    return PROJECTS_DIR


def ensure_dirs() -> None:
    """Create all standard directories if they don't exist.

    Call this early in the application startup (both frozen and dev modes).
    """
    for directory in (DATA_DIR, PROJECTS_DIR, CONFIG_DIR, LOGS_DIR, BACKUPS_DIR, TRANSLATIONS_DIR, CHAT_SESSIONS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def app_resource(relative: str) -> Path:
    """Resolve a path relative to APP_ROOT.

    Parameters
    ----------
    relative : str
        A path component relative to APP_ROOT (e.g. ``"data/translations"``).

    Returns
    -------
    Path
        The absolute path.

    Examples
    --------
    >>> app_resource("data/translations/app.json")
    Path(".../app/data/translations/app.json")
    """
    return APP_ROOT / relative


def resource_path(relative: str) -> Path:
    """Alias for :func:`app_resource` - kept for backwards compatibility.

    Parameters
    ----------
    relative : str
        A path component relative to APP_ROOT (e.g. ``"data/translations"``).

    Returns
    -------
    Path
        The absolute path.
    """
    return app_resource(relative)


# ---------------------------------------------------------------------------
# sys.path management (development mode only)
# ---------------------------------------------------------------------------


def setup_sys_path() -> None:
    """Add project directories to ``sys.path`` in development mode.

    This is a no-op when running as a frozen binary because the bundled
    environment already has all packages on the import path.
    """
    if _IS_FROZEN:
        return

    _app_dir = APP_ROOT / "app"
    _core_dir = _app_dir / "core"
    _agents_dir = _app_dir / "agents"
    _ui_dir = _app_dir / "ui"
    _worker_dir = _app_dir / "worker"

    for directory in (APP_ROOT, _app_dir, _core_dir, _agents_dir, _ui_dir, _worker_dir):
        path_str = str(directory)
        if path_str not in sys.path:
            sys.path.insert(0, path_str)


# ---------------------------------------------------------------------------
# Windows path safety utilities (moved from legacy _path_utils)
# ---------------------------------------------------------------------------


def _is_junction(path: Path) -> bool:
    """Check if *path* is a Windows directory junction.

    ``Path.is_junction()`` was added in Python 3.13. This helper provides
    the same check for Python 3.10-3.12.

    Parameters
    ----------
    path : Path
        The path to check.

    Returns
    -------
    bool
        ``True`` if *path* is a directory junction, ``False`` otherwise.
    """
    if not path.is_symlink():
        return False
    try:
        target = path.resolve()
    except (OSError, ValueError):
        return False
    return target.is_dir()


def _is_link(path: Path) -> bool:
    """Return ``True`` if *path* is a symlink or junction.

    Parameters
    ----------
    path : Path
        The path to check.

    Returns
    -------
    bool
        ``True`` if *path* is a symlink or junction, ``False`` otherwise.
    """
    if path.is_symlink():
        return True
    if hasattr(Path, "is_junction") and path.is_junction():
        return True
    if not hasattr(Path, "is_junction") and _is_junction(path):
        return True
    return False


def _assert_not_link(path: Path, context: str = "") -> None:
    """Raise ``ValueError`` if *path* is a symlink or junction.

    Parameters
    ----------
    path : Path
        The path to validate.
    context : str, optional
        Additional context to include in the error message.

    Raises
    ------
    ValueError
        If *path* is a symlink or junction.
    """
    if _is_link(path):
        msg = "Symlink or junction is not allowed"
        if context:
            msg += f": {context}"
        msg += f": {path}"
        raise ValueError(msg)


def iter_files_safe(root: Path) -> Iterator[Path]:
    """Yield files under *root* without following symlinks or junctions.

    Parameters
    ----------
    root : Path
        Root directory to walk.

    Yields
    ------
    Path
        Absolute paths to regular files.
    """
    pending = [Path(root)]

    while pending:
        directory = pending.pop()

        if _is_link(directory):
            continue

        try:
            entries = list(directory.iterdir())
        except OSError:
            continue

        for entry in entries:
            try:
                if _is_link(entry):
                    continue

                if entry.is_dir():
                    pending.append(entry)
                elif entry.is_file():
                    yield entry
            except OSError:
                continue


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------

__all__ = [
    # Path resolution
    "APP_ROOT",
    "DATA_DIR",
    "PROJECTS_DIR",
    "CONFIG_DIR",
    "LOGS_DIR",
    "BACKUPS_DIR",
    "TRANSLATIONS_DIR",
    "CHAT_SESSIONS_DIR",
    # Frozen detection
    "_IS_FROZEN",
    "is_frozen",
    "get_app_root",
    "get_data_dir",
    "get_projects_dir",
    # Directory management
    "ensure_dirs",
    "app_resource",
    "resource_path",
    "setup_sys_path",
    # Path safety
    "_is_junction",
    "_is_link",
    "_assert_not_link",
    "iter_files_safe",
]
