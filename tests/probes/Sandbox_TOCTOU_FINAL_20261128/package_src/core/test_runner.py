from pathlib import Path
import subprocess
import sys
import re
import os
import shutil


class TestRunner:
    def __init__(self, workspace_root=None):
        self.workspace_root = Path(
            workspace_root or (
                Path(sys.executable).resolve().parent / "projects"
                if getattr(sys, "frozen", False)
                else Path(__file__).resolve().parents[2] / "projects"
            )
        ).resolve()

    def _resolve_project_root(self, project_name):
        if (
            not isinstance(project_name, str)
            or not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}",
                project_name
            )
        ):
            raise ValueError("Invalid project name.")

        candidate = self.workspace_root / project_name

        if candidate.is_symlink() or candidate.is_junction():
            raise ValueError("Project root cannot be a symlink or junction.")

        root = candidate.resolve()

        try:
            root.relative_to(self.workspace_root)
        except ValueError:
            raise ValueError("Project path is outside workspace.")

        return root

    def _contains_link_or_junction(self, root):
        """Fail closed if a test tree contains links or junctions."""
        pending = [Path(root)]

        while pending:
            directory = pending.pop()

            try:
                if directory.is_symlink() or directory.is_junction():
                    return True

                entries = list(directory.iterdir())
            except OSError:
                return True

            for entry in entries:
                try:
                    if entry.is_symlink() or entry.is_junction():
                        return True

                    if entry.is_dir():
                        pending.append(entry)
                except OSError:
                    return True

        return False


    def _resolve_python_interpreter(self):
        candidates = []

        configured = os.environ.get("BLACK_AI_PYTHON")
        if configured:
            candidates.append(("BLACK_AI_PYTHON", Path(configured)))

        for parent in (self.workspace_root, *self.workspace_root.parents):
            candidates.append((
                "workspace venv",
                parent / ".venv" / "Scripts" / "python.exe"
            ))

        if not getattr(sys, "frozen", False):
            candidates.append(("current interpreter", Path(sys.executable)))

        path_python = shutil.which("python")
        if path_python:
            candidates.append(("PATH python", Path(path_python)))

        path_python3 = shutil.which("python3")
        if path_python3:
            candidates.append(("PATH python3", Path(path_python3)))

        base_python = getattr(sys, "_base_executable", None)
        if base_python:
            candidates.append(("base interpreter", Path(base_python)))

        self.last_runtime_diagnostics = []
        checked = set()

        frozen_executable = None
        if getattr(sys, "frozen", False):
            try:
                frozen_executable = Path(sys.executable).resolve()
            except (OSError, RuntimeError):
                pass

        for label, candidate in candidates:
            try:
                candidate = candidate.expanduser().resolve()
            except (OSError, RuntimeError) as error:
                self.last_runtime_diagnostics.append(
                    f"{label}: invalid path: {error}"
                )
                continue

            key = str(candidate).casefold()
            if key in checked:
                continue
            checked.add(key)

            if frozen_executable is not None and candidate == frozen_executable:
                self.last_runtime_diagnostics.append(
                    f"{label}: rejected packaged application executable"
                )
                continue

            if candidate.parent.name.casefold() == "windowsapps":
                self.last_runtime_diagnostics.append(
                    f"{label}: skipped WindowsApps execution alias: {candidate}"
                )
                continue

            if not candidate.is_file():
                self.last_runtime_diagnostics.append(
                    f"{label}: not found: {candidate}"
                )
                continue

            try:
                result = subprocess.run(
                    [
                        str(candidate),
                        "-c",
                        "import sys; print(sys.executable)"
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    errors="replace",
                    timeout=5,
                    check=False,
                    shell=False
                )
            except (OSError, subprocess.TimeoutExpired) as error:
                self.last_runtime_diagnostics.append(
                    f"{label}: interpreter check failed: {error}"
                )
                continue

            if result.returncode == 0:
                self.last_runtime_diagnostics.append(
                    f"{label}: selected {candidate}"
                )
                return candidate

            details = (result.stderr or result.stdout or "").strip()
            self.last_runtime_diagnostics.append(
                f"{label}: unusable interpreter: {candidate}; "
                f"exit={result.returncode}; {details}"
            )

        return None

    def run_tests(self, project_name, timeout=120):
        root = self._resolve_project_root(project_name)

        if not root.is_dir():
            raise FileNotFoundError(f"Project not found: {root}")

        test_dir = root / "tests"

        if test_dir.is_symlink() or test_dir.is_junction():
            return {
                "success": False,
                "status": "UNSAFE_TEST_PATH",
                "return_code": None,
                "output": "Tests directory cannot be a symlink or junction."
            }

        if not test_dir.is_dir():
            return {
                "success": False,
                "status": "NO_TESTS",
                "return_code": None,
                "output": "Tests directory not found. Create tests/test_example.py."
            }

        if self._contains_link_or_junction(test_dir):
            return {
                "success": False,
                "status": "UNSAFE_TEST_PATH",
                "return_code": None,
                "output": (
                    "Test discovery blocked: symbolic link or junction "
                    "found inside tests directory."
                )
            }

        test_files = list(test_dir.rglob("test*.py"))

        if not test_files:
            return {
                "success": False,
                "status": "NO_TESTS",
                "return_code": None,
                "output": "No test*.py files found."
            }

        python_runtime = self._resolve_python_interpreter()

        if python_runtime is None:
            diagnostics = "\n".join(
                self.last_runtime_diagnostics
            )
            return {
                "success": False,
                "status": "PYTHON_NOT_FOUND",
                "return_code": None,
                "output": (
                    "A usable Python interpreter was not found. "
                    "Set BLACK_AI_PYTHON to a valid python.exe path.\n"
                    + diagnostics
                )
            }

        process = subprocess.Popen(
            [
                str(python_runtime),
                "-m",
                "unittest",
                "discover",
                "-s",
                str(test_dir),
                "-p",
                "test*.py",
                "-v"
            ],
            cwd=str(root),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            shell=False,
            start_new_session=(os.name != "nt")
        )

        try:
            stdout, stderr = process.communicate(timeout=timeout)

            output = (stdout or "") + "\\n" + (stderr or "")

            return {
                "success": process.returncode == 0,
                "status": "PASSED" if process.returncode == 0 else "FAILED",
                "return_code": process.returncode,
                "output": output.strip()
            }

        except subprocess.TimeoutExpired:
            # Windows: terminate the complete process tree.
            if os.name == "nt":
                try:
                    subprocess.run(
                        [
                            "taskkill",
                            "/PID",
                            str(process.pid),
                            "/T",
                            "/F"
                        ],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=5,
                        check=False,
                        shell=False
                    )
                except (OSError, subprocess.TimeoutExpired):
                    pass

            # POSIX: terminate the dedicated process group.
            else:
                try:
                    os.killpg(process.pid, 9)
                except OSError:
                    pass

            # Fallback if the main process is still alive.
            if process.poll() is None:
                try:
                    process.kill()
                except OSError:
                    pass

            try:
                stdout, stderr = process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    process.kill()
                except OSError:
                    pass

                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass

                stdout = ""
                stderr = ""

            output = (stdout or "") + "\\n" + (stderr or "")

            return {
                "success": False,
                "status": "TIMEOUT",
                "return_code": None,
                "output": output.strip() + "\\nTest execution timed out."
            }

    def save_report(self, project_name, result):
        root = self._resolve_project_root(project_name)

        if not root.is_dir():
            raise FileNotFoundError(f"Project not found: {root}")

        report = root / "test_report.txt"

        content = [
            "BLACK AI TEST RUNNER",
            "=" * 60,
            f"Project: {project_name}",
            f"Status: {result['status']}",
            f"Success: {result['success']}",
            "",
            "OUTPUT",
            "-" * 60,
            result.get("output", "")
        ]

        report.write_text("\n".join(content), encoding="utf-8")
        return str(report)