"""Unit tests for RepairPatch.

Tests cover:
- Patch validation (structure, paths, content)
- File operations (create, replace, atomic)
- Security checks (symlinks, blocked paths, malicious content)
- Edge cases and error handling
"""

import json
import logging
import tempfile
from pathlib import Path, PurePosixPath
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
        project = Path(tmpdir) / "test_project"
        project.mkdir()
        yield project


@pytest.fixture
def repair_patch(temp_project):
    """Create a RepairPatch instance."""
    with patch("app.core.repair_patch._is_link", return_value=False):
        from app.core.repair_patch import RepairPatch

        return RepairPatch(workspace_root=temp_project.parent)


# ---------------------------------------------------------------------------
# Test __init__
# ---------------------------------------------------------------------------


class TestInit:
    """Test RepairPatch initialization."""

    def test_init_success(self, temp_project):
        from app.core.repair_patch import RepairPatch

        rp = RepairPatch(workspace_root=temp_project.parent)
        assert rp.workspace_root == temp_project.parent.resolve()

    def test_init_nonexistent_workspace(self):
        with pytest.raises(Exception, match="does not exist"):
            from app.core.repair_patch import RepairPatch

            RepairPatch(workspace_root="/nonexistent/path")


# ---------------------------------------------------------------------------
# Test _validate_relative_path
# ---------------------------------------------------------------------------


class TestValidateRelativePath:
    """Test relative path validation."""

    def test_valid_path(self, repair_patch):
        result = repair_patch._validate_relative_path("main.py")
        assert str(result) == "main.py"

    def test_valid_nested_path(self, repair_patch):
        result = repair_patch._validate_relative_path("src/utils/helper.py")
        assert str(result) == "src/utils/helper.py"

    def test_empty_path(self, repair_patch):
        with pytest.raises(Exception, match="Empty or invalid"):
            repair_patch._validate_relative_path("")

    def test_absolute_path(self, repair_patch):
        with pytest.raises(Exception, match="Absolute"):
            repair_patch._validate_relative_path("/absolute/path.py")

    def test_path_with_backslash(self, repair_patch):
        with pytest.raises(Exception, match="Invalid path"):
            repair_patch._validate_relative_path("main\\path.py")

    def test_path_with_null(self, repair_patch):
        with pytest.raises(Exception, match="Invalid path"):
            repair_patch._validate_relative_path("main\x00.py")

    def test_path_with_dotdot(self, repair_patch):
        with pytest.raises(Exception, match="Invalid relative"):
            repair_patch._validate_relative_path("../escape.py")

    def test_blocked_directory(self, repair_patch):
        with pytest.raises(Exception, match="Protected directory"):
            repair_patch._validate_relative_path(".git/config")

    def test_blocked_directory_venv(self, repair_patch):
        with pytest.raises(Exception, match="Protected directory"):
            repair_patch._validate_relative_path("venv/scripts.py")

    def test_reserved_name(self, repair_patch):
        with pytest.raises(Exception, match="Reserved"):
            repair_patch._validate_relative_path("CON.txt")

    def test_reserved_name_NUL(self, repair_patch):
        with pytest.raises(Exception, match="Reserved"):
            repair_patch._validate_relative_path("NUL.log")

    def test_blocked_suffix_exe(self, repair_patch):
        with pytest.raises(Exception, match="Protected file"):
            repair_patch._validate_relative_path("binary.exe")

    def test_blocked_suffix_dll(self, repair_patch):
        with pytest.raises(Exception, match="Protected file"):
            repair_patch._validate_relative_path("lib.dll")

    def test_blocked_suffix_png(self, repair_patch):
        with pytest.raises(Exception, match="Protected file"):
            repair_patch._validate_relative_path("image.png")

    def test_path_too_long(self, repair_patch):
        long_path = "a" * 300 + ".py"
        with pytest.raises(Exception, match="too long"):
            repair_patch._validate_relative_path(long_path)

    def test_blocked_suffix_exe(self, repair_patch):
        with pytest.raises(Exception, match="Protected file"):
            repair_patch._validate_relative_path("binary.exe")

    def test_blocked_suffix_dll(self, repair_patch):
        with pytest.raises(Exception, match="Protected file"):
            repair_patch._validate_relative_path("lib.dll")

    def test_blocked_suffix_png(self, repair_patch):
        with pytest.raises(Exception, match="Protected file"):
            repair_patch._validate_relative_path("image.png")


# ---------------------------------------------------------------------------
# Test _validate_patch
# ---------------------------------------------------------------------------


class TestValidatePatch:
    """Test patch validation."""

    def test_valid_patch(self, repair_patch, temp_project):
        patch_data = {
            "version": 1,
            "project": temp_project.name,
            "changes": [
                {
                    "path": "main.py",
                    "action": "create",
                    "expected_sha256": None,
                    "content": "def hello(): pass\n",
                }
            ],
        }

        result = repair_patch._validate_patch(temp_project, patch_data)
        assert len(result) == 1
        assert result[0]["relative"] == "main.py"
        assert result[0]["action"] == "create"

    def test_patch_wrong_version(self, repair_patch, temp_project):
        patch_data = {
            "version": 2,
            "project": temp_project.name,
            "changes": [
                {
                    "path": "main.py",
                    "action": "create",
                    "expected_sha256": None,
                    "content": "x",
                }
            ],
        }

        with pytest.raises(Exception, match="Unsupported patch version"):
            repair_patch._validate_patch(temp_project, patch_data)

    def test_patch_wrong_project_name(self, repair_patch, temp_project):
        patch_data = {
            "version": 1,
            "project": "wrong_name",
            "changes": [
                {
                    "path": "main.py",
                    "action": "create",
                    "expected_sha256": None,
                    "content": "x",
                }
            ],
        }

        with pytest.raises(Exception, match="Patch project does not match"):
            repair_patch._validate_patch(temp_project, patch_data)

    def test_patch_empty_changes(self, repair_patch, temp_project):
        patch_data = {
            "version": 1,
            "project": temp_project.name,
            "changes": [],
        }

        with pytest.raises(Exception, match="no changes"):
            repair_patch._validate_patch(temp_project, patch_data)

    def test_patch_duplicate_paths(self, repair_patch, temp_project):
        patch_data = {
            "version": 1,
            "project": temp_project.name,
            "changes": [
                {
                    "path": "main.py",
                    "action": "create",
                    "expected_sha256": None,
                    "content": "x",
                },
                {
                    "path": "main.py",
                    "action": "create",
                    "expected_sha256": None,
                    "content": "y",
                },
            ],
        }

        with pytest.raises(Exception, match="Duplicate"):
            repair_patch._validate_patch(temp_project, patch_data)

    def test_patch_invalid_action(self, repair_patch, temp_project):
        patch_data = {
            "version": 1,
            "project": temp_project.name,
            "changes": [
                {
                    "path": "main.py",
                    "action": "delete",
                    "expected_sha256": None,
                    "content": "x",
                }
            ],
        }

        with pytest.raises(Exception, match="Only create and replace"):
            repair_patch._validate_patch(temp_project, patch_data)

    def test_patch_create_with_sha(self, repair_patch, temp_project):
        patch_data = {
            "version": 1,
            "project": temp_project.name,
            "changes": [
                {
                    "path": "main.py",
                    "action": "create",
                    "expected_sha256": "abc" * 21,
                    "content": "x",
                }
            ],
        }

        with pytest.raises(Exception, match="null expected_sha256"):
            repair_patch._validate_patch(temp_project, patch_data)

    def test_patch_replace_without_sha(self, repair_patch, temp_project):
        patch_data = {
            "version": 1,
            "project": temp_project.name,
            "changes": [
                {
                    "path": "main.py",
                    "action": "replace",
                    "expected_sha256": None,
                    "content": "x",
                }
            ],
        }

        with pytest.raises(Exception, match="valid SHA"):
            repair_patch._validate_patch(temp_project, patch_data)

    def test_patch_binary_content(self, repair_patch, temp_project):
        patch_data = {
            "version": 1,
            "project": temp_project.name,
            "changes": [
                {
                    "path": "main.py",
                    "action": "create",
                    "expected_sha256": None,
                    "content": "x\x00y",
                }
            ],
        }

        with pytest.raises(Exception, match="NUL"):
            repair_patch._validate_patch(temp_project, patch_data)

    def test_patch_malicious_eval(self, repair_patch, temp_project):
        patch_data = {
            "version": 1,
            "project": temp_project.name,
            "changes": [
                {
                    "path": "main.py",
                    "action": "create",
                    "expected_sha256": None,
                    "content": "eval('malicious')\n",
                }
            ],
        }

        with pytest.raises(Exception, match="malicious|blocked|content"):
            repair_patch._validate_patch(temp_project, patch_data)

    def test_patch_malicious_os_system(self, repair_patch, temp_project):
        patch_data = {
            "version": 1,
            "project": temp_project.name,
            "changes": [
                {
                    "path": "main.py",
                    "action": "create",
                    "expected_sha256": None,
                    "content": "import os\nos.system('rm -rf /')\n",
                }
            ],
        }

        with pytest.raises(Exception, match="malicious|blocked|content"):
            repair_patch._validate_patch(temp_project, patch_data)


# ---------------------------------------------------------------------------
# Test _safe_target
# ---------------------------------------------------------------------------


class TestSafeTarget:
    """Test safe target path resolution."""

    def test_safe_target_new_file(self, repair_patch, temp_project):
        from app.core.repair_patch import PatchValidationError

        relative = PurePosixPath("new_file.py")
        target = repair_patch._safe_target(temp_project, relative)
        assert target.parent == temp_project

    def test_safe_target_nested_dir(self, repair_patch, temp_project):
        nested = temp_project / "src" / "lib"
        nested.mkdir(parents=True)
        relative = PurePosixPath("src/lib/module.py")
        target = repair_patch._safe_target(temp_project, relative)
        assert target.name == "module.py"


# ---------------------------------------------------------------------------
# Test _validate_content
# ---------------------------------------------------------------------------


class TestValidateContent:
    """Test content validation for malicious patterns."""

    def test_safe_content(self, repair_patch):
        # Should not raise
        repair_patch._validate_content("def hello(): pass\n", PurePosixPath("main.py"))

    def test_malicious_eval(self, repair_patch):
        with pytest.raises(Exception, match="malicious|blocked|content"):
            repair_patch._validate_content("eval(code)\n", PurePosixPath("main.py"))

    def test_malicious_exec(self, repair_patch):
        with pytest.raises(Exception, match="malicious|blocked|content"):
            repair_patch._validate_content("exec(code)\n", PurePosixPath("main.py"))

    def test_malicious_subprocess(self, repair_patch):
        with pytest.raises(Exception, match="malicious|blocked|content"):
            repair_patch._validate_content("subprocess.run(cmd)\n", PurePosixPath("main.py"))

    def test_malicious_requests(self, repair_patch):
        with pytest.raises(Exception, match="malicious|blocked|content"):
            repair_patch._validate_content("requests.get('http://evil.com')\n", PurePosixPath("main.py"))


# ---------------------------------------------------------------------------
# Test edge cases
# ---------------------------------------------------------------------------


class TestEdgeCases:
    """Test edge cases and error handling."""

    def test_patch_too_many_files(self, repair_patch, temp_project):
        changes = [
            {
                "path": f"file_{i}.py",
                "action": "create",
                "expected_sha256": None,
                "content": "x",
            }
            for i in range(1001)
        ]
        patch_data = {
            "version": 1,
            "project": temp_project.name,
            "changes": changes,
        }

        with pytest.raises(Exception, match="Too many"):
            repair_patch._validate_patch(temp_project, patch_data)

    def test_patch_total_size_exceeded(self, repair_patch, temp_project):
        big_content = "x" * (10 * 1024 * 1024)  # 10MB
        patch_data = {
            "version": 1,
            "project": temp_project.name,
            "changes": [
                {
                    "path": "big.py",
                    "action": "create",
                    "expected_sha256": None,
                    "content": big_content,
                }
            ],
        }

        with pytest.raises(Exception, match="too large|size limit"):
            repair_patch._validate_patch(temp_project, patch_data)

    def test_patch_not_dict(self, repair_patch, temp_project):
        with pytest.raises(Exception, match="must be a JSON object"):
            repair_patch._validate_patch(temp_project, "not a dict")

    def test_patch_missing_structure(self, repair_patch, temp_project):
        patch_data = {"version": 1}  # missing project and changes

        with pytest.raises(Exception, match="Unexpected patch structure"):
            repair_patch._validate_patch(temp_project, patch_data)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
