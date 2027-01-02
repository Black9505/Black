"""Unit tests for app.core.test_runner.TestRunner."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

# Ensure the app package is importable.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.test_runner import TestRunner


class TestTestRunnerInit:
    """Tests for TestRunner initialization."""

    def test_default_workspace_root(self) -> None:
        """Runner should resolve a default workspace when none is provided."""
        runner = TestRunner()
        # workspace_root may or may not exist on disk — just verify it's resolved
        assert runner.workspace_root.is_absolute()

    def test_custom_workspace_root(self, tmp_path: Path) -> None:
        """Runner should use the provided workspace root."""
        runner = TestRunner(workspace_root=tmp_path)
        assert runner.workspace_root == tmp_path.resolve()

    def test_workspace_root_is_resolved(self, tmp_path: Path) -> None:
        """Workspace root should be resolved to an absolute path."""
        relative = tmp_path / "subdir"
        relative.mkdir()
        runner = TestRunner(workspace_root=relative)
        assert runner.workspace_root == relative.resolve()


class TestResolveProjectRoot:
    """Tests for _resolve_project_root method."""

    def test_valid_project_name(self, tmp_path: Path) -> None:
        """Valid project names should be accepted."""
        project_dir = tmp_path / "my_project"
        project_dir.mkdir()
        runner = TestRunner(workspace_root=tmp_path)
        root = runner._resolve_project_root("my_project")
        assert root == project_dir.resolve()

    def test_invalid_project_name_raises(self, tmp_path: Path) -> None:
        """Invalid project names should raise ValueError."""
        runner = TestRunner(workspace_root=tmp_path)
        with pytest.raises(ValueError, match="Invalid project name"):
            runner._resolve_project_root("")

    def test_invalid_project_name_with_spaces(self, tmp_path: Path) -> None:
        """Project names with spaces should be rejected."""
        runner = TestRunner(workspace_root=tmp_path)
        with pytest.raises(ValueError, match="Invalid project name"):
            runner._resolve_project_root("my project")

    def test_project_name_too_long(self, tmp_path: Path) -> None:
        """Project names exceeding 64 characters should be rejected."""
        runner = TestRunner(workspace_root=tmp_path)
        long_name = "a" * 65
        with pytest.raises(ValueError, match="Invalid project name"):
            runner._resolve_project_root(long_name)

    def test_project_name_with_special_chars(self, tmp_path: Path) -> None:
        """Project names with special characters should be rejected."""
        runner = TestRunner(workspace_root=tmp_path)
        with pytest.raises(ValueError, match="Invalid project name"):
            runner._resolve_project_root("my@project")


class TestContainsLinkOrJunction:
    """Tests for _contains_link_or_junction method."""

    def test_no_links_returns_false(self, tmp_path: Path) -> None:
        """Directories without links should return False."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        (project_dir / "tests").mkdir()
        (project_dir / "tests" / "test_foo.py").write_text("pass", encoding="utf-8")
        runner = TestRunner()
        assert runner._contains_link_or_junction(project_dir) is False

    def test_empty_directory_returns_false(self, tmp_path: Path) -> None:
        """Empty directories should return False."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        runner = TestRunner()
        assert runner._contains_link_or_junction(project_dir) is False


class TestHasTestFiles:
    """Tests for has_test_files method."""

    def test_has_test_files_returns_true(self, tmp_path: Path) -> None:
        """Projects with test files should return True."""
        project_dir = tmp_path / "my_project"
        project_dir.mkdir()
        tests_dir = project_dir / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_main.py").write_text("def test_foo(): pass", encoding="utf-8")
        runner = TestRunner(workspace_root=tmp_path)
        assert runner.has_test_files("my_project") is True

    def test_has_test_files_multiple(self, tmp_path: Path) -> None:
        """Projects with multiple test files should return True."""
        project_dir = tmp_path / "my_project"
        project_dir.mkdir()
        tests_dir = project_dir / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_main.py").write_text("def test_foo(): pass", encoding="utf-8")
        (tests_dir / "test_utils.py").write_text("def test_bar(): pass", encoding="utf-8")
        runner = TestRunner(workspace_root=tmp_path)
        assert runner.has_test_files("my_project") is True

    def test_no_test_files_returns_false(self, tmp_path: Path) -> None:
        """Projects without test files should return False."""
        project_dir = tmp_path / "my_project"
        project_dir.mkdir()
        runner = TestRunner(workspace_root=tmp_path)
        assert runner.has_test_files("my_project") is False

    def test_no_tests_directory_returns_false(self, tmp_path: Path) -> None:
        """Projects without a tests directory should return False."""
        project_dir = tmp_path / "my_project"
        project_dir.mkdir()
        (project_dir / "main.py").write_text("pass", encoding="utf-8")
        runner = TestRunner(workspace_root=tmp_path)
        assert runner.has_test_files("my_project") is False

    def test_project_not_found_raises(self, tmp_path: Path) -> None:
        """Non-existent projects should raise FileNotFoundError."""
        runner = TestRunner(workspace_root=tmp_path)
        with pytest.raises(FileNotFoundError, match="Project not found"):
            runner.has_test_files("nonexistent")


class TestRunTests:
    """Tests for run_tests method."""

    def test_run_tests_returns_dict(self, tmp_path: Path) -> None:
        """run_tests should return a dict even on non-Windows."""
        project_dir = tmp_path / "my_project"
        project_dir.mkdir()
        tests_dir = project_dir / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_main.py").write_text("pass", encoding="utf-8")
        runner = TestRunner(workspace_root=tmp_path)
        result = runner.run_tests("my_project", timeout=30)
        assert isinstance(result, dict)
        assert "success" in result
        assert "status" in result
        assert "execution_environment" in result


class TestSaveReport:
    """Tests for save_report method."""

    def test_save_report_writes_file(self, tmp_path: Path) -> None:
        """save_report should write a report file."""
        project_dir = tmp_path / "my_project"
        project_dir.mkdir()
        runner = TestRunner(workspace_root=tmp_path)
        result = {
            "success": True,
            "status": "PASSED",
            "output": "All tests passed.",
            "execution_environment": "Windows Sandbox",
        }
        report_path = runner.save_report("my_project", result)
        report_file = Path(report_path)
        assert report_file.exists()
        content = report_file.read_text(encoding="utf-8")
        assert "BLACK AI TEST RUNNER" in content
        assert "my_project" in content
        assert "PASSED" in content

    def test_save_report_missing_project_raises(self, tmp_path: Path) -> None:
        """save_report should raise for non-existent projects."""
        runner = TestRunner(workspace_root=tmp_path)
        result = {"success": True, "status": "PASSED", "output": ""}
        with pytest.raises(FileNotFoundError, match="Project not found"):
            runner.save_report("nonexistent", result)

    def test_save_report_includes_output(self, tmp_path: Path) -> None:
        """save_report should include the test output in the report."""
        project_dir = tmp_path / "my_project"
        project_dir.mkdir()
        runner = TestRunner(workspace_root=tmp_path)
        result = {
            "success": False,
            "status": "FAILED",
            "output": "AssertionError: expected 2, got 1",
            "execution_environment": "Windows Sandbox",
        }
        report_path = runner.save_report("my_project", result)
        content = Path(report_path).read_text(encoding="utf-8")
        assert "AssertionError" in content
