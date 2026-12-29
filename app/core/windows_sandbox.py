"""Windows Sandbox runner for tests and PyInstaller builds.

Guest scripts (_GUEST_TEST_RUNNER, _GUEST_BUILD_RUNNER, _GUEST_LOGON_SCRIPT,
_GUEST_BUILD_LOGON_SCRIPT) are loaded from separate files in app/core/sandbox/
to enable linting, syntax checking, and IDE support for guest code.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional

from ._path_utils import _is_junction

from .config import (
    MAX_BUILD_OUTPUT_SIZE,
    MAX_OUTPUT_SIZE,
    MAX_PROJECT_FILES,
    MAX_PROJECT_SIZE,
    MAX_WINDOWS_PATH_UNITS,
    SANDBOX_BUILD_TIMEOUT_SECONDS,
    SANDBOX_MEMORY_MB,
    SANDBOX_TEMP_PREFIX,
    SANDBOX_TIMEOUT_SECONDS,
)

__all__ = [
    "SANDBOX_MEMORY_MB",
    "WindowsSandboxError",
    "WindowsSandboxRunner",
    "WindowsSandboxBuildRunner",
]

logger = logging.getLogger(__name__)

try:
    from .project_environment import (
        MAX_BUILD_WHEELHOUSE_SIZE,
        ProjectTestEnvironment,
    )
    from .test_runner import TestRunner
except ImportError:
    from project_environment import (
        MAX_BUILD_WHEELHOUSE_SIZE,
        ProjectTestEnvironment,
    )
    from test_runner import TestRunner


_PROJECT_IGNORES = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "build",
    "dist",
}
_IGNORE_NAMES = {name.casefold() for name in _PROJECT_IGNORES}


def _assert_not_link(path: Path, context: str = "") -> None:
    """Raise WindowsSandboxError if *path* is a symlink or junction.

    Parameters
    ----------
    path : Path
        The filesystem path to validate.
    context : str
        Extra description appended to the error message.
    """
    if path.is_symlink():
        raise WindowsSandboxError(
            f"Symlink is not allowed{f': {context}' if context else ''}: {path}"
        )
    if hasattr(Path, "is_junction") and path.is_junction():
        raise WindowsSandboxError(
            f"Junction is not allowed{f': {context}' if context else ''}: {path}"
        )
    if not hasattr(Path, "is_junction") and _is_junction(path):
        raise WindowsSandboxError(
            f"Junction is not allowed{f': {context}' if context else ''}: {path}"
        )


def _assert_real_dir(path: Path, context: str = "") -> None:
    """Validate that *path* exists as a real directory (no links).

    Combines directory-existence and link checks in one call.
    """
    if not path.is_dir():
        raise WindowsSandboxError(
            f"Expected a real directory{f': {context}' if context else ''}: {path}"
        )
    _assert_not_link(path, context)


# Load guest scripts from separate files for linting and testability.
_SANDBOX_SCRIPTS_DIR = Path(__file__).resolve().parent / "sandbox"

_GUEST_TEST_RUNNER = (_SANDBOX_SCRIPTS_DIR / "guest_test_runner.py").read_text(
    encoding="utf-8"
)

_GUEST_LOGON_SCRIPT = r'''$ErrorActionPreference = 'Stop'
$python = 'C:\SandboxPython\python.exe'
$runner = 'C:\SandboxTools\run_tests.py'
$output = 'C:\SandboxOutput\result.json'
$worker = $null
try {
    $worker = Start-Process -FilePath $python -ArgumentList @('-I', $runner) -PassThru
    $deadline = [DateTime]::UtcNow.AddSeconds(210)
    while (-not $worker.HasExited -and [DateTime]::UtcNow -lt $deadline) {
        Start-Sleep -Seconds 1
        $worker.Refresh()
    }
    if (-not $worker.HasExited) {
        # Use Stop-Process instead of taskkill.exe to avoid PID recycling.
        try { Stop-Process -Id $worker.Id -Force -ErrorAction SilentlyContinue } catch {}
        $timeoutResult = @{
            success = $false
            status = 'TIMEOUT'
            return_code = $null
            output = 'Sandbox worker exceeded its time limit.'
        } | ConvertTo-Json -Compress
        Set-Content -LiteralPath $output -Value $timeoutResult -Encoding UTF8
    }
} catch {
    $errorResult = @{
        success = $false
        status = 'SANDBOX_ERROR'
        return_code = $null
        output = $_.Exception.Message
    } | ConvertTo-Json -Compress
    Set-Content -LiteralPath $output -Value $errorResult -Encoding UTF8
} finally {
    # Windows Sandbox VM shuts down automatically when the session ends.
    # Do NOT call shutdown.exe here — it would power off the entire VM
    # and could be dangerous if sandbox isolation is compromised.
    exit 0
}
'''

_GUEST_BUILD_RUNNER = r'''import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

source = Path(r"C:\SandboxProject")
work = Path(r"C:\SandboxWork")
runtime = Path(r"C:\SandboxRuntime")
tools = Path(r"C:\SandboxTools")
output = Path(r"C:\SandboxOutput")
output_path = output / "result.json"
artifacts = output / "artifacts"
python = Path(r"C:\SandboxPython\python.exe")
wheelhouse = Path(r"C:\SandboxWheelhouse")
ignored_folders = {
    ".git", ".venv", "venv", "node_modules",
    "__pycache__", "build", "dist",
}
max_output = 1_000_000

result = {
    "success": False,
    "status": "BUILD_FAILED",
    "return_code": None,
    "output": "",
}

def append_output(current, extra):
    combined = (current + "\n" + extra).strip()
    return combined[-max_output:]

try:
    config = json.loads((tools / "build.json").read_text(encoding="utf-8"))
    if work.exists():
        shutil.rmtree(work)
    if artifacts.exists():
        shutil.rmtree(artifacts)
    artifacts.mkdir(parents=True)

    def ignored_names(_directory, names):
        return {
            name for name in names
            if name.casefold() in ignored_folders
        }

    shutil.copytree(source, work, ignore=ignored_names)
    app_name = config["app_name"]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", app_name):
        raise ValueError("Invalid application name.")
    entry = (work / config["entry_file"]).resolve()
    if not entry.is_relative_to(work.resolve()) or not entry.is_file():
        raise ValueError("Entry file is outside the staged project.")

    environment = runtime / "venv"
    created = subprocess.run(
        [str(python), "-m", "venv", str(environment)],
        cwd=str(work),
        capture_output=True,
        text=True,
        errors="replace",
        timeout=45,
        check=False,
        shell=False,
    )
    if created.returncode:
        raise RuntimeError(
            "Could not create isolated build environment.\n"
            + (created.stdout or "") + "\n" + (created.stderr or "")
        )

    build_python = environment / "Scripts" / "python.exe"
    install_environment = os.environ.copy()
    install_environment["PIP_CONFIG_FILE"] = os.devnull
    install_environment["PIP_NO_INPUT"] = "1"
    install_environment["PIP_NO_INDEX"] = "1"
    installed = subprocess.run(
        [
            str(build_python), "-m", "pip", "install",
            "--disable-pip-version-check", "--no-index",
            "--require-hashes",
            "--find-links", str(wheelhouse),
            "-r", str(tools / "build-requirements.txt"),
        ],
        cwd=str(work),
        env=install_environment,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=300,
        check=False,
        shell=False,
    )
    result["output"] = append_output(
        result["output"],
        (installed.stdout or "") + "\n" + (installed.stderr or ""),
    )
    if installed.returncode:
        result.update(
            status="DEPENDENCY_INSTALL_FAILED",
            return_code=installed.returncode,
        )
    else:
        command = [
            str(build_python), "-m", "PyInstaller",
            "--noconfirm", "--clean",
            "--name", app_name,
            "--distpath", str(artifacts / "dist"),
            "--workpath", str(runtime / "pyinstaller_work"),
            "--specpath", str(runtime / "pyinstaller_specs"),
        ]
        if config["onefile"]:
            command.append("--onefile")
        if config["windowed"]:
            command.append("--windowed")
        if config["icon"]:
            command.extend(["--icon", r"C:\SandboxIcon\app.ico"])
        command.append(str(entry))

        with tempfile.TemporaryFile() as captured:
            process = subprocess.Popen(
                command,
                cwd=str(work),
                stdout=captured,
                stderr=subprocess.STDOUT,
                shell=False,
            )
            try:
                return_code = process.wait(
                    timeout=config["build_timeout_seconds"]
                )
                status = "BUILD_SUCCEEDED" if return_code == 0 else "BUILD_FAILED"
            except subprocess.TimeoutExpired:
                subprocess.run(
                    [
                        "taskkill.exe", "/PID", str(process.pid),
                        "/T", "/F",
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                    check=False,
                    shell=False,
                )
                try:
                    return_code = process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
                status = "TIMEOUT"

            captured.seek(0, os.SEEK_END)
            output_length = captured.tell()
            captured.seek(max(0, output_length - max_output))
            log = captured.read(max_output).decode("utf-8", errors="replace")
            if output_length > max_output:
                log = "[Earlier output truncated]\n" + log

        result["output"] = append_output(result["output"], log)
        expected = (
            artifacts / "dist" / f"{app_name}.exe"
            if config["onefile"]
            else artifacts / "dist" / app_name / f"{app_name}.exe"
        )
        if status == "BUILD_SUCCEEDED" and not expected.is_file():
            status = "BUILD_FAILED"
            result["output"] = append_output(
                result["output"],
                "PyInstaller completed without the expected EXE.",
            )
        result.update(
            success=status == "BUILD_SUCCEEDED",
            status=status,
            return_code=return_code,
        )
except Exception as error:
    result.update(status="SANDBOX_ERROR", output=append_output(
        result["output"], str(error)
    ))

temporary = output_path.with_suffix(".tmp")
temporary.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
os.replace(temporary, output_path)
'''

_GUEST_BUILD_LOGON_SCRIPT = r'''$ErrorActionPreference = 'Stop'
$python = 'C:\SandboxPython\python.exe'
$runner = 'C:\SandboxTools\run_build.py'
$config = 'C:\SandboxTools\build.json'
$output = 'C:\SandboxOutput\result.json'
$worker = $null
try {
    $buildConfig = Get-Content -LiteralPath $config -Raw | ConvertFrom-Json
    $worker = Start-Process -FilePath $python -ArgumentList @('-I', $runner) -PassThru
    $deadline = [DateTime]::UtcNow.AddSeconds(
        [int]$buildConfig.sandbox_timeout_seconds
    )
    while (-not $worker.HasExited -and [DateTime]::UtcNow -lt $deadline) {
        Start-Sleep -Seconds 1
        $worker.Refresh()
    }
    if (-not $worker.HasExited) {
        # Use Stop-Process instead of taskkill.exe to avoid PID recycling.
        try { Stop-Process -Id $worker.Id -Force -ErrorAction SilentlyContinue } catch {}
        $timeoutResult = @{
            success = $false
            status = 'TIMEOUT'
            return_code = $null
            output = 'Sandbox build exceeded its time limit.'
        } | ConvertTo-Json -Compress
        Set-Content -LiteralPath $output -Value $timeoutResult -Encoding UTF8
    }
} catch {
    $errorResult = @{
        success = $false
        status = 'SANDBOX_ERROR'
        return_code = $null
        output = $_.Exception.Message
    } | ConvertTo-Json -Compress
    Set-Content -LiteralPath $output -Value $errorResult -Encoding UTF8
} finally {
    # Windows Sandbox VM shuts down automatically when the session ends.
    exit 0
}
'''


class WindowsSandboxError(RuntimeError):
    pass


class WindowsSandboxRunner:
    """Runs Python tests inside a Windows Sandbox VM."""

    def __init__(
        self,
        workspace_root: str | Path,
        environment_root: str | Path | None = None,
        sandbox_executable: str | Path | None = None,
        timeout: int = SANDBOX_TIMEOUT_SECONDS,
    ) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.environments = ProjectTestEnvironment(
            workspace_root,
            environment_root=environment_root,
        )
        self.sandbox_executable = Path(
            sandbox_executable
            or Path(os.environ.get("WINDIR", r"C:\Windows"))
            / "System32"
            / "WindowsSandbox.exe"
        )
        self.timeout = timeout

    def run_tests(
        self,
        project_name: str,
        wheelhouse: str | Path | None = None,
    ) -> dict:
        if os.name != "nt":
            raise WindowsSandboxError(
                "Windows Sandbox is available only on Windows."
            )
        if not self.sandbox_executable.is_file():
            raise WindowsSandboxError(
                "Windows Sandbox is not installed. Test execution was blocked."
            )

        test_runner = TestRunner(self.workspace_root)
        if not test_runner.has_test_files(project_name):
            return {
                "success": False,
                "status": "NO_TESTS",
                "return_code": None,
                "output": "No tests/test*.py files found.",
            }

        project_root = self._project_root(project_name)
        self._validate_project_tree(project_root)
        if wheelhouse is not None:
            wheelhouse_path = Path(wheelhouse)
            _assert_real_dir(wheelhouse_path, "wheelhouse")
            ProjectTestEnvironment._validate_wheelhouse(wheelhouse_path)

        run_root = Path(
            tempfile.mkdtemp(prefix="black_ai_sandbox_")
        )
        try:
            project = run_root / "project"
            tools = run_root / "tools"
            output = run_root / "output"
            self._stage_project(project_root, project)
            tools.mkdir()
            output.mkdir()

            (tools / "run_tests.py").write_text(
                _GUEST_TEST_RUNNER,
                encoding="utf-8",
                newline="\n",
            )
            (tools / "run_tests.ps1").write_text(
                _GUEST_LOGON_SCRIPT,
                encoding="utf-8",
                newline="\r\n",
            )
            config = run_root / "run_tests.wsb"
            self._write_config(
                config,
                project,
                tools,
                output,
                self.environments.python_executable.parent,
                wheelhouse,
            )
            result_path = output / "result.json"
            self._launch(config, result_path)
            return self._read_result(result_path)
        finally:
            self._cleanup_run_directory(run_root)

    @staticmethod
    def _cleanup_run_directory(run_root):
        deadline = time.monotonic() + 20
        while run_root.exists():
            try:
                shutil.rmtree(run_root)
                return
            except OSError as error:
                if getattr(error, "winerror", None) not in {5, 32, 33}:
                    raise
                if time.monotonic() >= deadline:
                    raise WindowsSandboxError(
                        "Windows still holds a mapped sandbox folder. "
                        "Close any remaining Sandbox window and retry cleanup "
                        "of: " + str(run_root)
                    ) from error
                time.sleep(0.5)

    def _project_root(self, project_name: str) -> Path:
        root = self.workspace_root / project_name
        _assert_not_link(root, "project root")
        resolved = root.resolve()
        if resolved.parent != self.workspace_root or not resolved.is_dir():
            raise FileNotFoundError(f"Project not found: {resolved}")
        return resolved

    @staticmethod
    def _validate_project_tree(root: Path) -> None:
        """Walk *root* and reject symlinks/junctions while counting files."""
        file_count = 0
        total_size = 0
        for current, directories, filenames in os.walk(
            root,
            topdown=True,
            followlinks=False,
        ):
            current_path = Path(current)
            retained = []
            for name in directories:
                directory = current_path / name
                try:
                    _assert_not_link(directory, str(directory))
                except WindowsSandboxError:
                    raise
                if name.casefold() in _PROJECT_IGNORES:
                    continue
                retained.append(name)
            directories[:] = retained

            for name in filenames:
                path = current_path / name
                try:
                    _assert_not_link(path, str(path))
                except WindowsSandboxError:
                    raise
                try:
                    size = path.stat().st_size
                except OSError as error:
                    raise WindowsSandboxError(
                        f"Could not inspect project file: {path}: {error}"
                    ) from error
                file_count += 1
                total_size += size
                if file_count > MAX_PROJECT_FILES:
                    raise WindowsSandboxError(
                        f"Project exceeds the {MAX_PROJECT_FILES} file limit."
                    )
                if total_size > MAX_PROJECT_SIZE:
                    raise WindowsSandboxError(
                        "Project exceeds the 100 MB sandbox input limit."
                    )

    @classmethod
    def _stage_project(cls, source: Path, destination: Path) -> None:
        """Copy *source* tree to *destination*, validating for symlinks."""
        cls._validate_project_tree(source)
        destination.mkdir()
        for current, directories, filenames in os.walk(
            source,
            topdown=True,
            followlinks=False,
        ):
            source_directory = Path(current)
            relative_directory = source_directory.relative_to(source)
            target_directory = destination / relative_directory
            target_directory.mkdir(parents=True, exist_ok=True)

            retained = []
            for name in directories:
                child = source_directory / name
                _assert_not_link(child, str(child))
                if name.casefold() not in _PROJECT_IGNORES:
                    retained.append(name)
            directories[:] = retained

            for name in filenames:
                source_file = source_directory / name
                _assert_not_link(source_file, str(source_file))
                target_file = target_directory / name
                shutil.copyfile(source_file, target_file)

        cls._validate_project_tree(destination)

    @staticmethod
    def _write_config(
        config_path: Path,
        project_root: Path,
        tools_root: Path,
        output_root: Path,
        python_root: Path,
        wheelhouse_root: Path | None,
        command_script: str = "run_tests.ps1",
        icon_root: Path | None = None,
    ) -> None:
        if command_script not in {"run_tests.ps1", "run_build.ps1"}:
            raise ValueError("Invalid Windows Sandbox command script.")
        configuration = ET.Element("Configuration")
        for key, value in (
            ("vGPU", "Disable"),
            ("Networking", "Disable"),
            ("AudioInput", "Disable"),
            ("VideoInput", "Disable"),
            ("PrinterRedirection", "Disable"),
            ("ClipboardRedirection", "Disable"),
            ("ProtectedClient", "Enable"),
            ("MemoryInMB", str(SANDBOX_MEMORY_MB)),
        ):
            ET.SubElement(configuration, key).text = value

        mapped = ET.SubElement(configuration, "MappedFolders")
        mappings = [
            (project_root, r"C:\SandboxProject", True),
            (tools_root, r"C:\SandboxTools", True),
            (output_root, r"C:\SandboxOutput", False),
            (python_root, r"C:\SandboxPython", True),
        ]
        if wheelhouse_root is not None:
            mappings.append(
                (wheelhouse_root, r"C:\SandboxWheelhouse", True)
            )
        if icon_root is not None:
            mappings.append(
                (icon_root, r"C:\SandboxIcon", True)
            )

        for host_path, sandbox_path, read_only in mappings:
            host_path_obj = Path(host_path)
            _assert_not_link(host_path_obj, f"sandbox mapping {sandbox_path}")
            if not host_path_obj.is_dir():
                raise WindowsSandboxError(
                    f"Sandbox mapping must be a real directory: {host_path_obj}"
                )
            folder = ET.SubElement(mapped, "MappedFolder")
            ET.SubElement(folder, "HostFolder").text = str(host_path_obj.resolve())
            ET.SubElement(folder, "SandboxFolder").text = sandbox_path
            ET.SubElement(folder, "ReadOnly").text = str(read_only).lower()

        command = (
            r"powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass "
            rf"-File C:\SandboxTools\{command_script}"
        )
        ET.SubElement(
            ET.SubElement(configuration, "LogonCommand"),
            "Command",
        ).text = command

        tree = ET.ElementTree(configuration)
        ET.indent(tree, space="  ")
        tree.write(config_path, encoding="utf-8", xml_declaration=True)

    def _launch(self, config_path: Path, result_path: Path) -> None:
        try:
            process = subprocess.Popen(
                [str(self.sandbox_executable), str(config_path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                errors="replace",
                shell=False,
            )
        except OSError as error:
            raise WindowsSandboxError(
                "Could not start Windows Sandbox. Confirm that the Windows "
                "Sandbox feature and hardware virtualization are enabled. "
                f"Details: {error}"
            ) from error

        try:
            _, stderr = process.communicate(timeout=self.timeout)
        except subprocess.TimeoutExpired as error:
            process.terminate()
            try:
                process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate(timeout=5)
            raise WindowsSandboxError(
                "Windows Sandbox did not finish in time. If its window is "
                "still open, close it manually. No host-side fallback was "
                "run."
            ) from error

        if not result_path.is_file():
            details = (stderr or "").strip()
            raise WindowsSandboxError(
                "Windows Sandbox closed without returning a result. "
                "Confirm that the Windows Sandbox feature is enabled. "
                + details[-2000:]
            )

    @staticmethod
    def _read_result(result_path: Path) -> dict:
        try:
            if result_path.stat().st_size > MAX_OUTPUT_SIZE + 10_000:
                raise WindowsSandboxError(
                    "Sandbox result exceeded the allowed size."
                )
            result = json.loads(
                result_path.read_text(encoding="utf-8-sig")
            )
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise WindowsSandboxError(
                f"Could not read the Windows Sandbox result: {error}"
            ) from error

        required = {"success", "status", "return_code", "output"}
        if not isinstance(result, dict) or set(result) != required:
            raise WindowsSandboxError(
                "Windows Sandbox returned a malformed test result."
            )
        if (
            type(result["success"]) is not bool
            or not isinstance(result["status"], str)
            or (
                result["return_code"] is not None
                and type(result["return_code"]) is not int
            )
            or not isinstance(result["output"], str)
        ):
            raise WindowsSandboxError(
                "Windows Sandbox returned invalid result fields."
            )
        return result


class WindowsSandboxBuildRunner:
    """Runs PyInstaller builds inside a Windows Sandbox VM."""

    def __init__(
        self,
        workspace_root: str | Path,
        environment_root: str | Path | None = None,
        sandbox_executable: str | Path | None = None,
        timeout: int = SANDBOX_BUILD_TIMEOUT_SECONDS,
    ) -> None:
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not math.isfinite(timeout)
            or timeout <= 0
            or timeout > 3600
        ):
            raise ValueError("Build timeout must be between 0 and 3600 seconds.")
        self.workspace_root = Path(workspace_root).resolve()
        self.timeout = float(timeout)
        self.sandbox = WindowsSandboxRunner(
            self.workspace_root,
            environment_root=environment_root,
            sandbox_executable=sandbox_executable,
            timeout=self.timeout + 420,
        )

    def build_project(
        self,
        project_name: str,
        entry_file: str,
        app_name: str,
        onefile: bool,
        windowed: bool,
        icon_path: str | Path | None,
        wheelhouse: str | Path,
        requirements_payload: bytes,
        output_dir: str | Path,
    ) -> dict:
        if os.name != "nt":
            raise WindowsSandboxError(
                "Windows Sandbox builds are supported only on Windows."
            )
        if not isinstance(project_name, str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}",
            project_name,
        ):
            raise ValueError("Invalid project name.")
        if not isinstance(app_name, str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}",
            app_name,
        ):
            raise ValueError("Invalid application name.")
        if type(onefile) is not bool or type(windowed) is not bool:
            raise TypeError("Build options must be booleans.")
        if not isinstance(requirements_payload, bytes) or not requirements_payload:
            raise ValueError("Build requirements were not prepared.")

        project_root = self.sandbox._project_root(project_name)
        self.sandbox._validate_project_tree(project_root)
        entry = (project_root / entry_file).resolve()
        if (
            not entry.is_relative_to(project_root)
            or not entry.is_file()
            or entry.suffix.casefold() != ".py"
        ):
            raise ValueError("Python entry file is outside the project.")
        relative_entry = entry.relative_to(project_root).as_posix()

        wheelhouse = Path(wheelhouse)
        ProjectTestEnvironment._validate_wheelhouse(
            wheelhouse,
            max_size=MAX_BUILD_WHEELHOUSE_SIZE,
        )
        output_dir_path = Path(output_dir)
        _assert_not_link(output_dir_path, "build output directory")
        output_dir_path.mkdir(parents=True, exist_ok=True)
        # Re-check after creation (race condition protection)
        _assert_not_link(output_dir_path, "build output directory")

        run_root = Path(tempfile.mkdtemp(prefix="black_ai_build_sandbox_"))
        try:
            staged_project = run_root / "project"
            tools = run_root / "tools"
            output = run_root / "output"
            icon_root = run_root / "icon" if icon_path else None
            self.sandbox._stage_project(project_root, staged_project)
            tools.mkdir()
            output.mkdir()

            if icon_path:
                icon_source = Path(icon_path).expanduser().resolve()
                _assert_not_link(icon_source, "icon file")
                if not icon_source.is_file() or icon_source.suffix.casefold() != ".ico":
                    raise ValueError("Icon must be an existing ICO file.")
                if icon_source.stat().st_size > 10_000_000:
                    raise ValueError("Icon file exceeds the 10 MB limit.")
                icon_root.mkdir()
                shutil.copyfile(icon_source, icon_root / "app.ico")

            build_timeout = max(1, math.ceil(self.timeout))
            sandbox_timeout = build_timeout + 360
            build_config = {
                "app_name": app_name,
                "entry_file": relative_entry,
                "onefile": onefile,
                "windowed": windowed,
                "icon": icon_root is not None,
                "build_timeout_seconds": build_timeout,
                "sandbox_timeout_seconds": sandbox_timeout,
            }
            (tools / "build.json").write_text(
                json.dumps(build_config, ensure_ascii=True),
                encoding="utf-8",
            )
            (tools / "build-requirements.txt").write_bytes(
                requirements_payload
            )
            (tools / "run_build.py").write_text(
                _GUEST_BUILD_RUNNER,
                encoding="utf-8",
                newline="\n",
            )
            (tools / "run_build.ps1").write_text(
                _GUEST_BUILD_LOGON_SCRIPT,
                encoding="utf-8",
                newline="\r\n",
            )

            config = run_root / "run_build.wsb"
            self.sandbox._write_config(
                config,
                staged_project,
                tools,
                output,
                self.sandbox.environments.python_executable.parent,
                wheelhouse,
                command_script="run_build.ps1",
                icon_root=icon_root,
            )
            result_path = output / "result.json"
            self.sandbox._launch(config, result_path)
            result = self.sandbox._read_result(result_path)
            result["execution_environment"] = "Windows Sandbox"
            result["output_dir"] = str(output_dir)
            if not result["success"]:
                return result

            artifact_root = output / "artifacts" / "dist"
            if onefile:
                artifact = artifact_root / f"{app_name}.exe"
                if not artifact.is_file():
                    raise WindowsSandboxError(
                        "Sandbox build succeeded without the expected EXE."
                    )
                self._validate_artifact_file(artifact)
                exe_path = output_dir / f"{app_name}.exe"
                self._publish_file(artifact, exe_path)
            else:
                artifact = artifact_root / app_name
                exe_path = artifact / f"{app_name}.exe"
                if not exe_path.is_file():
                    raise WindowsSandboxError(
                        "Sandbox build succeeded without the expected EXE."
                    )
                self._validate_artifact_file(exe_path)
                self._validate_artifact_tree(artifact)
                self._publish_directory(artifact, output_dir / app_name)

            result["app_name"] = app_name
            result["exe_path"] = str(
                output_dir / f"{app_name}.exe"
                if onefile
                else output_dir / app_name / f"{app_name}.exe"
            )
            return result
        finally:
            self.sandbox._cleanup_run_directory(run_root)

    @staticmethod
    def _validate_artifact_file(path: Path) -> None:
        if not path.is_file():
            raise WindowsSandboxError(
                "Sandbox returned an invalid EXE artifact."
            )
        _assert_not_link(path, "artifact file")
        if path.stat().st_size == 0:
            raise WindowsSandboxError(
                "Sandbox returned an empty EXE artifact."
            )
        if path.stat().st_size > MAX_BUILD_OUTPUT_SIZE:
            raise WindowsSandboxError(
                "Sandbox EXE exceeds the 1.5 GB output limit."
            )

    @staticmethod
    def _validate_artifact_tree(root: Path) -> None:
        """Validate the build output directory tree for safety."""
        if not root.is_dir():
            raise WindowsSandboxError(
                "Sandbox returned an invalid build directory."
            )
        _assert_not_link(root, "artifact tree root")
        file_count = 0
        total_size = 0
        for current, directories, filenames in os.walk(
            root,
            topdown=True,
            followlinks=False,
        ):
            current_path = Path(current)
            for name in directories:
                item = current_path / name
                _assert_not_link(item, "artifact directory")
            for name in filenames:
                item = current_path / name
                if not item.is_file():
                    raise WindowsSandboxError(
                        "Sandbox build output contains an invalid file."
                    )
                _assert_not_link(item, "artifact file")
                file_count += 1
                total_size += item.stat().st_size
                if file_count > MAX_PROJECT_FILES:
                    raise WindowsSandboxError(
                        "Sandbox build output contains too many files."
                    )
                if total_size > MAX_BUILD_OUTPUT_SIZE:
                    raise WindowsSandboxError(
                        "Sandbox build output exceeds the 1.5 GB limit."
                    )

    @staticmethod
    def _publish_file(source: Path, destination: Path) -> None:
        _assert_not_link(destination, "EXE output")
        if destination.exists() and not destination.is_file():
            raise WindowsSandboxError(
                "Existing EXE output is not a regular file."
            )
        handle, temporary_name = tempfile.mkstemp(
            prefix=f".{destination.name}.",
            suffix=".tmp",
            dir=destination.parent,
        )
        os.close(handle)
        temporary = Path(temporary_name)
        try:
            shutil.copyfile(source, temporary)
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)

    @staticmethod
    def _publish_directory(source: Path, destination: Path) -> None:
        _assert_not_link(destination, "build output directory")
        if destination.exists() and not destination.is_dir():
            raise WindowsSandboxError(
                "Existing build output is not a directory."
            )
        parent = destination.parent
        staged = Path(tempfile.mkdtemp(
            prefix=f".{destination.name}.stage-",
            dir=parent,
        ))
        backup = None
        try:
            shutil.copytree(source, staged, dirs_exist_ok=True)
            if destination.exists():
                backup = Path(tempfile.mkdtemp(
                    prefix=f".{destination.name}.backup-",
                    dir=parent,
                ))
                backup.rmdir()
                os.replace(destination, backup)
            try:
                os.replace(staged, destination)
            except OSError:
                if backup is not None and backup.exists():
                    try:
                        os.replace(backup, destination)
                        backup = None
                    except OSError as restore_error:
                        raise WindowsSandboxError(
                            "Could not publish the build output or restore "
                            f"the previous output. Previous files remain at: "
                            f"{backup}"
                        ) from restore_error
                raise
            if backup is not None:
                shutil.rmtree(backup)
                backup = None
        finally:
            if staged.exists():
                shutil.rmtree(staged)
