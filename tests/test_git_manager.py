"""Unit tests for GitManager.

Tests cover:
- Repository initialization
- Commit management
- Status, log, diff
- Rollback and tags
- Edge cases and error handling
"""

import logging
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def temp_project():
    """Create a temporary project directory."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def git_manager(temp_project):
    """Create a GitManager instance."""
    from app.core.git_manager import GitManager

    return GitManager(workspace_root=temp_project)


# ---------------------------------------------------------------------------
# Test __init__
# ---------------------------------------------------------------------------


class TestInit:
    """Test GitManager initialization."""

    def test_init_creates_workspace(self, temp_project):
        from app.core.git_manager import GitManager

        manager = GitManager(workspace_root=temp_project)
        assert manager.workspace_root == temp_project.resolve()
        assert manager.workspace_root.is_dir()


# ---------------------------------------------------------------------------
# Test is_git_repo
# ---------------------------------------------------------------------------


class TestIsGitRepo:
    """Test git repository detection."""

    def test_is_git_repo_false(self, git_manager, temp_project):
        assert git_manager.is_git_repo(temp_project) is False

    def test_is_git_repo_true(self, git_manager, temp_project):
        # Initialize a real git repo
        (temp_project / ".git").mkdir()
        # We mock _run_git to simulate git
        with patch.object(git_manager, "_run_git") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="true")
            assert git_manager.is_git_repo(temp_project) is True


# ---------------------------------------------------------------------------
# Test init_repository
# ---------------------------------------------------------------------------


class TestInitRepository:
    """Test repository initialization."""

    def test_init_already_initialized(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is:
            mock_is.return_value = True
            result = git_manager.init_repository(temp_project)

        assert result["success"] is True
        assert result["status"] == "already_initialized"

    def test_init_success(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is, \
             patch.object(git_manager, "_run_git") as mock_run:
            mock_is.return_value = False
            mock_run.return_value = MagicMock(returncode=0, stderr="")

            result = git_manager.init_repository(temp_project)

        assert result["success"] is True
        assert result["status"] == "initialized"

    def test_init_failed(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is, \
             patch.object(git_manager, "_run_git") as mock_run:
            mock_is.return_value = False
            mock_run.return_value = MagicMock(returncode=1, stderr="Init failed")

            result = git_manager.init_repository(temp_project)

        assert result["success"] is False
        assert result["status"] == "init_failed"

    def test_init_timeout(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is, \
             patch.object(git_manager, "_run_git") as mock_run:
            mock_is.return_value = False
            mock_run.side_effect = subprocess.TimeoutExpired("git", 30)

            result = git_manager.init_repository(temp_project)

        assert result["success"] is False
        assert result["status"] == "timeout"


# ---------------------------------------------------------------------------
# Test commit_changes
# ---------------------------------------------------------------------------


class TestCommitChanges:
    """Test commit operations."""

    def test_commit_not_a_repo(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is:
            mock_is.return_value = False
            result = git_manager.commit_changes(temp_project, "msg")

        assert result["success"] is False
        assert result["status"] == "not_a_repo"

    def test_commit_no_changes(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is, \
             patch.object(git_manager, "get_status") as mock_status:
            mock_is.return_value = True
            mock_status.return_value = {"has_changes": False}
            result = git_manager.commit_changes(temp_project, "msg")

        assert result["success"] is True
        assert result["status"] == "no_changes"

    def test_commit_success(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is, \
             patch.object(git_manager, "get_status") as mock_status, \
             patch.object(git_manager, "_run_git") as mock_run:
            mock_is.return_value = True
            mock_status.return_value = {"has_changes": True}
            mock_run.return_value = MagicMock(returncode=0, stderr="")

            result = git_manager.commit_changes(temp_project, "test commit")

        assert result["success"] is True
        assert result["status"] == "committed"

    def test_commit_add_failed(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is, \
             patch.object(git_manager, "get_status") as mock_status, \
             patch.object(git_manager, "_run_git") as mock_run:
            mock_is.return_value = True
            mock_status.return_value = {"has_changes": True}
            mock_run.return_value = MagicMock(returncode=1, stderr="Add failed")

            result = git_manager.commit_changes(temp_project, "msg")

        assert result["success"] is False
        assert result["status"] == "add_failed"


# ---------------------------------------------------------------------------
# Test get_status
# ---------------------------------------------------------------------------


class TestGetStatus:
    """Test status retrieval."""

    def test_status_not_a_repo(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is:
            mock_is.return_value = False
            result = git_manager.get_status(temp_project)

        assert result["is_repo"] is False
        assert result["has_changes"] is False

    def test_status_with_changes(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is, \
             patch.object(git_manager, "_run_git") as mock_run:
            mock_is.return_value = True
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout=" M main.py\n?? new.py\n",
            )
            mock_run.side_effect = [
                MagicMock(returncode=0, stdout=" M main.py\n?? new.py\n"),
                MagicMock(returncode=0, stdout="main-branch"),
            ]

            result = git_manager.get_status(temp_project)

        assert result["is_repo"] is True
        assert result["has_changes"] is True
        assert result["change_count"] == 2
        assert result["branch"] == "main-branch"


# ---------------------------------------------------------------------------
# Test get_log
# ---------------------------------------------------------------------------


class TestGetLog:
    """Test commit log retrieval."""

    def test_log_not_a_repo(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is:
            mock_is.return_value = False
            result = git_manager.get_log(temp_project)

        assert result["is_repo"] is False
        assert result["commits"] == []

    def test_log_with_commits(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is, \
             patch.object(git_manager, "_run_git") as mock_run:
            mock_is.return_value = True
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout="abc123\nJohn Doe\n2024-01-01\nInitial commit\n\n",
            )

            result = git_manager.get_log(temp_project)

        assert result["is_repo"] is True
        assert len(result["commits"]) == 1
        assert result["commits"][0]["hash"] == "abc123"
        assert result["commits"][0]["author"] == "John Doe"


# ---------------------------------------------------------------------------
# Test get_diff
# ---------------------------------------------------------------------------


class TestGetDiff:
    """Test diff retrieval."""

    def test_diff_not_a_repo(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is:
            mock_is.return_value = False
            result = git_manager.get_diff(temp_project)

        assert result["is_repo"] is False
        assert result["diff"] == ""

    def test_diff_with_changes(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is, \
             patch.object(git_manager, "_run_git") as mock_run:
            mock_is.return_value = True
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout="--- a/main.py\n+++ b/main.py\n@@ -1 +1 @@\n-x\n+y\n",
            )

            result = git_manager.get_diff(temp_project)

        assert result["is_repo"] is True
        assert result["has_diff"] is True


# ---------------------------------------------------------------------------
# Test rollback
# ---------------------------------------------------------------------------


class TestRollback:
    """Test rollback operations."""

    def test_rollback_not_a_repo(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is:
            mock_is.return_value = False
            result = git_manager.rollback_to_commit(temp_project, "abc123")

        assert result["success"] is False
        assert result["status"] == "not_a_repo"

    def test_rollback_commit_not_found(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is, \
             patch.object(git_manager, "_run_git") as mock_run:
            mock_is.return_value = True
            mock_run.return_value = MagicMock(returncode=1, stderr="")

            result = git_manager.rollback_to_commit(temp_project, "invalid_hash")

        assert result["success"] is False
        assert result["status"] == "commit_not_found"

    def test_rollback_success(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is, \
             patch.object(git_manager, "_run_git") as mock_run:
            mock_is.return_value = True
            mock_run.return_value = MagicMock(returncode=0, stderr="")

            result = git_manager.rollback_to_commit(temp_project, "abc123def")

        assert result["success"] is True
        assert result["status"] == "rolled_back"


# ---------------------------------------------------------------------------
# Test Tags
# ---------------------------------------------------------------------------


class TestTags:
    """Test tag operations."""

    def test_create_tag_not_a_repo(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is:
            mock_is.return_value = False
            result = git_manager.create_tag(temp_project, "v1.0")

        assert result["success"] is False

    def test_create_tag_success(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is, \
             patch.object(git_manager, "_run_git") as mock_run:
            mock_is.return_value = True
            mock_run.return_value = MagicMock(returncode=0, stderr="")

            result = git_manager.create_tag(temp_project, "v1.0", "Release 1.0")

        assert result["success"] is True
        assert result["status"] == "tagged"

    def test_get_tags_not_a_repo(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is:
            mock_is.return_value = False
            result = git_manager.get_tags(temp_project)

        assert result["is_repo"] is False
        assert result["tags"] == []

    def test_get_tags_success(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is, \
             patch.object(git_manager, "_run_git") as mock_run:
            mock_is.return_value = True
            mock_run.return_value = MagicMock(returncode=0, stdout="v1.0\nv2.0\n")

            result = git_manager.get_tags(temp_project)

        assert result["is_repo"] is True
        assert result["tags"] == ["v1.0", "v2.0"]
        assert result["total"] == 2


# ---------------------------------------------------------------------------
# Test File History
# ---------------------------------------------------------------------------


class TestFileHistory:
    """Test file history retrieval."""

    def test_file_history_not_a_repo(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is:
            mock_is.return_value = False
            result = git_manager.get_file_history(temp_project, "main.py")

        assert result["is_repo"] is False
        assert result["history"] == []

    def test_file_history_success(self, git_manager, temp_project):
        with patch.object(git_manager, "is_git_repo") as mock_is, \
             patch.object(git_manager, "_run_git") as mock_run:
            mock_is.return_value = True
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout="abc123\nJohn Doe\n2024-01-01\nUpdate main.py\n",
            )

            result = git_manager.get_file_history(temp_project, "main.py")

        assert result["is_repo"] is True
        assert len(result["history"]) == 1
        assert result["history"][0]["hash"] == "abc123"


# ---------------------------------------------------------------------------
# Test get_commits
# ---------------------------------------------------------------------------


class TestGetCommits:
    """Test commit list retrieval."""

    def test_get_commits_empty(self, git_manager, temp_project):
        with patch.object(git_manager, "get_log") as mock_log:
            mock_log.return_value = {"is_repo": True, "commits": []}
            result = git_manager.get_commits(temp_project)

        assert result == []

    def test_get_commits_with_data(self, git_manager, temp_project):
        with patch.object(git_manager, "get_log") as mock_log:
            mock_log.return_value = {
                "is_repo": True,
                "commits": [
                    {"hash": "abc123", "author": "John", "date": "2024-01-01", "message": "First"},
                    {"hash": "def456", "author": "Jane", "date": "2024-01-02", "message": "Second"},
                ],
            }
            result = git_manager.get_commits(temp_project)

        assert result == ["abc123", "def456"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
