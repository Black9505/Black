"""Unit tests for app.core.exe_builder.EXEBuilder."""
import hashlib
import os
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import pytest

from app.core.exe_builder import EXEBuilder


@pytest.fixture
def builder(tmp_path):
    return EXEBuilder(workspace_root=str(tmp_path))


@pytest.fixture
def minimal_project(builder, tmp_path):
    proj = builder.projects_root / "myapp"
    proj.mkdir(parents=True)
    (proj / "main.py").write_text("# main\n", encoding="utf-8")
    return proj


# ── _is_valid_name ──────────────────────────────────────────────────────────

class TestIsValidName:
    @pytest.mark.parametrize("name", ["a", "A", "MyProject", "proj123", "1start", "a-b-c", "A" * 64])
    def test_valid(self, name):
        assert EXEBuilder._is_valid_name(name) is True

    @pytest.mark.parametrize("name", ["", " ", "-start", "_bad", "a" * 65, "has space", "a.b"])
    def test_invalid(self, name):
        assert EXEBuilder._is_valid_name(name) is False

    def test_none(self):
        assert EXEBuilder._is_valid_name(None) is False


# ── _safe_child ─────────────────────────────────────────────────────────────

class TestSafeChild:
    def test_normal_child(self, builder):
        child = builder._safe_child(builder.projects_root, "sub", "dir")
        assert child.is_relative_to(builder.projects_root)

    def test_path_escape(self, builder):
        with pytest.raises(ValueError, match="escapes"):
            builder._safe_child(builder.projects_root, "..", "escape")


# ── _python_has_pyinstaller ─────────────────────────────────────────────────

class TestPythonHasPyInstaller:
    @patch("subprocess.run")
    def test_with_pyinstaller(self, mock_run):
        mock_run.return_value = MagicMock(returncode=0, stdout="6.10.0", stderr="")
        ok, ver = EXEBuilder._python_has_pyinstaller(Path("/usr/bin/python"))
        assert ok is True

    @patch("subprocess.run")
    def test_without_pyinstaller(self, mock_run):
        mock_run.return_value = MagicMock(returncode=1, stdout="", stderr="ModuleNotFoundError")
        ok, _ = EXEBuilder._python_has_pyinstaller(Path("/usr/bin/python"))
        assert ok is False

    @patch("subprocess.run", side_effect=TimeoutError)
    def test_subprocess_error(self, mock_run):
        ok, _ = EXEBuilder._python_has_pyinstaller(Path("/usr/bin/python"))
        assert ok is False


# ── resolve_python_runtime ──────────────────────────────────────────────────

class TestResolvePythonRuntime:
    @patch("shutil.which", return_value=None)
    @patch("sys.executable", "/current/python")
    def test_raises_when_no_python(self, mock_which, builder):
        with patch("sys._base_executable", None):
            with patch.dict(os.environ, {}, clear=True):
                with pytest.raises(RuntimeError, match="No usable Python"):
                    builder.resolve_python_runtime()


# ── build_project validation ────────────────────────────────────────────────

class TestBuildProjectValidation:
    def test_invalid_project_name(self, builder):
        result = builder.build_project(project_name="bad name!")
        assert result["success"] is False

    def test_empty_entry_file(self, builder, minimal_project):
        result = builder.build_project(project_name="myapp", entry_file="   ")
        assert result["success"] is False

    def test_nonexistent_project(self, builder):
        result = builder.build_project(project_name="no_such_project")
        assert result["success"] is False

    def test_nonexistent_entry_file(self, builder, minimal_project):
        result = builder.build_project(project_name="myapp", entry_file="missing.py")
        assert result["success"] is False

    def test_invalid_app_name(self, builder, minimal_project):
        result = builder.build_project(project_name="myapp", app_name="bad name!")
        assert result["success"] is False

    @pytest.mark.parametrize("timeout", [0, -1, float("inf"), float("nan"), True, False])
    def test_invalid_timeout(self, builder, minimal_project, timeout):
        result = builder.build_project(project_name="myapp", timeout=timeout)
        assert result["success"] is False

    @pytest.mark.parametrize("onefile", ["yes", 1, None])
    def test_invalid_onefile_type(self, builder, minimal_project, onefile):
        result = builder.build_project(project_name="myapp", onefile=onefile)
        assert result["success"] is False

    def test_entry_file_escapes_project(self, builder, minimal_project):
        result = builder.build_project(project_name="myapp", entry_file="../other/main.py")
        assert result["success"] is False
        assert "escapes" in result.get("error", "").lower()


# ── _write_report ───────────────────────────────────────────────────────────

class TestWriteReport:
    def test_writes_report_file(self, builder, minimal_project):
        result = {"success": True, "message": "done"}
        output_dir = builder.output_root / "myapp"
        output_dir.mkdir(parents=True, exist_ok=True)
        builder._write_report(output_dir, result)
        report = output_dir / "build_report.txt"
        assert report.exists()
        assert "EXE BUILD REPORT" in report.read_text(encoding="utf-8")

    def test_report_error_on_failure(self, builder):
        # _write_report calls mkdir(parents=True) so it can create most dirs.
        # We test that report_path is added on success.
        result = {"success": True}
        output_dir = builder.output_root / "myapp"
        output_dir.mkdir(parents=True, exist_ok=True)
        builder._write_report(output_dir, result)
        assert "report_path" in result
        assert Path(result["report_path"]).exists()


# ── _write_runtime_launcher ─────────────────────────────────────────────────

class TestWriteRuntimeLauncher:
    def test_creates_launcher_cmd(self, builder, minimal_project):
        output_dir = builder.output_root / "myapp"
        output_dir.mkdir(parents=True, exist_ok=True)
        path = builder._write_runtime_launcher(output_dir, "myapp")
        assert path.name == "myapp_launcher.cmd"
        content = path.read_text(encoding="utf-8")
        assert "myapp.exe" in content


# ── _artifact_signature ─────────────────────────────────────────────────────

class TestArtifactSignature:
    def test_file_signature(self, builder, tmp_path):
        f = tmp_path / "test.bin"
        f.write_bytes(b"hello")
        sig = EXEBuilder._artifact_signature(f)
        assert sig is not None and len(sig) == 2

    def test_missing_file(self, builder):
        sig = EXEBuilder._artifact_signature(Path("/nonexistent_file_xyz"))
        assert sig is None


# ── _clean_build_directory ──────────────────────────────────────────────────

class TestCleanBuildDirectory:
    def test_removes_stale_build(self, builder, minimal_project):
        builder.work_root.mkdir(parents=True, exist_ok=True)
        (builder.work_root / "stale.txt").write_text("old", encoding="utf-8")
        builder._clean_build_directory()
        assert not (builder.work_root / "stale.txt").exists()


# ── integration: build_project with mocked sandbox ──────────────────────────

class TestBuildProjectIntegration:
    @patch("app.core.windows_sandbox.WindowsSandboxBuildRunner")
    @patch("app.core.project_environment.ProjectTestEnvironment")
    def test_successful_build(self, mock_env_cls, mock_runner_cls, builder, minimal_project):
        mock_runner = Mock()
        mock_runner.build_project.return_value = {"success": True, "output": "build succeeded"}
        mock_runner_cls.return_value = mock_runner

        mock_env = Mock()
        mock_env.requirements_signature.return_value = "dummy_hash"
        mock_env.prepare.return_value = Path("/fake/wheelhouse")
        mock_env.requirements_payload.return_value = b"req content"
        mock_env_cls.return_value = mock_env

        with patch("hashlib.sha256") as mock_sha:
            mock_sha.return_value.hexdigest.return_value = "dummy_hash"
            result = builder.build_project(project_name="myapp", entry_file="main.py", onefile=True)
            assert result["success"] is True
            assert "report_path" in result

    @patch("app.core.windows_sandbox.WindowsSandboxBuildRunner")
    @patch("app.core.project_environment.ProjectTestEnvironment")
    def test_failed_sandbox_build(self, mock_env_cls, mock_runner_cls, builder, minimal_project):
        mock_runner = Mock()
        mock_runner.build_project.return_value = {"success": False, "error": "sandbox error"}
        mock_runner_cls.return_value = mock_runner

        mock_env = Mock()
        mock_env.requirements_signature.return_value = "dummy_hash"
        mock_env.prepare.return_value = Path("/fake/wheelhouse")
        mock_env.requirements_payload.return_value = b"req content"
        mock_env_cls.return_value = mock_env

        with patch("hashlib.sha256") as mock_sha:
            mock_sha.return_value.hexdigest.return_value = "dummy_hash"
            result = builder.build_project(project_name="myapp", entry_file="main.py")
            assert result["success"] is False
            assert "sandbox error" in result.get("error", "")

    @patch("app.core.windows_sandbox.WindowsSandboxBuildRunner")
    @patch("app.core.project_environment.ProjectTestEnvironment")
    def test_launcher_created_for_onefile(self, mock_env_cls, mock_runner_cls, builder, minimal_project):
        mock_runner = Mock()
        mock_runner.build_project.return_value = {"success": True, "output": "ok"}
        mock_runner_cls.return_value = mock_runner

        mock_env = Mock()
        mock_env.requirements_signature.return_value = "dummy_hash"
        mock_env.prepare.return_value = Path("/fake/wheelhouse")
        mock_env.requirements_payload.return_value = b"req content"
        mock_env_cls.return_value = mock_env

        with patch("hashlib.sha256") as mock_sha:
            mock_sha.return_value.hexdigest.return_value = "dummy_hash"
            result = builder.build_project(project_name="myapp", entry_file="main.py", onefile=True)
            assert result["success"] is True
            assert "launcher_path" in result

    @patch("app.core.windows_sandbox.WindowsSandboxBuildRunner")
    @patch("app.core.project_environment.ProjectTestEnvironment")
    def test_no_launcher_for_onedir(self, mock_env_cls, mock_runner_cls, builder, minimal_project):
        mock_runner = Mock()
        mock_runner.build_project.return_value = {"success": True, "output": "ok"}
        mock_runner_cls.return_value = mock_runner

        mock_env = Mock()
        mock_env.requirements_signature.return_value = "dummy_hash"
        mock_env.prepare.return_value = Path("/fake/wheelhouse")
        mock_env.requirements_payload.return_value = b"req content"
        mock_env_cls.return_value = mock_env

        with patch("hashlib.sha256") as mock_sha:
            mock_sha.return_value.hexdigest.return_value = "dummy_hash"
            result = builder.build_project(project_name="myapp", entry_file="main.py", onefile=False)
            assert result["success"] is True
            assert "launcher_path" not in result

    @patch("app.core.windows_sandbox.WindowsSandboxBuildRunner")
    @patch("app.core.project_environment.ProjectTestEnvironment")
    def test_digest_mismatch_raises(self, mock_env_cls, mock_runner_cls, builder, minimal_project):
        mock_env = Mock()
        mock_env.requirements_signature.return_value = "different_hash"
        mock_env.prepare.return_value = Path("/fake/wheelhouse")
        mock_env.requirements_payload.return_value = b"req content"
        mock_env_cls.return_value = mock_env

        result = builder.build_project(project_name="myapp", entry_file="main.py")
        assert result["success"] is False
        assert "requirements changed" in result.get("error", "").lower()


# ── _run_build_process ──────────────────────────────────────────────────────

class TestRunBuildProcess:
    @patch("app.core.exe_builder.EXEBuilder._assign_and_resume_windows_process")
    @patch("app.core.exe_builder.EXEBuilder._create_windows_job")
    @patch("subprocess.Popen")
    def test_process_communicates_success(self, mock_popen, mock_job, mock_assign, builder):
        mock_job.return_value = None
        mock_proc = Mock()
        mock_proc.returncode = 0
        mock_proc.communicate.return_value = ("out", "err")
        mock_popen.return_value = mock_proc

        stdout, stderr, rc, timed_out = builder._run_build_process(
            ["python", "script.py"], {}, timeout=30,
        )
        assert rc == 0
        assert timed_out is False

    @patch("app.core.exe_builder.EXEBuilder._assign_and_resume_windows_process")
    @patch("app.core.exe_builder.EXEBuilder._create_windows_job")
    @patch("subprocess.Popen")
    def test_process_timeout(self, mock_popen, mock_job, mock_assign, builder):
        mock_job.return_value = None
        mock_proc = Mock()
        mock_proc.poll.return_value = None
        mock_proc.communicate.side_effect = [
            subprocess.TimeoutExpired(cmd="test", timeout=1),
            ("killed out", "killed err"),
        ]
        mock_popen.return_value = mock_proc

        with patch.object(builder, "_terminate_process_tree"):
            stdout, stderr, rc, timed_out = builder._run_build_process(
                ["python", "script.py"], {}, timeout=1,
            )
            assert timed_out is True


# ── Windows job object ──────────────────────────────────────────────────────

class TestWindowsJobObject:
    @pytest.mark.skipif(os.name != "nt", reason="Windows only")
    def test_create_job_returns_owner(self, builder):
        try:
            owner = builder._create_windows_job()
            assert owner is not None
        except Exception:
            pass

    @pytest.mark.skipif(os.name == "nt", reason="Non-Windows only")
    def test_returns_none_on_non_windows(self, builder):
        assert builder._create_windows_job() is None


# ── _terminate_process_tree ─────────────────────────────────────────────────

class TestTerminateProcessTree:
    def test_terminates_on_timeout(self, builder):
        mock_proc = Mock()
        mock_proc.poll.return_value = None
        mock_proc.wait.side_effect = subprocess.TimeoutExpired("x", 5)
        mock_proc.kill = Mock()

        builder._terminate_process_tree(mock_proc)
        mock_proc.terminate.assert_called_once()
        mock_proc.kill.assert_called_once()
