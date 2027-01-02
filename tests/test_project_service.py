"""Unit tests for ProjectService.

Tests cover:
- Project creation and listing
- Test execution state
- Repair workflow (prepare, apply, cancel)
- Validation and quality checks
- Edge cases and error handling
"""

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
def temp_dirs():
    """Create temporary projects and backup directories."""
    with tempfile.TemporaryDirectory() as tmpdir:
        projects = Path(tmpdir) / "projects"
        backups = Path(tmpdir) / "backups"
        projects.mkdir(parents=True)
        backups.mkdir(parents=True)
        yield projects, backups


@pytest.fixture
def language_manager():
    """Return a mock language manager."""
    lm = MagicMock()
    lm.get.return_value = "Translated text"
    return lm


@pytest.fixture
def project_service(temp_dirs, language_manager):
    """Create a ProjectService instance."""
    projects, backups = temp_dirs

    with patch("app.core.project_service.ProjectBuilder"), \
         patch("app.core.project_service.TestRunner"), \
         patch("app.core.project_service.ProjectTestEnvironment"):
        from app.core.project_service import ProjectService

        service = ProjectService(
            projects_root=projects,
            backups_dir=backups,
            language_manager=language_manager,
        )
        yield service


# ---------------------------------------------------------------------------
# Test Project Creation & Listing
# ---------------------------------------------------------------------------


class TestProjectCreation:
    """Test project creation and listing."""

    def test_create_project_success(self, project_service, temp_dirs):
        projects, _ = temp_dirs
        # Create a valid project via builder mock
        files = {"main.py": "def hello(): pass\n"}

        with patch.object(project_service.project_builder, "create_project") as mock_create:
            mock_create.return_value = {"success": True, "path": str(projects / "test_project")}
            result = project_service.create_project("test_project", files)

        assert result["success"] is True
        assert result["name"] == "test_project"

    def test_create_project_empty_name(self, project_service):
        result = project_service.create_project("", {"main.py": "x"})
        assert result["success"] is False
        assert "error" in result

    def test_create_project_empty_files(self, project_service):
        result = project_service.create_project("test_project", {})
        assert result["success"] is False
        assert "error" in result

    def test_create_project_raises_exception(self, project_service):
        with patch.object(project_service.project_builder, "create_project") as mock_create:
            mock_create.side_effect = RuntimeError("Disk full")
            result = project_service.create_project("test", {"main.py": "x"})

        assert result["success"] is False
        assert "error" in result

    def test_refresh_projects_empty(self, project_service):
        result = project_service.refresh_projects()
        assert result == []

    def test_refresh_projects_with_projects(self, project_service, temp_dirs):
        projects, _ = temp_dirs
        (projects / "alpha").mkdir()
        (projects / "beta").mkdir()

        result = project_service.refresh_projects()
        assert sorted(result) == ["alpha", "beta"]

    def test_refresh_projects_skips_symlinks(self, project_service, temp_dirs):
        projects, _ = temp_dirs
        (projects / "real").mkdir()
        link = projects / "link"
        try:
            link.symlink_to(projects / "real", target_is_directory=True)
        except OSError:
            pass  # Windows may require admin

        result = project_service.refresh_projects()
        assert "link" not in result


# ---------------------------------------------------------------------------
# Test Test Execution
# ---------------------------------------------------------------------------


class TestTestExecution:
    """Test test execution methods."""

    def test_is_test_running_false(self, project_service):
        assert project_service.is_test_running() is False

    def test_get_test_results_no_worker(self, project_service):
        result = project_service.get_test_results()
        assert result["success"] is False

    def test_start_project_tests_no_test_files(self, project_service):
        with patch("app.core.project_service.TestRunner") as MockTR:
            MockTR.return_value.has_test_files.return_value = False
            result = project_service.start_project_tests("test_project")

        assert result["success"] is False
        assert "no_tests" in result.get("error", "").lower() or "error" in result

    def test_start_project_tests_blocked_by_repair(self, project_service):
        project_service.repair_blocked_projects.add("test_project")
        result = project_service.start_project_tests("test_project")
        assert result["success"] is False

    def test_start_project_tests_blocked_by_pending_repair(self, project_service):
        project_service.repair_manager = MagicMock()
        project_service.repair_manager.pending = {"test": "data"}
        result = project_service.start_project_tests("test_project")
        assert result["success"] is False


# ---------------------------------------------------------------------------
# Test Repair Workflow
# ---------------------------------------------------------------------------


class TestRepairWorkflow:
    """Test repair preparation, apply, and cancel."""

    def test_prepare_repair_success(self, project_service):
        with patch("app.core.project_service.RepairPrepareWorker") as MockWorker:
            result = project_service.prepare_repair("test_project")

        assert result["success"] is True
        assert "worker" in result

    def test_prepare_repair_blocked(self, project_service):
        project_service.repair_blocked_projects.add("test_project")
        result = project_service.prepare_repair("test_project")
        assert result["success"] is False

    def test_prepare_repair_worker_running(self, project_service):
        mock_worker = MagicMock()
        mock_worker.isRunning.return_value = True
        project_service._repair_worker = mock_worker
        result = project_service.prepare_repair("test_project")
        assert result["success"] is False

    def test_cancel_repair_success(self, project_service):
        mock_manager = MagicMock()
        mock_manager.cancel_pending.return_value = True
        project_service.repair_manager = mock_manager
        project_service.repair_project_name = "test_project"

        result = project_service.cancel_repair()
        assert result["success"] is True
        assert project_service.repair_manager is None
        assert project_service.repair_project_name is None

    def test_cancel_repair_no_pending(self, project_service):
        result = project_service.cancel_repair()
        assert result["success"] is False

    def test_is_repair_pending_false(self, project_service):
        assert project_service.is_repair_pending() is False

    def test_is_repair_pending_true(self, project_service):
        project_service.repair_manager = MagicMock()
        project_service.repair_manager.pending = {"test": "data"}
        assert project_service.is_repair_pending() is True

    def test_is_repair_running_false(self, project_service):
        assert project_service.is_repair_running() is False

    def test_apply_repair_no_pending(self, project_service):
        result = project_service.apply_repair()
        assert result["success"] is False


# ---------------------------------------------------------------------------
# Test Validation & Quality
# ---------------------------------------------------------------------------


class TestValidation:
    """Test validation and quality checks."""

    def test_validate_project_success(self, project_service):
        with patch.object(project_service.project_builder, "validate_project") as mock_val, \
             patch.object(project_service.project_builder, "save_report") as mock_save:
            mock_val.return_value = {"success": True, "errors": []}
            mock_save.return_value = "/tmp/report.txt"

            result = project_service.validate_project("test_project")

        assert result["success"] is True
        assert "result" in result
        assert "report_path" in result

    def test_validate_project_failure(self, project_service):
        with patch.object(project_service.project_builder, "validate_project") as mock_val:
            mock_val.side_effect = RuntimeError("Validation failed")
            result = project_service.validate_project("test_project")

        assert result["success"] is False
        assert "error" in result

    def test_run_code_quality_check_success(self, project_service):
        with patch("app.core.code_validator.CodeValidator") as MockCV:
            mock_validator = MagicMock()
            mock_validator.validate_project.return_value = {"success": True, "errors": []}
            mock_validator.save_report.return_value = "/tmp/report.txt"
            MockCV.return_value = mock_validator

            result = project_service.run_code_quality_check("test_project")

        assert result["success"] is True
        assert "result" in result

    def test_run_code_quality_check_failure(self, project_service):
        with patch("app.core.code_validator.CodeValidator") as MockCV:
            MockCV.side_effect = RuntimeError("Quality check failed")
            result = project_service.run_code_quality_check("test_project")

        assert result["success"] is False
        assert "error" in result


# ---------------------------------------------------------------------------
# Test Helpers
# ---------------------------------------------------------------------------


class TestHelpers:
    """Test helper methods."""

    def test_translate_with_manager(self, project_service):
        project_service.language_manager.get.return_value = "Translated text"
        result = project_service._t("some.key")
        assert result == "Translated text"

    def test_translate_without_manager(self, temp_dirs):
        from app.core.project_service import ProjectService

        projects, backups = temp_dirs
        service = ProjectService(
            projects_root=projects,
            backups_dir=backups,
            language_manager=None,
        )
        result = service._t("fallback.key")
        assert result == "fallback.key"

    def test_reset_state(self, project_service):
        project_service.repair_manager = MagicMock()
        project_service.repair_project_name = "test"
        project_service._test_worker = MagicMock()
        project_service._repair_worker = MagicMock()

        project_service.reset_state()

        assert project_service.repair_manager is None
        assert project_service.repair_project_name is None
        assert project_service._test_worker is None
        assert project_service._repair_worker is None

    def test_show_project_details(self, project_service, temp_dirs):
        projects, _ = temp_dirs
        project_dir = projects / "test_project"
        project_dir.mkdir()
        (project_dir / "main.py").write_text("x = 1\n")

        details = project_service.show_project_details("test_project")
        assert "PROJECT: test_project" in details
        assert "main.py" in details

    def test_iter_project_files_safe(self, project_service, temp_dirs):
        projects, _ = temp_dirs
        project_dir = projects / "test"
        project_dir.mkdir()
        (project_dir / "a.py").write_text("x\n")
        (project_dir / "b.py").write_text("y\n")

        files = list(project_service.iter_project_files_safe(project_dir))
        assert len(files) == 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
