"""Project diff — compare two project versions file by file.

Provides functions to walk two project directories, compute per-file
differences, and produce a structured diff report suitable for UI display.
"""

from __future__ import annotations

import logging
import os
from difflib import unified_diff
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

__all__ = [
    "ProjectDiffError",
    "ProjectDiff",
    "compare_projects",
]

_IGNORED_NAMES = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "build",
    "dist",
    "backups",
    "data",
    "logs",
    "projects",
    ".gigacode",
    ".gigacode_vsc",
}


class ProjectDiffError(ValueError):
    """Raised when project comparison fails."""


class FileDiff:
    """Represents the difference between two versions of a file."""

    def __init__(
        self,
        path: str,
        status: str,
        old_content: str = "",
        new_content: str = "",
        diff_lines: list[str] = None,
    ) -> None:
        self.path = path
        self.status = status
        self.old_content = old_content
        self.new_content = new_content
        self.diff_lines = diff_lines or []

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "status": self.status,
            "diff_lines": self.diff_lines,
            "old_content": self.old_content if self.status == "only_left" else "",
            "new_content": self.new_content if self.status == "only_right" else "",
        }


class ProjectDiff:
    """Structured diff between two project versions."""

    def __init__(
        self,
        left_name: str,
        right_name: str,
        file_diffs: list[FileDiff],
    ) -> None:
        self.left_name = left_name
        self.right_name = right_name
        self.file_diffs = file_diffs

    @property
    def modified_count(self) -> int:
        return sum(1 for d in self.file_diffs if d.status == "modified")

    @property
    def added_count(self) -> int:
        return sum(1 for d in self.file_diffs if d.status == "only_right")

    @property
    def removed_count(self) -> int:
        return sum(1 for d in self.file_diffs if d.status == "only_left")

    @property
    def identical_count(self) -> int:
        return sum(1 for d in self.file_diffs if d.status == "identical")

    def to_dict(self) -> dict[str, Any]:
        return {
            "left": self.left_name,
            "right": self.right_name,
            "file_diffs": [d.to_dict() for d in self.file_diffs],
            "modified": self.modified_count,
            "added": self.added_count,
            "removed": self.removed_count,
            "identical": self.identical_count,
        }


def _walk_files(root: Path) -> dict[str, str]:
    """Walk a directory and return {relative_path: content} for text files.

    Skips binary files, symlinks, and ignored directories.
    """
    files: dict[str, str] = {}

    if not root.is_dir():
        return files

    for current, directories, filenames in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        retained = []
        for name in directories:
            if name not in _IGNORED_NAMES:
                retained.append(name)
        directories[:] = retained

        for name in filenames:
            if name in _IGNORED_NAMES:
                continue
            file_path = current_path / name
            try:
                if file_path.is_symlink():
                    continue
                content = file_path.read_text(encoding="utf-8-sig", errors="replace")
                rel_path = str(file_path.relative_to(root))
                files[rel_path] = content
            except (OSError, UnicodeDecodeError):
                continue

    return files


def _compute_file_diff(
    rel_path: str,
    old_content: str,
    new_content: str,
) -> FileDiff:
    """Compute unified diff between two file contents."""
    old_lines = old_content.splitlines(keepends=True)
    new_lines = new_content.splitlines(keepends=True)

    diff = list(
        unified_diff(
            old_lines,
            new_lines,
            fromfile=rel_path,
            tofile=rel_path,
            lineterm="",
        )
    )

    if not diff:
        return FileDiff(path=rel_path, status="identical")

    return FileDiff(
        path=rel_path,
        status="modified",
        diff_lines=diff,
    )


def compare_projects(
    left_root: str | Path,
    right_root: str | Path,
) -> ProjectDiff:
    """Compare two project directories and return a structured diff.

    Parameters
    ----------
    left_root : str | Path
        Path to the older project directory.
    right_root : str | Path
        Path to the newer project directory.

    Returns
    -------
    ProjectDiff
        Structured diff report.

    Raises
    ------
    ProjectDiffError
        If either directory doesn't exist.
    """
    left = Path(left_root).resolve()
    right = Path(right_root).resolve()

    if not left.is_dir():
        raise ProjectDiffError(f"Left project not found: {left}")
    if not right.is_dir():
        raise ProjectDiffError(f"Right project not found: {right}")

    left_files = _walk_files(left)
    right_files = _walk_files(right)

    all_paths = set(left_files.keys()) | set(right_files.keys())
    all_paths.sort()

    file_diffs: list[FileDiff] = []

    for rel_path in all_paths:
        left_content = left_files.get(rel_path, "")
        right_content = right_files.get(rel_path, "")

        if rel_path not in left_files:
            file_diffs.append(
                FileDiff(path=rel_path, status="only_right", new_content=right_content)
            )
        elif rel_path not in right_files:
            file_diffs.append(
                FileDiff(path=rel_path, status="only_left", old_content=left_content)
            )
        else:
            file_diffs.append(
                _compute_file_diff(rel_path, left_content, right_content)
            )

    return ProjectDiff(
        left_name=left.name,
        right_name=right.name,
        file_diffs=file_diffs,
    )


def apply_diff_to_project(
    diff: ProjectDiff,
    target_root: str | Path,
    file_path: str,
    source: str = "right",
) -> bool:
    """Apply a single file's diff to a target project.

    Parameters
    ----------
    diff : ProjectDiff
        The diff report.
    target_root : str | Path
        Path to the target project directory.
    file_path : str
        Relative path of the file to apply.
    source : str
        Which source to take content from: "left" or "right".

    Returns
    -------
    bool
        True if the file was applied, False if not found.
    """
    target = Path(target_root).resolve()
    target_file = target / file_path

    file_diff = next(
        (fd for fd in diff.file_diffs if fd.path == file_path),
        None,
    )
    if file_diff is None:
        return False

    if source == "right" and file_diff.new_content:
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_text(file_diff.new_content, encoding="utf-8")
        return True

    if source == "left" and file_diff.old_content:
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_text(file_diff.old_content, encoding="utf-8")
        return True

    return False


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------

__all__ = [
    "ProjectDiffError",
    "ProjectDiff",
    "FileDiff",
    "compare_projects",
    "apply_diff_to_project",
]
