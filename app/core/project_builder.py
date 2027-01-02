"""Project builder — creates and manages Python projects."""

from __future__ import annotations

import ast
import logging
import re
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

from ._path_utils import PROJECTS_DIR, _is_link, iter_files_safe, validate_project_path

__all__ = ["ProjectBuilder"]

try:
    from .git_manager import GitManager
    from .project_profile import ProjectProfile
    from .windows_safe_writer import create_project_secure
except ImportError:
    from windows_safe_writer import create_project_secure

    try:
        from git_manager import GitManager
    except ImportError:
        GitManager = None
    try:
        from project_profile import ProjectProfile
    except ImportError:
        ProjectProfile = None


class ProjectBuilder:
    def __init__(self, workspace_root: Path | str | None = None) -> None:
        workspace_candidate = Path(workspace_root or PROJECTS_DIR)

        if _is_link(workspace_candidate):
            raise ValueError("Workspace root cannot be a symlink or junction")

        self.workspace_root = workspace_candidate.resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)

        # Initialize Git manager for project repositories
        self.git_manager = None
        if GitManager is not None:
            try:
                self.git_manager = GitManager(self.workspace_root)
            except (OSError, RuntimeError) as exc:
                logger.debug("Git initialization failed for %s: %s", self.workspace_root, exc)

    def _validate_name(self, name: str) -> None:
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", name):
            raise ValueError("Project name must contain only English letters, " "numbers, _ and -")

    def _iter_project_python_files(self, root: Path) -> Any:
        """Yield Python files without entering symlinks or Windows junctions."""
        for path in iter_files_safe(root):
            if path.suffix.lower() == ".py":
                yield path

    def create_project(self, name: str, files: dict[str, str]) -> dict[str, Any]:
        self._validate_name(name)

        if not isinstance(files, dict) or not files:
            raise ValueError("Files must be a non-empty dictionary")

        # This is an early usability check only. The secure writer
        # independently creates the project with exclusive FILE_CREATE.
        root = self.workspace_root / name

        if root.exists():
            raise FileExistsError(f"Project already exists: {root}")

        safe_files = {}
        seen_paths = set()

        for relative_name, content in files.items():
            if not isinstance(relative_name, str) or not relative_name:
                raise ValueError("File name must be a non-empty string")

            relative = Path(relative_name)

            if relative.is_absolute() or relative.drive or ".." in relative.parts:
                raise ValueError(f"Unsafe file path: {relative_name}")

            if not relative.parts or relative.name in ("", ".", ".."):
                raise ValueError("Invalid file name")

            if not isinstance(content, str):
                raise TypeError(f"File content must be text: {relative_name}")

            normalized_key = relative.as_posix().casefold()

            if normalized_key in seen_paths:
                raise ValueError(f"Duplicate file path (case-insensitive): {relative_name}")

            for existing_key in seen_paths:
                if normalized_key.startswith(existing_key + "/") or existing_key.startswith(normalized_key + "/"):
                    raise ValueError(f"File path conflicts with another file path: " f"{relative_name}")

            seen_paths.add(normalized_key)
            safe_files[relative_name] = content

        # All actual filesystem creation and writes are handle-relative.
        result = create_project_secure(self.workspace_root, name, safe_files)

        # Preserve the previous public result format on Windows.
        result["path"] = str(root)
        result["files"] = [str(Path(relative_name)) for relative_name in result["files"]]

        # Initialize Git repository for the new project (non-critical)
        git_error = None
        if self.git_manager is not None:
            try:
                git_result = self.git_manager.init_repository(root)
                result["git"] = git_result
            except (OSError, RuntimeError) as git_error:
                logger.warning("Git init failed for project '%s': %s", name, git_error)
                result["git"] = {
                    "success": False,
                    "error": str(git_error),
                    "status": "error",
                }

        # Create project profile with metadata (non-critical)
        profile_error = None
        if ProjectProfile is not None:
            try:
                profile = ProjectProfile(root)
                profile.save()
                result["profile"] = {
                    "path": str(profile._profile_path),
                    "created_at": profile.created_at,
                }
            except (OSError, RuntimeError) as profile_error:
                logger.warning("Failed to create project profile for '%s': %s", name, profile_error)
                result["profile"] = {
                    "success": False,
                    "error": str(profile_error),
                }

        # If both git and profile failed, mark the project as partially created
        if git_error and profile_error:
            result["partial"] = True
            result["warnings"] = [
                f"Git init failed: {git_error}",
                f"Profile creation failed: {profile_error}",
            ]

        logger.info("Project created successfully: '%s' at %s (%d files)", name, root, len(safe_files))
        return result

    def validate_project(self, name: str) -> dict[str, Any]:
        self._validate_name(name)

        project_path = self.workspace_root / name

        if _is_link(project_path):
            raise FileNotFoundError("Project root cannot be a symlink or junction")

        root = project_path.resolve()

        if root.parent != self.workspace_root or not root.is_dir():
            raise FileNotFoundError("Project not found")

        python_files = list(self._iter_project_python_files(root))
        errors = []
        checked = 0

        for file_path in python_files:
            checked += 1

            try:
                source = file_path.read_text(encoding="utf-8-sig")
                ast.parse(source, filename=str(file_path))
            except (SyntaxError, UnicodeError) as error:
                errors.append({"file": str(file_path.relative_to(root)), "error": str(error)})

        return {"success": len(errors) == 0, "project": name, "checked_files": checked, "errors": errors}

    def save_report(self, name: str, result: dict[str, Any]) -> str:
        self._validate_name(name)

        project_path = self.workspace_root / name

        if _is_link(project_path):
            raise FileNotFoundError("Project root cannot be a symlink or junction")

        root = project_path.resolve()

        if root.parent != self.workspace_root or not root.is_dir():
            raise FileNotFoundError("Project not found")

        report = root / "validation_report.txt"

        lines = [
            "BLACK AI DEV TEAM ? VALIDATION REPORT",
            f"Project: {name}",
            f"Checked Python files: {result['checked_files']}",
            f"Status: {'SUCCESS' if result['success'] else 'FAILED'}",
            "",
        ]

        for error in result["errors"]:
            lines.append(f"FILE: {error['file']}")
            lines.append(f"ERROR: {error['error']}")
            lines.append("")

        # Write a new file in the project directory, then replace the
        # directory entry. This avoids writing through an existing
        # symlink or hard link at validation_report.txt.
        import os
        import tempfile

        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="",
                dir=str(root),
                prefix=".validation_report_",
                suffix=".tmp",
                delete=False,
            ) as temporary:
                temporary_path = Path(temporary.name)
                temporary.write("\n".join(lines))
                temporary.flush()
                os.fsync(temporary.fileno())

            os.replace(temporary_path, report)
            temporary_path = None
        finally:
            if temporary_path is not None:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    pass

        return str(report)

    def commit_changes(self, name: str, message: str) -> dict[str, Any]:
        """Commit all changes in the project.

        Args:
            name: Project name.
            message: Commit message.

        Returns:
            dict with commit result.
        """
        self._validate_name(name)

        project_path = self.workspace_root / name

        # Validate path before subprocess execution
        try:
            validate_project_path(project_path)
        except (ValueError, FileNotFoundError) as error:
            return {
                "success": False,
                "error": str(error),
                "status": "validation_failed",
            }

        if self.git_manager is None:
            logger.warning("Git manager not available for commit_changes on project '%s'", name)
            return {
                "success": False,
                "error": "Git manager not available",
                "status": "not_available",
            }

        try:
            result = self.git_manager.commit_changes(project_path, message)
            if result.get("success"):
                logger.info("Committed changes for project '%s': %s", name, message)
            return result
        except (OSError, RuntimeError, PermissionError) as error:
            logger.exception("Failed to commit changes for project '%s'", name)
            return {
                "success": False,
                "error": str(error),
                "status": "error",
            }

    def get_project_status(self, name: str) -> dict[str, Any]:
        """Get git status of the project.

        Args:
            name: Project name.

        Returns:
            dict with status information.
        """
        self._validate_name(name)

        project_path = self.workspace_root / name

        # Validate path before subprocess execution
        try:
            validate_project_path(project_path)
        except (ValueError, FileNotFoundError) as error:
            return {"is_repo": False, "has_changes": False, "error": str(error)}

        if self.git_manager is None:
            return {"is_repo": False, "has_changes": False}

        try:
            return self.git_manager.get_status(project_path)
        except (OSError, RuntimeError, PermissionError) as error:
            return {
                "is_repo": True,
                "has_changes": False,
                "error": str(error),
            }

    def get_project_log(self, name: str, max_count: int = 20) -> dict[str, Any]:
        """Get git commit log for the project.

        Args:
            name: Project name.
            max_count: Maximum number of commits to return.

        Returns:
            dict with commit history.
        """
        self._validate_name(name)

        project_path = self.workspace_root / name

        # Validate path before subprocess execution
        try:
            validate_project_path(project_path)
        except (ValueError, FileNotFoundError) as error:
            return {"is_repo": False, "commits": [], "error": str(error)}

        if self.git_manager is None:
            return {"is_repo": False, "commits": []}

        try:
            return self.git_manager.get_log(project_path, max_count)
        except (OSError, RuntimeError, PermissionError) as error:
            return {
                "is_repo": True,
                "commits": [],
                "error": str(error),
            }

    def get_project_diff(self, name: str, target: str = "HEAD") -> dict[str, Any]:
        """Get diff between current state and target.

        Args:
            name: Project name.
            target: Git target (commit hash, branch, or HEAD).

        Returns:
            dict with diff information.
        """
        self._validate_name(name)

        project_path = self.workspace_root / name

        # Validate path before subprocess execution
        try:
            validate_project_path(project_path)
        except (ValueError, FileNotFoundError) as error:
            return {"is_repo": False, "diff": "", "error": str(error)}

        if self.git_manager is None:
            return {"is_repo": False, "diff": ""}

        try:
            return self.git_manager.get_diff(project_path, target)
        except (OSError, RuntimeError, PermissionError) as error:
            return {
                "is_repo": True,
                "diff": "",
                "error": str(error),
            }

    def rollback_project(self, name: str, commit_hash: str) -> dict[str, Any]:
        """Rollback the project to a specific commit.

        Args:
            name: Project name.
            commit_hash: Target commit hash.

        Returns:
            dict with rollback result.
        """
        self._validate_name(name)

        project_path = self.workspace_root / name

        # Validate path before subprocess execution
        try:
            validate_project_path(project_path)
        except (ValueError, FileNotFoundError) as error:
            return {
                "success": False,
                "error": str(error),
                "status": "validation_failed",
            }

        if self.git_manager is None:
            logger.warning("Git manager not available for rollback_project on project '%s'", name)
            return {
                "success": False,
                "error": "Git manager not available",
                "status": "not_available",
            }

        try:
            result = self.git_manager.rollback_to_commit(project_path, commit_hash)
            if result.get("success"):
                logger.info("Rolled back project '%s' to commit %s", name, commit_hash[:8])
            return result
        except (OSError, RuntimeError, PermissionError) as error:
            logger.exception("Failed to rollback project '%s' to commit %s", name, commit_hash)
            return {
                "success": False,
                "error": str(error),
                "status": "error",
            }
