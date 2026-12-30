"""Unit tests for CodeValidator.

Tests cover:
- validate_file (syntax, unused imports, security, secrets)
- validate_project (iteration, aggregation)
- save_report
- Edge cases and error handling
"""

import ast
import json
import logging
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def temp_project():
    """Create a temporary project directory with sample files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        project = Path(tmpdir)
        yield project


@pytest.fixture
def validator(temp_project):
    """Create a CodeValidator pointing at temp_project."""
    with patch("app.core.code_validator._is_link", return_value=False):
        from app.core.code_validator import CodeValidator

        validator = CodeValidator(project_root=temp_project)
        yield validator


@pytest.fixture
def valid_python_file(temp_project):
    """Write a valid Python file to the project."""
    file_path = temp_project / "valid.py"
    file_path.write_text("import os\n\ndef hello():\n    return 'ok'\n")
    yield file_path


@pytest.fixture
def invalid_python_file(temp_project):
    """Write an invalid Python file to the project."""
    file_path = temp_project / "invalid.py"
    file_path.write_text("def broken(\n    # missing closing paren\n")
    yield file_path


# ---------------------------------------------------------------------------
# Test validate_file
# ---------------------------------------------------------------------------


class TestValidateFile:
    """Test single-file validation."""

    def test_validate_valid_file(self, validator, valid_python_file):
        issues = validator.validate_file(valid_python_file)

        assert all(issue["severity"] != "error" for issue in issues)

    def test_validate_syntax_error(self, validator, invalid_python_file):
        issues = validator.validate_file(invalid_python_file)

        assert any(issue["code"] == "SYNTAX_ERROR" for issue in issues)
        assert any(issue["severity"] == "error" for issue in issues)

    def test_validate_unused_import(self, validator, temp_project):
        file_path = temp_project / "unused.py"
        file_path.write_text("import os\nimport sys\n\ndef hello():\n    return 'ok'\n")

        issues = validator.validate_file(file_path)

        assert any(issue["code"] == "UNUSED_IMPORT" for issue in issues)

    def test_validate_no_unused_import(self, validator, temp_project):
        file_path = temp_project / "used.py"
        file_path.write_text("import os\n\ndef hello():\n    return os.getcwd()\n")

        issues = validator.validate_file(file_path)

        assert not any(issue["code"] == "UNUSED_IMPORT" for issue in issues)

    def test_validate_dynamic_eval(self, validator, temp_project):
        file_path = temp_project / "eval.py"
        file_path.write_text("eval('1 + 1')\n")

        issues = validator.validate_file(file_path)

        assert any(issue["code"] == "DYNAMIC_EXECUTION" for issue in issues)

    def test_validate_exec(self, validator, temp_project):
        file_path = temp_project / "exec.py"
        file_path.write_text("exec('print(1)')\n")

        issues = validator.validate_file(file_path)

        assert any(issue["code"] == "DYNAMIC_EXECUTION" for issue in issues)

    def test_validate_os_system(self, validator, temp_project):
        file_path = temp_project / "system.py"
        file_path.write_text("import os\nos.system('ls')\n")

        issues = validator.validate_file(file_path)

        assert any(issue["code"] == "OS_SYSTEM" for issue in issues)

    def test_validate_unsafe_pickle(self, validator, temp_project):
        file_path = temp_project / "pickle.py"
        file_path.write_text("import pickle\npickle.loads(data)\n")

        issues = validator.validate_file(file_path)

        assert any(issue["code"] == "UNSAFE_PICKLE" for issue in issues)

    def test_validate_unsafe_yaml(self, validator, temp_project):
        file_path = temp_project / "yaml.py"
        file_path.write_text("import yaml\nyaml.load(stream)\n")

        issues = validator.validate_file(file_path)

        assert any(issue["code"] == "UNSAFE_YAML" for issue in issues)

    def test_validate_shell_true(self, validator, temp_project):
        file_path = temp_project / "subprocess.py"
        file_path.write_text("import subprocess\nsubprocess.run(['ls'], shell=True)\n")

        issues = validator.validate_file(file_path)

        assert any(issue["code"] == "SHELL_TRUE" for issue in issues)

    def test_validate_secret_hardcoded(self, validator, temp_project):
        file_path = temp_project / "secret.py"
        file_path.write_text("api_key = 'my_secret_key_12345'\n")

        issues = validator.validate_file(file_path)

        assert any(issue["code"] == "POSSIBLE_SECRET" for issue in issues)

    def test_validate_placeholder_not_secret(self, validator, temp_project):
        file_path = temp_project / "placeholder.py"
        file_path.write_text("api_key = 'your_api_key'\n")

        issues = validator.validate_file(file_path)

        assert not any(issue["code"] == "POSSIBLE_SECRET" for issue in issues)

    def test_validate_long_line(self, validator, temp_project):
        file_path = temp_project / "long.py"
        file_path.write_text("x = '" + "a" * 130 + "'\n")

        issues = validator.validate_file(file_path)

        assert any(issue["code"] == "LONG_LINE" for issue in issues)

    def test_validate_todo_marker(self, validator, temp_project):
        file_path = temp_project / "todo.py"
        file_path.write_text("# TODO: fix this\n")

        issues = validator.validate_file(file_path)

        assert any(issue["code"] == "TODO_MARKER" for issue in issues)

    def test_validate_file_outside_project(self, validator, temp_project):
        outside = temp_project / ".." / "outside_project" / "outside.py"
        outside_parent = outside.parent.parent  # outside_project dir
        try:
            outside.parent.mkdir(parents=True, exist_ok=True)
            outside.write_text("print('hi')\n")

            issues = validator.validate_file(outside)

            assert any(issue["code"] == "OUTSIDE_PROJECT" for issue in issues)
        finally:
            shutil.rmtree(outside_parent, ignore_errors=True)

    def test_validate_read_error(self, validator, temp_project):
        file_path = temp_project / "binary.bin"
        file_path.write_bytes(b"\x00\x01\x02\xff\xfe")

        issues = validator.validate_file(file_path)

        # May be SYNTAX_ERROR or READ_ERROR depending on encoding
        assert any(issue["severity"] == "error" for issue in issues)


# ---------------------------------------------------------------------------
# Test validate_project
# ---------------------------------------------------------------------------


class TestValidateProject:
    """Test project-level validation."""

    def test_validate_project_valid(self, validator, temp_project):
        (temp_project / "main.py").write_text("def hello(): pass\n")

        result = validator.validate_project()

        assert result["success"] is True
        assert result["checked_files"] == 1
        assert result["errors"] == 0

    def test_validate_project_with_errors(self, validator, temp_project):
        (temp_project / "broken.py").write_text("def broken(\n")

        result = validator.validate_project()

        assert result["success"] is False
        assert result["errors"] >= 1

    def test_validate_project_no_python_files(self, validator, temp_project):
        (temp_project / "readme.txt").write_text("readme\n")

        result = validator.validate_project()

        assert result["success"] is True
        assert result["checked_files"] == 0

    def test_validate_project_nested_dirs(self, validator, temp_project):
        src = temp_project / "src" / "lib"
        src.mkdir(parents=True)
        (src / "main.py").write_text("def main(): pass\n")
        (src / "lib.py").write_text("def lib(): pass\n")

        result = validator.validate_project()

        assert result["checked_files"] == 2

    def test_validate_project_not_found(self, validator):
        # Create a validator pointing to a non-existent directory
        with patch("app.core.code_validator._is_link", return_value=False):
            from app.core.code_validator import CodeValidator

            cv = CodeValidator(project_root="/nonexistent/path")
        with pytest.raises(FileNotFoundError):
            cv.validate_project()

    def test_validate_project_with_warnings(self, validator, temp_project):
        (temp_project / "unused.py").write_text("import os\n\ndef hello(): pass\n")

        result = validator.validate_project()

        assert result["warnings"] >= 1

    def test_validate_project_ignores_skip_dirs(self, validator, temp_project):
        for dirname in ["__pycache__", ".venv", "node_modules"]:
            p = temp_project / dirname
            p.mkdir(exist_ok=True)
            (p / "file.py").write_text("import os\n")

        result = validator.validate_project()

        assert result["checked_files"] == 0

    def test_validate_project_aggregates_issues(self, validator, temp_project):
        (temp_project / "main.py").write_text("import os\neval('1')\napi_key = 'secret123456'\n")

        result = validator.validate_project()

        assert result["errors"] == 0  # no syntax errors
        assert result["warnings"] >= 2  # unused import + dynamic exec + secret


# ---------------------------------------------------------------------------
# Test save_report
# ---------------------------------------------------------------------------


class TestSaveReport:
    """Test report generation."""

    def test_save_report_success(self, validator, temp_project):
        result = {
            "success": True,
            "project": "project",
            "path": str(temp_project),
            "checked_files": 1,
            "errors": 0,
            "warnings": 0,
            "info": 0,
            "issues": [],
        }

        output = temp_project / "report.txt"
        report_path = validator.save_report(result, output_path=str(output))

        assert Path(report_path).exists()
        content = Path(report_path).read_text()
        assert "BLACK AI CODE VALIDATOR" in content
        assert "project" in content

    def test_save_report_with_issues(self, validator, temp_project):
        result = {
            "success": False,
            "project": "project",
            "path": str(temp_project),
            "checked_files": 1,
            "errors": 1,
            "warnings": 0,
            "info": 0,
            "issues": [
                {
                    "severity": "error",
                    "file": "main.py",
                    "line": 1,
                    "code": "SYNTAX_ERROR",
                    "message": "invalid syntax",
                    "recommendation": "Fix syntax",
                }
            ],
        }

        output = temp_project / "report_issues.txt"
        report_path = validator.save_report(result, output_path=str(output))

        content = Path(report_path).read_text()
        assert "SYNTAX_ERROR" in content
        assert "invalid syntax" in content

    def test_save_report_custom_output_path(self, validator, temp_project):
        result = {
            "success": True,
            "project": "project",
            "path": str(temp_project / "project"),
            "checked_files": 0,
            "errors": 0,
            "warnings": 0,
            "info": 0,
            "issues": [],
        }

        output = temp_project / "custom_report.txt"
        report_path = validator.save_report(result, output_path=str(output))

        assert Path(report_path) == output.resolve()


# ---------------------------------------------------------------------------
# Test Edge Cases
# ---------------------------------------------------------------------------


class TestEdgeCases:
    """Test edge cases and error handling."""

    def test_validate_empty_file(self, validator, temp_project):
        file_path = temp_project / "empty.py"
        file_path.write_text("")

        issues = validator.validate_file(file_path)

        assert not any(issue["severity"] == "error" for issue in issues)

    def test_validate_multiple_imports(self, validator, temp_project):
        file_path = temp_project / "multi_import.py"
        file_path.write_text("import os\nimport sys\nimport json\n\ndef hello(): pass\n")

        issues = validator.validate_file(file_path)

        unused = [i for i in issues if i["code"] == "UNUSED_IMPORT"]
        assert len(unused) >= 2

    def test_validate_from_import(self, validator, temp_project):
        file_path = temp_project / "from_import.py"
        file_path.write_text("from os import path\nfrom sys import argv\n\ndef hello(): pass\n")

        issues = validator.validate_file(file_path)

        unused = [i for i in issues if i["code"] == "UNUSED_IMPORT"]
        assert len(unused) >= 1

    def test_validate_import_alias(self, validator, temp_project):
        file_path = temp_project / "alias.py"
        file_path.write_text("import os as operating_system\n\ndef hello(): return operating_system.getcwd()\n")

        issues = validator.validate_file(file_path)

        assert not any(issue["code"] == "UNUSED_IMPORT" for issue in issues)

    def test_validate_no_imports(self, validator, temp_project):
        file_path = temp_project / "no_imports.py"
        file_path.write_text("x = 1 + 2\nprint(x)\n")

        issues = validator.validate_file(file_path)

        assert not any(issue["code"] == "UNUSED_IMPORT" for issue in issues)

    def test_validate_subprocess_without_shell(self, validator, temp_project):
        file_path = temp_project / "safe_subprocess.py"
        file_path.write_text("import subprocess\nsubprocess.run(['ls'])\n")

        issues = validator.validate_file(file_path)

        assert not any(issue["code"] == "SHELL_TRUE" for issue in issues)

    def test_validate_yaml_safe_load(self, validator, temp_project):
        file_path = temp_project / "safe_yaml.py"
        file_path.write_text("import yaml\nyaml.safe_load(stream)\n")

        issues = validator.validate_file(file_path)

        assert not any(issue["code"] == "UNSAFE_YAML" for issue in issues)

    def test_validate_fixme_marker(self, validator, temp_project):
        file_path = temp_project / "fixme.py"
        file_path.write_text("# FIXME: broken code\n")

        issues = validator.validate_file(file_path)

        assert any(issue["code"] == "TODO_MARKER" for issue in issues)

    def test_validate_secret_with_different_patterns(self, validator, temp_project):
        file_path = temp_project / "secrets.py"
        file_path.write_text(
            "password = 'mypassword123'\n"
            "token = 'mytoken456789'\n"
            "secret_key = 'mysecretkey999'\n"
        )

        issues = validator.validate_file(file_path)

        secrets = [i for i in issues if i["code"] == "POSSIBLE_SECRET"]
        assert len(secrets) >= 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
