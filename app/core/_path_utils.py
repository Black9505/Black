"""Path safety utilities for Windows sandbox operations."""
from __future__ import annotations

import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)


def _is_junction(path: Path) -> bool:
    """Check if path is a Windows directory junction.

    Path.is_junction() was added in Python 3.13. This helper provides
    the same check for Python 3.10–3.12.
    """
    if not path.is_symlink():
        return False
    try:
        target = path.resolve()
    except (OSError, ValueError):
        return False
    return target.is_dir()


def _is_link(path: Path) -> bool:
    """Return ``True`` if *path* is a symlink or junction."""
    if path.is_symlink():
        return True
    if hasattr(Path, "is_junction") and path.is_junction():
        return True
    if not hasattr(Path, "is_junction") and _is_junction(path):
        return True
    return False


def _assert_not_link(path: Path, context: str = "") -> None:
    """Raise ``ValueError`` if *path* is a symlink or junction."""
    if _is_link(path):
        msg = f"Symlink or junction is not allowed"
        if context:
            msg += f": {context}"
        msg += f": {path}"
        raise ValueError(msg)


__all__ = ["_is_junction", "_is_link", "_assert_not_link"]
