"""Unit tests for AutoRepairManager.

Tests cover:
- Initialization and validation
- Lock/unlock mechanisms
- Prepare workflow (test → debug → patch preview)
- Apply workflow (approval → apply → test → rollback)
- Backup session validation
- Edge cases and error handling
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
def temp_dirs():
    """Create temporary workspace and backup directories."""
    with tempfile.TemporaryDirectory() as tmpdir:
        workspace = Path(tmpdir) / "workspace"
        backup = Path(tmpdir) / "backup"
        workspace.mkdir(parents=True)
        backup.mkdir(parents=True)
        yield workspace, backup


@pytest.fixture
def fake_debugger():
    """Return a callable debugger that produces a minimal valid patch."""
    debugger = MagicMock(return_value=json.dumps({
        "version": 1,
        "project": "test_project",
        "changes": [],
    }))
    return debugger


@pytest.fixture
def fake_test_runner():
    """Return a mock TestRunner."""
    runner = MagicMock()
    runner.run_tests.return_value = {
        "success": False,
        "status": "FAILED",
        "return_code": 1,
        "output": "1 failed",
    }
    return runner


@pytest.fixture
def fake_repair_patch():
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


@pytest.fixture
def auto_repair_manager(temp_dirs, fake_debugger, fake_test_runner, fake_repair_patch):
    """Create an AutoRepairManager with mocked dependencies."""
    workspace, backup = temp_dirs

    with patch("app.core.auto_repair.RepairPatch", fake_repair_patch), \
         patch("app.core.auto_repair.TestRunner", fake_test_runner), \
         patch("app.core.auto_repair._is_link", return_value=False):
        from app.core.auto_repair import AutoRepairManager

        manager = AutoRepairManager(
            workspace_root=workspace,
            debugger=fake_debugger,
            backup_root=backup,
            test_runner=fake_test_runner,
            repair_patch=fake_repair_patch,
            max_attempts=3,
        )
        yield manager


# ---------------------------------------------------------------------------
# Test __init__
# ---------------------------------------------------------------------------


class TestInit:
    """Test AutoRepairManager initialization."""

    def test_init_success(self, temp_dirs, fake_debugger):
        workspace, backup = temp_dirs
        with patch("app.core.auto_repair._is_link", return_value=False):
            from app.core.auto_repair import AutoRepairManager

            manager = AutoRepairManager(
                workspace_root=workspace,
                debugger=fake_debugger,
                backup_root=backup,
            )

        assert manager.workspace_root == workspace.resolve()
        assert manager.backup_root == backup.resolve()
        assert manager.max_attempts == 3
        assert manager.attempts == 0
        assert manager.pending is None
        assert manager.locked is False

    def test_init_raises_on_nonexistent_workspace(self, fake_debugger):
        with pytest.raises(Exception, match="does not exist"):
            from app.core.auto_repair import AutoRepairManager

            AutoRepairManager(
                workspace_root="/nonexistent/path",
                debugger=fake_debugger,
            )

    def test_init_raises_on_non_callable_debugger(self, temp_dirs):
        workspace, backup = temp_dirs

        with patch("app.core.auto_repair._is_link", return_value=False):
            from app.core.auto_repair import AutoRepairManager

            with pytest.raises(Exception, match="callable"):
                AutoRepairManager(
                    workspace_root=workspace,
                    debugger="not_callable",
                    backup_root=backup,
                )

    def test_init_raises_on_symlink_workspace(self, fake_debugger, temp_dirs):
        workspace, backup = temp_dirs

        with patch("app.core.auto_repair._is_link", return_value=True):
            from app.core.auto_repair import AutoRepairManager

            with pytest.raises(Exception, match="cannot be a link"):
                AutoRepairManager(
                    workspace_root=workspace,
                    debugger=fake_debugger,
                    backup_root=backup,
                )

    def test_init_invalid_max_attempts(self, temp_dirs, fake_debugger):
        workspace, backup = temp_dirs

        with patch("app.core.auto_repair._is_link", return_value=False):
            from app.core.auto_repair import AutoRepairManager

            with pytest.raises(Exception, match="max_attempts"):
                AutoRepairManager(
                    workspace_root=workspace,
                    debugger=fake_debugger,
                    backup_root=backup,
                    max_attempts=5,
                )


# ---------------------------------------------------------------------------
# Test _validate_name / _project_root
# ---------------------------------------------------------------------------


class TestProjectRoot:
    """Test project root resolution."""

    def test_valid_project_name(self, auto_repair_manager, temp_dirs):
        workspace, _ = temp_dirs
        project_dir = workspace / "my_project"
        project_dir.mkdir()

        root = auto_repair_manager._project_root("my_project")
        assert root == project_dir.resolve()

    def test_invalid_project_name_empty(self, auto_repair_manager):
        with pytest.raises(Exception, match="Invalid project name"):
            auto_repair_manager._project_root("")

    def test_invalid_project_name_spaces(self, auto_repair_manager):
        with pytest.raises(Exception, match="Invalid project name"):
            auto_repair_manager._project_root("my project")


# ---------------------------------------------------------------------------
# Test prepare
# ---------------------------------------------------------------------------


class TestPrepare:
    """Test patch preparation workflow."""

    def test_prepare_tests_passed(self, auto_repair_manager, temp_dirs):
        workspace, _ = temp_dirs
        auto_repair_manager.test_runner.run_tests.return_value = {
            "success": True,
            "status": "PASSED",
            "return_code": 0,
            "output": "all passed",
        }

        result = auto_repair_manager.prepare("test_project")

        assert result["status"] == "PASSED"
        assert "No repair" in result["message"]

    def test_prepare_tests_failed_creates_patch(self, auto_repair_manager, temp_dirs):
        workspace, _ = temp_dirs
        project_dir = workspace / "test_project"
        project_dir.mkdir()

        # Mock debugger to return valid patch
        auto_repair_manager.debugger.return_value = json.dumps({
            "version": 1,
            "project": "test_project",
            "changes": [],
        })

        result = auto_repair_manager.prepare("test_project")

        assert result["status"] == "PATCH_READY"
        assert auto_repair_manager.pending is not None

    def test_prepare_max_attempts_reached(self, auto_repair_manager):
        auto_repair_manager.attempts = 3

        result = auto_repair_manager.prepare("test_project")

        assert result["status"] == "MAX_ATTEMPTS"

    def test_prepare_already_pending(self, auto_repair_manager):
        auto_repair_manager.pending = {"test": "data"}

        with pytest.raises(Exception, match="already awaiting"):
            auto_repair_manager.prepare("test_project")

    def test_prepare_patch_rejected(self, auto_repair_manager):
        auto_repair_manager.debugger.return_value = "invalid json"

        result = auto_repair_manager.prepare("test_project")

        assert result["status"] == "PATCH_REJECTED"


# ---------------------------------------------------------------------------
# Test cancel_pending
# ---------------------------------------------------------------------------


class TestCancelPending:
    """Test pending patch cancellation."""

    def test_cancel_pending_success(self, auto_repair_manager):
        auto_repair_manager.pending = {"test": "data"}

        result = auto_repair_manager.cancel_pending()

        assert result is True
        assert auto_repair_manager.pending is None

    def test_cancel_pending_none(self, auto_repair_manager):
        result = auto_repair_manager.cancel_pending()

        assert result is False


# ---------------------------------------------------------------------------
# Test apply_approved
# ---------------------------------------------------------------------------


class TestApplyApproved:
    """Test patch application with approval."""

    def test_apply_without_approval(self, auto_repair_manager):
        result = auto_repair_manager.apply_approved("test_project", approved=False)

        assert result["status"] == "APPROVAL_REQUIRED"

    def test_apply_no_pending(self, auto_repair_manager):
        with pytest.raises(Exception, match="no pending"):
            auto_repair_manager.apply_approved("test_project", approved=True)

    def test_apply_project_mismatch(self, auto_repair_manager):
        auto_repair_manager.pending = {
            "project_name": "other_project",
            "root": Path("/tmp"),
            "patch": {},
            "prepared": [],
            "preview": {},
            "initial_test_result": {},
        }

        with pytest.raises(Exception, match="does not match"):
            auto_repair_manager.apply_approved("test_project", approved=True)


# ---------------------------------------------------------------------------
# Test Lock
# ---------------------------------------------------------------------------


class TestLock:
    """Test locking mechanism."""

    def test_lock_sets_state(self, auto_repair_manager):
        result = auto_repair_manager._lock("test reason")

        assert auto_repair_manager.locked is True
        assert auto_repair_manager.lock_reason == "test reason"
        assert auto_repair_manager.pending is None

    def test_ensure_unlocked_locked(self, auto_repair_manager):
        auto_repair_manager.locked = True
        auto_repair_manager.lock_reason = "test"

        with pytest.raises(Exception, match="locked"):
            auto_repair_manager._ensure_unlocked()

    def test_ensure_unlocked_unlocked(self, auto_repair_manager):
        # Should not raise
        auto_repair_manager._ensure_unlocked()


# ---------------------------------------------------------------------------
# Test Backup Validation
# ---------------------------------------------------------------------------


class TestBackupValidation:
    """Test backup session validation."""

    def test_audit_backup_sessions_empty(self, auto_repair_manager):
        result = auto_repair_manager.audit_backup_sessions()

        assert result == []

    def test_audit_backup_sessions_with_session(self, auto_repair_manager, temp_dirs):
        workspace, backup = temp_dirs
        session_dir = backup / "AUTO_REPAIR_test_20240101_000000_abc12345"
        session_dir.mkdir()

        manifest = {
            "format": 1,
            "project": "test",
            "created_at": "2024-01-01T00:00:00+00:00",
            "changes": [
                {
                    "path": "main.py",
                    "original_exists": True,
                    "backup_file": "001.bin",
                    "sha256": "a" * 64,
                }
            ],
        }

        manifest_path = session_dir / "manifest.json"
        manifest_path.write_text(json.dumps(manifest))

        backup_file = session_dir / "001.bin"
        backup_file.write_bytes(b"original content")

        result = auto_repair_manager.audit_backup_sessions()

        assert len(result) == 1
        assert result[0]["status"] in ("COMPLETE", "CORRUPT")


# ---------------------------------------------------------------------------
# Test Edge Cases
# ---------------------------------------------------------------------------


class TestEdgeCases:
    """Test edge cases and error handling."""

    def test_prepare_invalid_project_name(self, auto_repair_manager):
        with pytest.raises(Exception, match="Invalid project name"):
            auto_repair_manager.prepare("invalid name")

    def test_cancel_pending_while_locked(self, auto_repair_manager):
        auto_repair_manager.locked = True
        auto_repair_manager.pending = {"test": "data"}

        with pytest.raises(Exception, match="locked"):
            auto_repair_manager.cancel_pending()

    def test_apply_max_attempts(self, auto_repair_manager):
        auto_repair_manager.attempts = 3
        auto_repair_manager.pending = {
            "project_name": "test_project",
            "root": Path("/tmp"),
            "patch": {},
            "prepared": [],
            "preview": {},
            "initial_test_result": {},
        }

        result = auto_repair_manager.apply_approved("test_project", approved=True)

        assert result["status"] == "MAX_ATTEMPTS"

    def test_debugger_returns_empty(self, auto_repair_manager):
        auto_repair_manager.debugger.return_value = ""

        result = auto_repair_manager.prepare("test_project")

        assert result["status"] == "PATCH_REJECTED"

    def test_debugger_returns_non_json(self, auto_repair_manager):
        auto_repair_manager.debugger.return_value = "not json at all"

        result = auto_repair_manager.prepare("test_project")

        assert result["status"] == "PATCH_REJECTED"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
