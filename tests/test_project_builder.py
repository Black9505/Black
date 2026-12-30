"""Unit tests for ProjectBuilder.

Tests cover:
- Project creation with validation
- Project validation (syntax checking)
- Report generation
- Git operations (mocked)
- Edge cases and error handling
"""

import ast
import json
import logging
import os
import re
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def temp_workspace():
    """Create a temporary workspace directory for tests."""
    with tempfile.TemporaryDirectory() as tmpdir:
        workspace = Path(tmpdir)
        yield workspace


@pytest.fixture
def project_builder(temp_workspace):
    """Create a ProjectBuilder instance with mocked git/profile."""
    with patch("app.core.project_builder.GitManager", None), \
         patch("app.core.project_builder.ProjectProfile", None):
        from app.core.project_builder import ProjectBuilder

        builder = ProjectBuilder(workspace_root=temp_workspace)
        yield builder


@pytest.fixture
def sample_project_files():
    """Sample files for project creation."""
    return {
        "main.py": "print('hello')\n",
        "utils.py": "def helper(): return 42\n",
    }


@pytest.fixture
def valid_python_file():
    """Create a file with valid Python syntax."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as f:
        f.write("def test():\n    return 'ok'\n")
        yield Path(f.name)
    Path(f.name).unlink(missing_ok=True)


@pytest.fixture
def invalid_python_file():
    """Create a file with invalid Python syntax."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as f:
        f.write("def broken(\n    # missing closing paren\n")
        yield Path(f.name)
    Path(f.name).unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Test __init__
# ---------------------------------------------------------------------------


class TestProjectBuilderInit:
    """Test ProjectBuilder initialization."""

    def test_init_creates_workspace(self, temp_workspace):
        with patch("app.core.project_builder.GitManager", None), \
             patch("app.core.project_builder.ProjectProfile", None):
            from app.core.project_builder import ProjectBuilder

            builder = ProjectBuilder(workspace_root=temp_workspace)
        assert builder.workspace_root == temp_workspace.resolve()
        assert builder.workspace_root.is_dir()

    @pytest.mark.skipif(
        sys.platform != "win32" or not hasattr(os, "symlink"),
        reason="symlink test requires Windows with symlink support",
    )
    def test_init_raises_on_symlink(self, temp_workspace):
        # Create a symlink — may require admin on Windows
        link_path = temp_workspace / "link"
        try:
            link_path.symlink_to(temp_workspace, target_is_directory=True)
        except OSError:
            pytest.skip("Cannot create symlink (may require admin privileges on Windows)")

        with patch("app.core.project_builder.GitManager", None), \
             patch("app.core.project_builder.ProjectProfile", None):
            from app.core.project_builder import ProjectBuilder

            with pytest.raises(ValueError, match="cannot be a symlink"):
                ProjectBuilder(workspace_root=link_path)

    def test_init_sets_git_manager_none_when_unavailable(self, temp_workspace):
        with patch("app.core.project_builder.GitManager", None), \
             patch("app.core.project_builder.ProjectProfile", None):
            from app.core.project_builder import ProjectBuilder

            builder = ProjectBuilder(workspace_root=temp_workspace)
            assert builder.git_manager is None


# ---------------------------------------------------------------------------
# Test _validate_name
# ---------------------------------------------------------------------------


class TestValidateName:
    """Test project name validation."""

    def test_valid_name(self, project_builder):
        project_builder._validate_name("my_project")
        project_builder._validate_name("Project123")
        project_builder._validate_name("A")

    def test_invalid_name_empty(self, project_builder):
        with pytest.raises(ValueError):
            project_builder._validate_name("")

    def test_invalid_name_spaces(self, project_builder):
        with pytest.raises(ValueError):
            project_builder._validate_name("my project")

    def test_invalid_name_unicode(self, project_builder):
        with pytest.raises(ValueError):
            project_builder._validate_name("проект")

    def test_invalid_name_starts_with_dash(self, project_builder):
        with pytest.raises(ValueError):
            project_builder._validate_name("-project")

    def test_name_too_long(self, project_builder):
        with pytest.raises(ValueError):
            project_builder._validate_name("a" * 65)


# ---------------------------------------------------------------------------
# Test create_project
# ---------------------------------------------------------------------------


class TestCreateProject:
    """Test project creation."""

    def test_create_project_success(self, project_builder, sample_project_files):
        result = project_builder.create_project("test_project", sample_project_files)

        assert result["success"] is True
        assert "path" in result
        assert "files" in result
        assert Path(result["path"]).is_dir()

        # Verify files were created
        project_dir = Path(result["path"])
        assert (project_dir / "main.py").exists()
        assert (project_dir / "utils.py").exists()

    def test_create_project_duplicate_raises(self, project_builder, sample_project_files):
        project_builder.create_project("test_project", sample_project_files)

        with pytest.raises(FileExistsError, match="already exists"):
            project_builder.create_project("test_project", sample_project_files)

    def test_create_project_empty_files_raises(self, project_builder):
        with pytest.raises(ValueError, match="non-empty"):
            project_builder.create_project("test_project", {})

    def test_create_project_invalid_name_raises(self, project_builder):
        with pytest.raises(ValueError):
            project_builder.create_project("invalid name", {"main.py": "x"})

    def test_create_project_unsafe_path_raises(self, project_builder):
        files = {"../escape.py": "x"}
        with pytest.raises(ValueError, match="Unsafe"):
            project_builder.create_project("test_project", files)

    def test_create_project_duplicate_paths_raises(self, project_builder):
        files = {
            "main.py": "x",
            "MAIN.PY": "y",  # case-insensitive duplicate
        }
        with pytest.raises(ValueError, match="Duplicate"):
            project_builder.create_project("test_project", files)

    def test_create_project_path_conflict_raises(self, project_builder):
        files = {
            "dir/main.py": "x",
            "dir/main.py/sub.py": "y",  # path conflict (nested under dir/main.py)
        }
        with pytest.raises(ValueError, match="conflicts"):
            project_builder.create_project("test_project", files)

    def test_create_project_non_string_content_raises(self, project_builder):
        files = {"main.py": 123}
        with pytest.raises(TypeError, match="text"):
            project_builder.create_project("test_project", files)

    def test_create_project_result_has_files_list(self, project_builder, sample_project_files):
        result = project_builder.create_project("test_project", sample_project_files)

        assert isinstance(result["files"], list)
        assert "main.py" in result["files"]
        assert "utils.py" in result["files"]


# ---------------------------------------------------------------------------
# Test validate_project
# ---------------------------------------------------------------------------


class TestValidateProject:
    """Test project validation."""

    def test_validate_project_valid(self, project_builder, sample_project_files, valid_python_file):
        # Create a project with valid files
        project_builder.create_project("valid_project", {
            "main.py": valid_python_file.read_text(),
        })

        result = project_builder.validate_project("valid_project")
        assert result["success"] is True
        assert result["checked_files"] >= 1
        assert len(result["errors"]) == 0

    def test_validate_project_invalid_syntax(self, project_builder):
        # Create a project with invalid Python syntax
        project_builder.create_project("invalid_project", {
            "main.py": "def broken(\n    # missing closing paren\n",
        })

        result = project_builder.validate_project("invalid_project")
        assert result["success"] is False
        assert len(result["errors"]) >= 1
        assert "file" in result["errors"][0]
        assert "error" in result["errors"][0]

    def test_validate_project_not_found(self, project_builder):
        with pytest.raises(FileNotFoundError, match="not found"):
            project_builder.validate_project("nonexistent")

    def test_validate_project_invalid_name(self, project_builder):
        with pytest.raises(ValueError):
            project_builder.validate_project("invalid name")


# ---------------------------------------------------------------------------
# Test save_report
# ---------------------------------------------------------------------------


class TestSaveReport:
    """Test report generation."""

    def test_save_report_success(self, project_builder, sample_project_files):
        project_builder.create_project("report_project", sample_project_files)

        validation_result = {"success": True, "checked_files": 2, "errors": []}
        report_path = project_builder.save_report("report_project", validation_result)

        assert Path(report_path).exists()
        content = Path(report_path).read_text()
        assert "VALIDATION REPORT" in content
        assert "report_project" in content
        assert "SUCCESS" in content

    def test_save_report_failure(self, project_builder, sample_project_files):
        project_builder.create_project("report_project", sample_project_files)

        validation_result = {
            "success": False,
            "checked_files": 1,
            "errors": [{"file": "main.py", "error": "SyntaxError"}],
        }
        report_path = project_builder.save_report("report_project", validation_result)

        content = Path(report_path).read_text()
        assert "FAILED" in content

    def test_save_report_not_found(self, project_builder):
        with pytest.raises(FileNotFoundError, match="not found"):
            project_builder.save_report("nonexistent", {})


# ---------------------------------------------------------------------------
# Test Git operations (mocked)
# ---------------------------------------------------------------------------


class TestGitOperations:
    """Test git operations with mocked GitManager."""

    def test_commit_changes_git_not_available(self, project_builder):
        project_builder.git_manager = None
        result = project_builder.commit_changes("test", "msg")

        assert result["success"] is False
        assert result["status"] == "not_available"

    def test_commit_changes_success(self, project_builder):
        mock_git = MagicMock()
        mock_git.commit_changes.return_value = {"success": True, "hash": "abc123"}
        project_builder.git_manager = mock_git

        result = project_builder.commit_changes("test", "msg")

        assert result["success"] is True
        mock_git.commit_changes.assert_called_once()

    def test_commit_changes_error(self, project_builder):
        mock_git = MagicMock()
        mock_git.commit_changes.side_effect = Exception("Git error")
        project_builder.git_manager = mock_git

        result = project_builder.commit_changes("test", "msg")

        assert result["success"] is False
        assert "Git error" in result["error"]

    def test_get_project_status_git_not_available(self, project_builder):
        project_builder.git_manager = None
        result = project_builder.get_project_status("test")

        assert result["is_repo"] is False
        assert result["has_changes"] is False

    def test_get_project_status_success(self, project_builder):
        mock_git = MagicMock()
        mock_git.get_status.return_value = {"is_repo": True, "has_changes": True}
        project_builder.git_manager = mock_git

        result = project_builder.get_project_status("test")

        assert result["is_repo"] is True
        assert result["has_changes"] is True

    def test_get_project_log_git_not_available(self, project_builder):
        project_builder.git_manager = None
        result = project_builder.get_project_log("test")

        assert result["is_repo"] is False
        assert result["commits"] == []

    def test_get_project_diff_git_not_available(self, project_builder):
        project_builder.git_manager = None
        result = project_builder.get_project_diff("test")

        assert result["is_repo"] is False
        assert result["diff"] == ""

    def test_rollback_project_git_not_available(self, project_builder):
        project_builder.git_manager = None
        result = project_builder.rollback_project("test", "abc123")

        assert result["success"] is False
        assert result["status"] == "not_available"


# ---------------------------------------------------------------------------
# Test iter_files_safe
# ---------------------------------------------------------------------------


class TestIterFilesSafe:
    """Test file iteration."""

    def test_iter_python_files(self, project_builder, sample_project_files):
        project_builder.create_project("iter_project", sample_project_files)
        project_dir = Path(project_builder.workspace_root / "iter_project")

        py_files = list(project_builder._iter_project_python_files(project_dir))
        py_names = {f.name for f in py_files}

        assert "main.py" in py_names
        assert "utils.py" in py_names

    def test_iter_filters_non_python(self, project_builder, sample_project_files):
        # Add a non-Python file
        project_builder.create_project("iter_project", {
            **sample_project_files,
            "README.md": "# Readme\n",
        })
        project_dir = Path(project_builder.workspace_root / "iter_project")

        py_files = list(project_builder._iter_project_python_files(project_dir))
        py_names = {f.name for f in py_files}

        assert "README.md" not in py_names


# ---------------------------------------------------------------------------
# Test edge cases
# ---------------------------------------------------------------------------


class TestEdgeCases:
    """Test edge cases and error handling."""

    def test_create_project_with_nested_dirs(self, project_builder):
        files = {
            "src/main.py": "print('nested')\n",
            "src/utils/helper.py": "def helper(): pass\n",
        }
        result = project_builder.create_project("nested_project", files)

        assert result["success"] is True
        project_dir = Path(result["path"])
        assert (project_dir / "src" / "main.py").exists()
        assert (project_dir / "src" / "utils" / "helper.py").exists()

    def test_create_project_with_empty_content(self, project_builder):
        files = {"main.py": ""}
        result = project_builder.create_project("empty_project", files)

        assert result["success"] is True
        assert (Path(result["path"]) / "main.py").exists()

    def test_validate_project_with_multiple_files(self, project_builder):
        files = {
            "main.py": "def main(): pass\n",
            "test_main.py": "def test_main(): pass\n",
        }
        project_builder.create_project("multi_project", files)

        result = project_builder.validate_project("multi_project")
        assert result["success"] is True
        assert result["checked_files"] == 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
