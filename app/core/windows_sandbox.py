import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET

try:
    from .project_environment import ProjectTestEnvironment
    from .test_runner import TestRunner
except ImportError:
    from project_environment import ProjectTestEnvironment
    from test_runner import TestRunner


MAX_PROJECT_FILES = 5_000
MAX_PROJECT_SIZE = 100_000_000
SANDBOX_MEMORY_MB = 2048
SANDBOX_TIMEOUT_SECONDS = 240
MAX_OUTPUT_SIZE = 1_000_000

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

_GUEST_TEST_RUNNER = r'''import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

source = Path(r"C:\SandboxProject")
work = Path(r"C:\SandboxWork")
tests = work / "tests"
output_path = Path(r"C:\SandboxOutput\result.json")
python = Path(r"C:\SandboxPython\python.exe")
wheelhouse = Path(r"C:\SandboxWheelhouse")
ignored_folders = {
    ".git", ".venv", "venv", "node_modules",
    "__pycache__", "build", "dist",
}
timeout = 75
install_timeout = 60
max_output = 1_000_000

result = {
    "success": False,
    "status": "FAILED",
    "return_code": None,
    "output": "",
}

try:
    if work.exists():
        shutil.rmtree(work)

    def ignored_names(_directory, names):
        return {
            name for name in names
            if name.casefold() in ignored_folders
        }

    shutil.copytree(
        source,
        work,
        ignore=ignored_names,
    )
    if not tests.is_dir():
        result.update(status="NO_TESTS", output="Tests directory not found.")
    elif not any(tests.rglob("test*.py")):
        result.update(status="NO_TESTS", output="No test*.py files found.")
    else:
        environment = work / ".venv"
        subprocess.run(
            [str(python), "-m", "venv", str(environment)],
            cwd=str(work),
            capture_output=True,
            text=True,
            errors="replace",
            timeout=30,
            check=True,
            shell=False,
        )
        test_python = environment / "Scripts" / "python.exe"
        requirements = work / "requirements.txt"
        if requirements.is_file() and wheelhouse.is_dir():
            lines = [
                line.split("#", 1)[0].strip()
                for line in requirements.read_text(
                    encoding="utf-8-sig"
                ).splitlines()
            ]
            if any(lines):
                installed = subprocess.run(
                    [
                        str(test_python), "-m", "pip", "install",
                        "--disable-pip-version-check", "--no-index",
                        "--find-links", str(wheelhouse),
                        "-r", str(requirements),
                    ],
                    cwd=str(work),
                    capture_output=True,
                    text=True,
                    errors="replace",
                    timeout=install_timeout,
                    check=False,
                    shell=False,
                )
                if installed.returncode:
                    details = (
                        (installed.stdout or "")
                        + "\n"
                        + (installed.stderr or "")
                    )[-max_output:]
                    result.update(
                        status="DEPENDENCY_INSTALL_FAILED",
                        output=details.strip(),
                    )
                else:
                    result["output"] = (
                        (installed.stdout or "") + "\n"
                        + (installed.stderr or "")
                    )[-max_output:].strip()

        if result["status"] != "DEPENDENCY_INSTALL_FAILED":
            command = [
                str(test_python), "-m", "unittest", "discover",
                "-s", str(tests), "-p", "test*.py", "-v",
            ]

            with tempfile.TemporaryFile() as captured:
                process = subprocess.Popen(
                    command,
                    cwd=str(work),
                    stdout=captured,
                    stderr=subprocess.STDOUT,
                    shell=False,
                )
                try:
                    return_code = process.wait(timeout=timeout)
                    status = "PASSED" if return_code == 0 else "FAILED"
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
                output = captured.read(max_output).decode(
                    "utf-8",
                    errors="replace",
                )
                if output_length > max_output:
                    output = "[Earlier output truncated]\n" + output

            if status == "TIMEOUT":
                output += "\nTest execution timed out."
            result.update(
                success=status == "PASSED",
                status=status,
                return_code=return_code,
                output=output.strip(),
            )
except Exception as error:
    result.update(status="SANDBOX_ERROR", output=str(error))

temporary = output_path.with_suffix(".tmp")
temporary.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
os.replace(temporary, output_path)
'''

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
        & taskkill.exe /PID $worker.Id /T /F | Out-Null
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
    shutdown.exe /s /t 0
}
'''


class WindowsSandboxError(RuntimeError):
    pass


class WindowsSandboxRunner:
    def __init__(
        self,
        workspace_root,
        environment_root=None,
        sandbox_executable=None,
        timeout=SANDBOX_TIMEOUT_SECONDS,
    ):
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

    def run_tests(self, project_name, wheelhouse=None):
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
            wheelhouse = Path(wheelhouse)
            if (
                wheelhouse.is_symlink()
                or wheelhouse.is_junction()
                or not wheelhouse.is_dir()
            ):
                raise WindowsSandboxError(
                    "Dependency wheelhouse is missing or unsafe."
                )
            ProjectTestEnvironment._validate_wheelhouse(wheelhouse)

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

    def _project_root(self, project_name):
        root = self.workspace_root / project_name
        if root.is_symlink() or root.is_junction():
            raise WindowsSandboxError(
                "Project root cannot be a symlink or junction."
            )
        resolved = root.resolve()
        if resolved.parent != self.workspace_root or not resolved.is_dir():
            raise FileNotFoundError(f"Project not found: {resolved}")
        return resolved

    @staticmethod
    def _validate_project_tree(root):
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
                if directory.is_symlink() or directory.is_junction():
                    raise WindowsSandboxError(
                        f"Project contains a symlink or junction: {directory}"
                    )
                if name.casefold() in _PROJECT_IGNORES:
                    continue
                retained.append(name)
            directories[:] = retained

            for name in filenames:
                path = current_path / name
                if path.is_symlink() or path.is_junction():
                    raise WindowsSandboxError(
                        f"Project contains a symlink or junction: {path}"
                    )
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
    def _stage_project(cls, source, destination):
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
                if child.is_symlink() or child.is_junction():
                    raise WindowsSandboxError(
                        f"Project contains a symlink or junction: {child}"
                    )
                if name.casefold() not in _PROJECT_IGNORES:
                    retained.append(name)
            directories[:] = retained

            for name in filenames:
                source_file = source_directory / name
                if source_file.is_symlink() or source_file.is_junction():
                    raise WindowsSandboxError(
                        f"Project contains a symlink or junction: {source_file}"
                    )
                target_file = target_directory / name
                shutil.copyfile(source_file, target_file)

        cls._validate_project_tree(destination)

    @staticmethod
    def _write_config(
        config_path,
        project_root,
        tools_root,
        output_root,
        python_root,
        wheelhouse_root,
    ):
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

        for host_path, sandbox_path, read_only in mappings:
            host_path = Path(host_path)
            if (
                host_path.is_symlink()
                or host_path.is_junction()
                or not host_path.is_dir()
            ):
                raise WindowsSandboxError(
                    f"Sandbox mapping must be a real directory: {host_path}"
                )
            folder = ET.SubElement(mapped, "MappedFolder")
            ET.SubElement(folder, "HostFolder").text = str(host_path.resolve())
            ET.SubElement(folder, "SandboxFolder").text = sandbox_path
            ET.SubElement(folder, "ReadOnly").text = str(read_only).lower()

        command = (
            r"powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass "
            r"-File C:\SandboxTools\run_tests.ps1"
        )
        ET.SubElement(
            ET.SubElement(configuration, "LogonCommand"),
            "Command",
        ).text = command

        tree = ET.ElementTree(configuration)
        ET.indent(tree, space="  ")
        tree.write(config_path, encoding="utf-8", xml_declaration=True)

    def _launch(self, config_path, result_path):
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
                "still open, close it manually. No host-side test fallback "
                "was run."
            ) from error

        if not result_path.is_file():
            details = (stderr or "").strip()
            raise WindowsSandboxError(
                "Windows Sandbox closed without returning a test result. "
                "Confirm that the Windows Sandbox feature is enabled. "
                + details[-2000:]
            )

    @staticmethod
    def _read_result(result_path):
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
