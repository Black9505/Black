"""Integration tests for the complete project workflow.

Tests cover:
- Project creation → validation → report generation
- Auto-repair prepare → cancel workflow
- CodeValidator integration with project files
"""

import json
import logging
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
    """Create a temporary workspace with backup directory."""
    with tempfile.TemporaryDirectory() as tmpdir:
        workspace = Path(tmpdir) / "workspace"
        backup = Path(tmpdir) / "backup"
        workspace.mkdir(parents=True)
        backup.mkdir(parents=True)
        yield workspace, backup


@pytest.fixture
def mock_debugger():
    """Return a debugger that produces valid patches."""
    debugger = MagicMock(return_value=json.dumps({
        "version": 1,
        "project": "test_project",
        "changes": [],
    }))
    return debugger


@pytest.fixture
def mock_test_runner():
    """Return a test runner that reports failures (to trigger repair)."""
    runner = MagicMock()
    runner.run_tests.return_value = {
        "success": False,
        "status": "FAILED",
        "return_code": 1,
        "output": "1 failed",
    }
    return runner


@pytest.fixture
def mock_repair_patch():
    """Return a mock RepairPatch."""
    patch_obj = MagicMock()
    patch_obj.VERSION = 1
    patch_obj._validate_relative_path.side_effect = lambda p: Path(p)
    patch_obj._is_link.side_effect = lambda p: False
    patch_obj._get_project_root.side_effect = lambda r: r
    patch_obj._file_snapshot.side_effect = lambda p: (b"", b"")
    patch_obj._file_hash.return_value = "a" * 64
    patch_obj._assert_no_links.side_effect = lambda p: None
    return patch_obj


# ---------------------------------------------------------------------------
# Test Project Creation → Validation → Report
# ---------------------------------------------------------------------------


class TestProjectWorkflow:
    """Integration test for project creation and validation."""

    def test_create_and_validate_project(self, temp_workspace):
        """Test creating a project and validating it with CodeValidator."""
        workspace, backup = temp_workspace

        from app.core.project_builder import ProjectBuilder
        from app.core.code_validator import CodeValidator

        builder = ProjectBuilder(workspace_root=workspace)
        files = {
            "main.py": "def hello():\n    return 'world'\n",
            "utils.py": "def helper():\n    return 42\n",
        }
        result = builder.create_project("test_project", files)

        assert result["success"] is True
        assert Path(result["path"]).is_dir()

        # Validate with CodeValidator
        validator = CodeValidator(project_root=workspace)
        validation = validator.validate_project("test_project")

        assert validation["success"] is True
        assert validation["checked_files"] == 2
        assert validation["errors"] == 0

    def test_create_project_with_errors_and_validate(self, temp_workspace):
        """Test creating a project with syntax errors and validating."""
        workspace, backup = temp_workspace

        from app.core.project_builder import ProjectBuilder
        from app.core.code_validator import CodeValidator

        builder = ProjectBuilder(workspace_root=workspace)
        files = {
            "main.py": "def broken(\n    # missing paren\n",
        }
        result = builder.create_project("broken_project", files)

        assert result["success"] is True

        # Validate — should find syntax errors
        validator = CodeValidator(project_root=workspace)
        validation = validator.validate_project("broken_project")

        assert validation["success"] is False
        assert validation["errors"] >= 1

    def test_create_project_and_save_report(self, temp_workspace):
        """Test creating a project and saving a validation report."""
        workspace, backup = temp_workspace

        from app.core.project_builder import ProjectBuilder
        from app.core.code_validator import CodeValidator

        builder = ProjectBuilder(workspace_root=workspace)
        files = {
            "main.py": "import os\n\ndef hello(): return 'ok'\n",
        }
        builder.create_project("report_project", files)

        validator = CodeValidator(project_root=workspace)
        validation = validator.validate_project("report_project")

        report_path = validator.save_report(validation)
        assert Path(report_path).exists()
        content = Path(report_path).read_text()
        assert "BLACK AI CODE VALIDATOR" in content


# ---------------------------------------------------------------------------
# Test AutoRepair Prepare → Cancel
# ---------------------------------------------------------------------------


class TestAutoRepairWorkflow:
    """Integration test for auto-repair workflow."""

    def test_prepare_and_cancel_patch(self, temp_workspace, mock_debugger, mock_test_runner, mock_repair_patch):
        """Test preparing a patch and then cancelling it."""
        workspace, backup = temp_workspace

        from app.core.auto_repair import AutoRepairManager

        manager = AutoRepairManager(
            workspace_root=workspace,
            debugger=mock_debugger,
            backup_root=backup,
            test_runner=mock_test_runner,
            repair_patch=mock_repair_patch,
            max_attempts=3,
        )

        # Create a project directory
        project_dir = workspace / "test_project"
        project_dir.mkdir()

        # Prepare should create a pending patch
        result = manager.prepare("test_project")

        assert result["status"] == "PATCH_READY"
        assert manager.pending is not None

        # Cancel should clear the pending patch
        cancelled = manager.cancel_pending()
        assert cancelled is True
        assert manager.pending is None

    def test_prepare_twice_raises_error(self, temp_workspace, mock_debugger, mock_test_runner, mock_repair_patch):
        """Test that preparing twice raises an error."""
        workspace, backup = temp_workspace

        from app.core.auto_repair import AutoRepairManager

        manager = AutoRepairManager(
            workspace_root=workspace,
            debugger=mock_debugger,
            backup_root=backup,
            test_runner=mock_test_runner,
            repair_patch=mock_repair_patch,
            max_attempts=3,
        )

        project_dir = workspace / "test_project"
        project_dir.mkdir()

        manager.prepare("test_project")

        # Second prepare should raise
        with pytest.raises(Exception, match="already awaiting"):
            manager.prepare("test_project")


# ---------------------------------------------------------------------------
# Test ProjectBuilder + AutoRepair Integration
# ---------------------------------------------------------------------------


class TestProjectRepairIntegration:
    """Integration test for project creation and repair workflow."""

    def test_create_project_and_prepare_repair(self, temp_workspace, mock_debugger, mock_test_runner, mock_repair_patch):
        """Test creating a project and preparing a repair."""
        workspace, backup = temp_workspace

        from app.core.project_builder import ProjectBuilder
        from app.core.auto_repair import AutoRepairManager

        # Create project
        builder = ProjectBuilder(workspace_root=workspace)
        files = {
            "main.py": "def hello():\n    return 'world'\n",
        }
        builder.create_project("repair_test", files)

        # Prepare repair
        manager = AutoRepairManager(
            workspace_root=workspace,
            debugger=mock_debugger,
            backup_root=backup,
            test_runner=mock_test_runner,
            repair_patch=mock_repair_patch,
            max_attempts=3,
        )

        result = manager.prepare("repair_test")
        assert result["status"] == "PATCH_READY"


# ---------------------------------------------------------------------------
# Test CodeValidator + ProjectBuilder Integration
# ---------------------------------------------------------------------------


class TestValidatorProjectIntegration:
    """Integration test for CodeValidator and ProjectBuilder."""

    def test_validate_created_project_with_secrets(self, temp_workspace):
        """Test that CodeValidator detects secrets in created projects."""
        workspace, backup = temp_workspace

        from app.core.project_builder import ProjectBuilder
        from app.core.code_validator import CodeValidator

        builder = ProjectBuilder(workspace_root=workspace)
        files = {
            "main.py": "api_key = 'hardcoded_secret_12345'\n",
        }
        builder.create_project("secret_project", files)

        validator = CodeValidator(project_root=workspace)
        validation = validator.validate_project("secret_project")

        # Should have warnings about possible secrets
        assert any(issue["code"] == "POSSIBLE_SECRET" for issue in validation["issues"])

    def test_validate_created_project_with_unused_imports(self, temp_workspace):
        """Test that CodeValidator detects unused imports."""
        workspace, backup = temp_workspace

        from app.core.project_builder import ProjectBuilder
        from app.core.code_validator import CodeValidator

        builder = ProjectBuilder(workspace_root=workspace)
        files = {
            "main.py": "import os\nimport sys\n\ndef hello(): pass\n",
        }
        builder.create_project("unused_import_project", files)

        validator = CodeValidator(project_root=workspace)
        validation = validator.validate_project("unused_import_project")

        # Should have warnings about unused imports
        unused = [i for i in validation["issues"] if i["code"] == "UNUSED_IMPORT"]
        assert len(unused) >= 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
