"""Git diff viewer — visualize changes before commit.

Provides a dialog showing staged/unstaged changes with file-by-file breakdown.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from app.core._path_utils import validate_project_path

logger = logging.getLogger(__name__)

__all__ = ["GitDiffViewer"]


class GitDiffViewer:
    """Displays git diff output in a readable format."""

    @staticmethod
    def get_diff(project_dir: Path, staged: bool = False) -> list[dict[str, Any]]:
        """Get diff for a project directory.

        Returns list of dicts with file, status, and diff content.
        """
        try:
            import subprocess
        except ImportError:
            return []

        try:
            validate_project_path(project_dir)
        except (ValueError, FileNotFoundError) as error:
            logger.warning("Invalid project path for git diff: %s", error)
            return []

        cmd = ["git", "diff", "--staged", "--stat"] if staged else ["git", "diff", "--stat"]

        try:
            result = subprocess.run(
                cmd,
                cwd=str(project_dir),
                capture_output=True,
                text=True,
                timeout=10,
            )

            if result.returncode != 0:
                logger.warning("Git diff failed: %s", result.stderr)
                return []

            return GitDiffViewer._parse_diff(result.stdout)

        except subprocess.TimeoutExpired:
            logger.error("Git diff timed out")
            return []
        except Exception as exc:
            logger.error("Git diff error: %s", exc)
            return []

    @staticmethod
    def _parse_diff(output: str) -> list[dict[str, Any]]:
        """Parse git diff --stat output."""
        changes: list[dict[str, Any]] = []

        for line in output.strip().splitlines():
            if not line.strip():
                continue

            # Parse: " path/to/file | N ++++---- "
            parts = line.split("|")
            if len(parts) != 2:
                continue

            file_part = parts[0].strip()
            stats_part = parts[1].strip()

            # Extract status
            status = "modified"
            if "+++" in stats_part and "---" not in stats_part:
                status = "added"
            elif "---" in stats_part and "+++" not in stats_part:
                status = "deleted"

            changes.append({
                "file": file_part,
                "status": status,
                "stats": stats_part,
            })

        return changes

    @staticmethod
    def get_file_diff(project_dir: Path, filename: str, staged: bool = False) -> str:
        """Get detailed diff for a specific file."""
        try:
            import subprocess
        except ImportError:
            return ""

        try:
            validate_project_path(project_dir)
        except (ValueError, FileNotFoundError) as error:
            logger.warning("Invalid project path for git file diff: %s", error)
            return f"Error: {error}"

        cmd = ["git", "diff", "--staged", "--"] if staged else ["git", "diff", "--"]
        cmd.append(filename)

        try:
            result = subprocess.run(
                cmd,
                cwd=str(project_dir),
                capture_output=True,
                text=True,
                timeout=10,
            )

            return result.stdout if result.returncode == 0 else f"Error: {result.stderr}"

        except subprocess.TimeoutExpired:
            return "Error: Timed out"
        except Exception as exc:
            return f"Error: {exc}"
