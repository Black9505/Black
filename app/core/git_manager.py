"""Git integration manager for BLACK AI DEV TEAM projects.

Provides automatic repository initialization, commit management,
diff viewing, and rollback capabilities for AI-generated projects.
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Any

from app.core._path_utils import validate_project_path

logger = logging.getLogger(__name__)

# Git ignore template for Python projects
GITIGNORE_TEMPLATE = """# Python
__pycache__/
*.py[cod]
*$py.class
*.so
.Python
build/
develop-eggs/
dist/
downloads/
eggs/
.eggs/
lib/
lib64/
parts/
sdist/
var/
wheels/
*.egg-info/
.installed.cfg
*.egg

# Virtual environments
venv/
.venv/
env/
.env/

# IDE
.vscode/
.idea/
*.swp
*.swo
*~

# Testing
.pytest_cache/
.coverage
htmlcov/
.tox/

# Distribution
*.whl

# OS
.DS_Store
Thumbs.db

# BLACK AI DEV TEAM
projects/
logs/
backups/
"""


class GitManager:
    """Manages Git repositories for BLACK AI DEV TEAM projects."""

    workspace_root: Path

    def __init__(self, workspace_root: Path) -> None:
        self.workspace_root = workspace_root.resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)

    def _run_git(self, project_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
        """Run a git command in the specified project directory."""
        # Validate path before subprocess execution
        try:
            validate_project_path(project_path)
        except (ValueError, FileNotFoundError) as error:
            return subprocess.CompletedProcess(
                ["git"] + list(args),
                returncode=1,
                stdout="",
                stderr=str(error),
            )

        cmd = ["git"] + list(args)
        result = subprocess.run(
            cmd,
            cwd=str(project_path),
            capture_output=True,
            text=True,
            timeout=30,
        )
        return result

    def is_git_repo(self, project_path: Path) -> bool:
        """Check if the project directory is a Git repository.

        Parameters
        ----------
        project_path : Path
            Directory to check.

        Returns
        -------
        bool
            ``True`` if *project_path* is inside a Git repository.
        """
        result = self._run_git(project_path, "rev-parse", "--is-inside-work-tree")
        return result.returncode == 0

    def init_repository(self, project_path: Path) -> dict[str, Any]:
        """Initialize a git repository for the project.

        Returns:
            dict with 'success' status and 'message' or 'error'.
        """
        if self.is_git_repo(project_path):
            logger.debug("Repository already initialized for: %s", project_path)
            return {
                "success": True,
                "message": "Repository already initialized",
                "status": "already_initialized",
            }

        try:
            result = self._run_git(project_path, "init")
            if result.returncode != 0:
                logger.error("Git init failed for '%s': %s", project_path, result.stderr.strip())
                return {
                    "success": False,
                    "error": result.stderr.strip(),
                    "status": "init_failed",
                }

            # Configure git user for commits
            self._run_git(project_path, "config", "user.name", "BLACK AI DEV TEAM")
            self._run_git(project_path, "config", "user.email", "ai-dev-team@local")

            # Create .gitignore if it doesn't exist
            gitignore_path = project_path / ".gitignore"
            if not gitignore_path.exists():
                gitignore_path.write_text(GITIGNORE_TEMPLATE, encoding="utf-8")

            # Add all files
            self._run_git(project_path, "add", ".")

            # Initial commit
            self._run_git(project_path, "commit", "-m", "Initial project structure")

            logger.info("Repository initialized successfully for: %s", project_path)
            return {
                "success": True,
                "message": "Repository initialized successfully",
                "status": "initialized",
            }

        except subprocess.TimeoutExpired:
            logger.error("Git command timed out for: %s", project_path)
            return {
                "success": False,
                "error": "Git command timed out",
                "status": "timeout",
            }
        except (OSError, RuntimeError, PermissionError, subprocess.SubprocessError) as error:
            logger.exception("Failed to initialize repository for '%s'", project_path)
            return {
                "success": False,
                "error": str(error),
                "status": "error",
            }

    def commit_changes(self, project_path: Path, message: str) -> dict[str, Any]:
        """Commit all changes in the project.

        Args:
            project_path: Path to the project directory.
            message: Commit message.

        Returns:
            dict with 'success' status and 'message' or 'error'.
        """
        if not self.is_git_repo(project_path):
            logger.warning("Not a git repository: %s", project_path)
            return {
                "success": False,
                "error": "Not a git repository",
                "status": "not_a_repo",
            }

        try:
            # Check if there are changes to commit
            status = self.get_status(project_path)
            if not status.get("has_changes", False):
                logger.debug("No changes to commit for: %s", project_path)
                return {
                    "success": True,
                    "message": "No changes to commit",
                    "status": "no_changes",
                }

            # Add all changes
            add_result = self._run_git(project_path, "add", ".")
            if add_result.returncode != 0:
                logger.error("Git add failed for '%s': %s", project_path, add_result.stderr.strip())
                return {
                    "success": False,
                    "error": add_result.stderr.strip(),
                    "status": "add_failed",
                }

            # Commit
            commit_result = self._run_git(project_path, "commit", "-m", message)
            if commit_result.returncode != 0:
                logger.error("Git commit failed for '%s': %s", project_path, commit_result.stderr.strip())
                return {
                    "success": False,
                    "error": commit_result.stderr.strip(),
                    "status": "commit_failed",
                }

            logger.info("Committed changes for '%s': %s", project_path, message)
            return {
                "success": True,
                "message": f"Committed: {message}",
                "status": "committed",
                "commit_message": message,
            }

        except subprocess.TimeoutExpired:
            logger.error("Git command timed out for: %s", project_path)
            return {
                "success": False,
                "error": "Git command timed out",
                "status": "timeout",
            }
        except (OSError, RuntimeError, PermissionError, subprocess.SubprocessError) as error:
            logger.exception("Failed to commit changes for '%s'", project_path)
            return {
                "success": False,
                "error": str(error),
                "status": "error",
            }

    def get_status(self, project_path: Path) -> dict[str, Any]:
        """Get the git status of the project.

        Returns:
            dict with status information.
        """
        if not self.is_git_repo(project_path):
            return {"is_repo": False, "has_changes": False}

        try:
            # Get short status
            status_result = self._run_git(project_path, "status", "--porcelain")

            # Get branch name
            branch_result = self._run_git(project_path, "rev-parse", "--abbrev-ref", "HEAD")
            branch = branch_result.stdout.strip() if branch_result.returncode == 0 else "unknown"

            # Count changes
            lines = [line for line in status_result.stdout.splitlines() if line.strip()]
            has_changes = len(lines) > 0

            # Parse changed files
            changed_files = []
            for line in lines:
                status_code = line[:2]
                file_path = line[3:].strip()
                changed_files.append(
                    {
                        "status": status_code,
                        "file": file_path,
                    }
                )

            return {
                "is_repo": True,
                "has_changes": has_changes,
                "branch": branch,
                "changed_files": changed_files,
                "change_count": len(changed_files),
            }

        except Exception as error:
            return {
                "is_repo": True,
                "has_changes": False,
                "error": str(error),
            }

    def get_log(self, project_path: Path, max_count: int = 20) -> dict[str, Any]:
        """Get git commit log.

        Returns:
            dict with commit history.
        """
        if not self.is_git_repo(project_path):
            return {"is_repo": False, "commits": []}

        try:
            result = self._run_git(
                project_path,
                "log",
                f"--max-count={max_count}",
                "--pretty=format:%H%n%an%n%ad%n%s%n%n",
                "--date=short",
            )

            if result.returncode != 0:
                return {
                    "is_repo": True,
                    "commits": [],
                    "error": result.stderr.strip(),
                }

            commits = []
            entries = result.stdout.split("\n\n")
            for entry in entries:
                lines = entry.strip().split("\n")
                if len(lines) >= 4:
                    commits.append(
                        {
                            "hash": lines[0],
                            "author": lines[1],
                            "date": lines[2],
                            "message": lines[3],
                        }
                    )

            return {
                "is_repo": True,
                "commits": commits,
                "total": len(commits),
            }

        except (OSError, RuntimeError, PermissionError, subprocess.SubprocessError) as error:
            return {
                "is_repo": True,
                "commits": [],
                "error": str(error),
            }

    def get_diff(self, project_path: Path, target: str = "HEAD") -> dict[str, Any]:
        """Get diff between current state and target.

        Args:
            project_path: Path to the project directory.
            target: Git target (commit hash, branch, or HEAD).

        Returns:
            dict with diff information.
        """
        if not self.is_git_repo(project_path):
            return {"is_repo": False, "diff": ""}

        try:
            result = self._run_git(project_path, "diff", target)

            return {
                "is_repo": True,
                "diff": result.stdout,
                "has_diff": len(result.stdout.strip()) > 0,
            }

        except (OSError, RuntimeError, PermissionError, subprocess.SubprocessError) as error:
            return {
                "is_repo": True,
                "diff": "",
                "error": str(error),
            }

    def get_diff_between_commits(self, project_path: Path, commit1: str, commit2: str) -> dict[str, Any]:
        """Get diff between two commits.

        Args:
            project_path: Path to the project directory.
            commit1: First commit hash.
            commit2: Second commit hash.

        Returns:
            dict with diff information.
        """
        if not self.is_git_repo(project_path):
            return {"is_repo": False, "diff": ""}

        try:
            result = self._run_git(project_path, "diff", f"{commit1}..{commit2}")

            return {
                "is_repo": True,
                "diff": result.stdout,
                "has_diff": len(result.stdout.strip()) > 0,
            }

        except (OSError, RuntimeError, PermissionError, subprocess.SubprocessError) as error:
            return {
                "is_repo": True,
                "diff": "",
                "error": str(error),
            }

    def get_commits(self, project_path: Path, max_count: int = 50) -> list[str]:
        """Get list of commits with hashes.

        Returns:
            List of commit hashes.
        """
        log_data = self.get_log(project_path, max_count)
        return [c["hash"] for c in log_data.get("commits", [])]

    def rollback_to_commit(self, project_path: Path, commit_hash: str) -> dict[str, Any]:
        """Rollback the project to a specific commit.

        Args:
            project_path: Path to the project directory.
            commit_hash: Target commit hash.

        Returns:
            dict with 'success' status and 'message' or 'error'.
        """
        if not self.is_git_repo(project_path):
            logger.warning("Not a git repository for rollback: %s", project_path)
            return {
                "success": False,
                "error": "Not a git repository",
                "status": "not_a_repo",
            }

        try:
            # Verify commit exists
            verify = self._run_git(project_path, "rev-parse", "--verify", commit_hash)
            if verify.returncode != 0:
                logger.warning("Commit not found: %s in %s", commit_hash, project_path)
                return {
                    "success": False,
                    "error": f"Commit {commit_hash} not found",
                    "status": "commit_not_found",
                }

            # Hard reset to the commit
            reset_result = self._run_git(project_path, "reset", "--hard", commit_hash)
            if reset_result.returncode != 0:
                logger.error("Git reset failed for '%s': %s", project_path, reset_result.stderr.strip())
                return {
                    "success": False,
                    "error": reset_result.stderr.strip(),
                    "status": "reset_failed",
                }

            logger.info("Rolled back '%s' to commit %s", project_path, commit_hash[:8])
            return {
                "success": True,
                "message": f"Rolled back to {commit_hash[:8]}",
                "status": "rolled_back",
                "commit_hash": commit_hash,
            }

        except subprocess.TimeoutExpired:
            logger.error("Git command timed out during rollback for '%s'", project_path)
            return {
                "success": False,
                "error": "Git command timed out",
                "status": "timeout",
            }
        except (OSError, RuntimeError, PermissionError, subprocess.SubprocessError) as error:
            return {
                "success": False,
                "error": str(error),
                "status": "error",
            }

    def create_tag(self, project_path: Path, tag_name: str, message: str = "") -> dict[str, Any]:
        """Create a tag at the current commit.

        Args:
            project_path: Path to the project directory.
            tag_name: Name of the tag.
            message: Optional tag message.

        Returns:
            dict with 'success' status and 'message' or 'error'.
        """
        if not self.is_git_repo(project_path):
            logger.warning("Not a git repository for tag creation: %s", project_path)
            return {
                "success": False,
                "error": "Not a git repository",
                "status": "not_a_repo",
            }

        try:
            if message:
                result = self._run_git(project_path, "tag", "-a", tag_name, "-m", message)
            else:
                result = self._run_git(project_path, "tag", tag_name)

            if result.returncode != 0:
                logger.error("Git tag failed for '%s': %s", project_path, result.stderr.strip())
                return {
                    "success": False,
                    "error": result.stderr.strip(),
                    "status": "tag_failed",
                }

            logger.info("Created tag '%s' for '%s'", tag_name, project_path)
            return {
                "success": True,
                "message": f"Tag '{tag_name}' created",
                "status": "tagged",
                "tag": tag_name,
            }

        except (OSError, RuntimeError, PermissionError, subprocess.SubprocessError) as error:
            logger.exception("Failed to create tag '%s' for '%s'", tag_name, project_path)
            return {
                "success": False,
                "error": str(error),
                "status": "error",
            }

    def get_tags(self, project_path: Path) -> dict[str, Any]:
        """Get list of tags.

        Returns:
            dict with tags list.
        """
        if not self.is_git_repo(project_path):
            return {"is_repo": False, "tags": []}

        try:
            result = self._run_git(project_path, "tag", "-l")
            if result.returncode != 0:
                return {
                    "is_repo": True,
                    "tags": [],
                    "error": result.stderr.strip(),
                }

            tags = [t.strip() for t in result.stdout.splitlines() if t.strip()]
            return {
                "is_repo": True,
                "tags": tags,
                "total": len(tags),
            }

        except (OSError, RuntimeError, PermissionError, subprocess.SubprocessError) as error:
            return {
                "is_repo": True,
                "tags": [],
                "error": str(error),
            }

    def get_file_history(self, project_path: Path, file_path: str) -> dict[str, Any]:
        """Get commit history for a specific file.

        Args:
            project_path: Path to the project directory.
            file_path: Path to the file relative to project root.

        Returns:
            dict with file history.
        """
        if not self.is_git_repo(project_path):
            return {"is_repo": False, "history": []}

        try:
            result = self._run_git(
                project_path,
                "log",
                "--follow",
                "--pretty=format:%H%n%an%n%ad%n%s",
                "--date=short",
                "--",
                file_path,
            )

            if result.returncode != 0:
                return {
                    "is_repo": True,
                    "history": [],
                    "error": result.stderr.strip(),
                }

            history = []
            entries = result.stdout.split("\n\n")
            for entry in entries:
                lines = entry.strip().split("\n")
                if len(lines) >= 4:
                    history.append(
                        {
                            "hash": lines[0],
                            "author": lines[1],
                            "date": lines[2],
                            "message": lines[3],
                        }
                    )

            return {
                "is_repo": True,
                "history": history,
                "total": len(history),
            }

        except Exception as error:
            return {
                "is_repo": True,
                "history": [],
                "error": str(error),
            }
