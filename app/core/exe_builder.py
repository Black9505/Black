"""EXE Builder — creates PyInstaller executables from Python projects."""

from __future__ import annotations

import hashlib
import logging
import math
import os
import re
import shutil
import signal
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

from ._path_utils import APP_ROOT, _is_link, validate_project_path

__all__ = ["EXEBuilder"]

try:
    from .native_handle_owner_lease_v21 import NativeHandleOwner
except ImportError:
    from native_handle_owner_lease_v21 import NativeHandleOwner


class EXEBuilder:
    PROJECT_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")

    def __init__(self, workspace_root=None):
        self.workspace_root = Path(workspace_root or APP_ROOT).resolve()

        self.projects_root = (self.workspace_root / "projects").resolve()
        self.output_root = self.workspace_root / "dist"
        self.work_root = (self.workspace_root / "build" / "pyinstaller_work").resolve()
        self.spec_root = (self.workspace_root / "build" / "pyinstaller_specs").resolve()

        self.last_runtime_diagnostics: list[dict[str, str]] = []

    @staticmethod
    def _is_valid_name(value: Any) -> bool:
        return isinstance(value, str) and bool(EXEBuilder.PROJECT_NAME_PATTERN.fullmatch(value))

    @staticmethod
    def _safe_child(root: Path, *parts: str) -> Path:
        root = Path(root).resolve()
        candidate = root.joinpath(*map(str, parts)).resolve()

        if not candidate.is_relative_to(root):
            raise ValueError("Path escapes its allowed directory")

        return candidate

    @staticmethod
    def _python_has_pyinstaller(executable: Path, timeout: float = 12) -> tuple[bool, str]:
        try:
            result = subprocess.run(
                [str(executable), "-c", "import PyInstaller; print(PyInstaller.__version__)"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                shell=False,
            )

            return result.returncode == 0, (result.stdout.strip() or result.stderr.strip())

        except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
            return False, str(error)

    def resolve_python_runtime(self) -> Path:
        candidates = []

        configured = os.environ.get("BLACK_AI_PYTHON")
        if configured:
            candidates.append(("BLACK_AI_PYTHON", Path(configured)))

        # Search virtual environments in the workspace and its parents.
        for parent in (self.workspace_root, *self.workspace_root.parents):
            candidates.append(("workspace venv", parent / ".venv" / "Scripts" / "python.exe"))

        # A frozen application must never execute itself as Python.
        from ._path_utils import is_frozen

        if not is_frozen():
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

        for label, candidate in candidates:
            try:
                candidate = candidate.expanduser().resolve()
            except (OSError, RuntimeError) as error:
                self.last_runtime_diagnostics.append(f"{label}: invalid path: {error}")
                continue

            key = str(candidate).casefold()
            if key in checked:
                continue
            checked.add(key)

            if not candidate.is_file():
                self.last_runtime_diagnostics.append(f"{label}: not found: {candidate}")
                continue

            valid, details = self._python_has_pyinstaller(candidate)

            if valid:
                self.last_runtime_diagnostics.append(f"{label}: selected {candidate}; PyInstaller {details}")
                logger.info("Selected Python runtime: %s (%s)", candidate, label)
                return candidate

            self.last_runtime_diagnostics.append(f"{label}: PyInstaller unavailable: {candidate}; {details}")

        logger.error("No usable Python interpreter with PyInstaller found")
        raise RuntimeError(
            "No usable Python interpreter with PyInstaller was found. "
            "Set BLACK_AI_PYTHON to a Python executable with PyInstaller "
            "installed.\n" + "\n".join(self.last_runtime_diagnostics)
        )

    @staticmethod
    def _create_windows_job():
        if os.name != "nt":
            return None

        import ctypes
        from ctypes import wintypes

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes.c_ulonglong),
                ("WriteOperationCount", ctypes.c_ulonglong),
                ("OtherOperationCount", ctypes.c_ulonglong),
                ("ReadTransferCount", ctypes.c_ulonglong),
                ("WriteTransferCount", ctypes.c_ulonglong),
                ("OtherTransferCount", ctypes.c_ulonglong),
            ]

        class BASIC_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BASIC_LIMIT_INFORMATION),
                ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        kernel32.SetInformationJobObject.restype = wintypes.BOOL

        handle = kernel32.CreateJobObjectW(None, None)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())

        raw_handle = handle.value if isinstance(handle, ctypes.c_void_p) else int(handle)
        if raw_handle in (0, -1):
            raise OSError("CreateJobObjectW returned an invalid HANDLE")

        def close_job(job_handle):
            if not kernel32.CloseHandle(wintypes.HANDLE(int(job_handle))):
                raise ctypes.WinError(ctypes.get_last_error())

        try:
            info = EXTENDED_LIMIT_INFORMATION()
            info.BasicLimitInformation.LimitFlags = 0x00002000
            ok = kernel32.SetInformationJobObject(
                wintypes.HANDLE(raw_handle),
                9,
                ctypes.byref(info),
                ctypes.sizeof(info),
            )
            if not ok:
                raise ctypes.WinError(ctypes.get_last_error())
        except (OSError, RuntimeError, ctypes.ArgumentError, ValueError) as primary_error:
            try:
                close_job(raw_handle)
            except (OSError, RuntimeError) as close_error:
                primary_error.add_note(f"Job HANDLE cleanup also failed: {close_error!r}")
            raise

        def assign_and_resume(job_handle, process_handle):
            process_handle = wintypes.HANDLE(int(process_handle))
            kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
            kernel32.AssignProcessToJobObject.restype = wintypes.BOOL

            ok = kernel32.AssignProcessToJobObject(wintypes.HANDLE(int(job_handle)), process_handle)
            if not ok:
                raise ctypes.WinError(ctypes.get_last_error())

            # process._handle remains owned by subprocess.Popen.
            ntdll = ctypes.WinDLL("ntdll")
            ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]
            ntdll.NtResumeProcess.restype = ctypes.c_long
            status = ntdll.NtResumeProcess(process_handle)
            if status != 0:
                raise OSError("NtResumeProcess failed with NTSTATUS " f"0x{status & 0xFFFFFFFF:08X}")

        def terminate_job(job_handle, exit_code):
            kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
            kernel32.TerminateJobObject.restype = wintypes.BOOL
            ok = kernel32.TerminateJobObject(
                wintypes.HANDLE(int(job_handle)),
                wintypes.UINT(int(exit_code)),
            )
            if not ok:
                raise ctypes.WinError(ctypes.get_last_error())

        try:
            return NativeHandleOwner(
                raw_handle,
                close_job,
                operations={
                    "assign_and_resume": assign_and_resume,
                    "terminate_job": terminate_job,
                },
            )
        except Exception as primary_error:
            try:
                close_job(raw_handle)
            except Exception as close_error:
                primary_error.add_note(f"NativeHandleOwner construction cleanup failed: {close_error!r}")
            raise

    @staticmethod
    def _assign_and_resume_windows_process(job_owner, process):
        with job_owner.borrow() as lease:
            lease.invoke("assign_and_resume", int(process._handle))

    @staticmethod
    def _close_windows_job(job_owner):
        if job_owner is None:
            return False
        return job_owner.close()

    @staticmethod
    def _terminate_process_tree(process, job_owner=None):
        if os.name == "nt":
            if job_owner is not None:
                with job_owner.borrow() as lease:
                    lease.invoke("terminate_job", 1)
            elif process.poll() is None:
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    capture_output=True,
                    text=True,
                    timeout=12,
                    shell=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
        else:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

        try:
            process.terminate()
        except Exception:
            pass

        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
            except Exception as exc:
                logger.debug("Failed to kill process after timeout: %s", exc)
            try:
                process.wait(timeout=5)
            except Exception as exc:
                logger.debug("Process did not terminate after kill: %s", exc)

    def _run_build_process(self, command, popen_kwargs, timeout):
        job_owner = None

        try:
            kwargs = dict(popen_kwargs)

            if os.name == "nt":
                job_owner = self._create_windows_job()
                kwargs["creationflags"] = kwargs.get("creationflags", 0) | 0x00000004
            else:
                kwargs["start_new_session"] = True

            process = subprocess.Popen(command, **kwargs)

            if os.name == "nt":
                try:
                    self._assign_and_resume_windows_process(job_owner, process)
                except Exception as exc:
                    logger.debug("Job assignment failed, cleaning up process: %s", exc)
                    try:
                        process.kill()
                        process.wait(timeout=5)
                    except Exception as cleanup_exc:
                        logger.debug("Failed to clean up process after job assignment failure: %s", cleanup_exc)
                    raise

            try:
                stdout, stderr = process.communicate(timeout=timeout)
                return stdout, stderr, process.returncode, False
            except subprocess.TimeoutExpired:
                self._terminate_process_tree(process, job_owner)
                try:
                    stdout, stderr = process.communicate(timeout=5)
                except Exception as exc:
                    logger.debug("Failed to collect output after process termination: %s", exc)
                    stdout, stderr = "", ""
                return stdout, stderr, process.poll(), True

        finally:
            if job_owner is not None:
                active_error = sys.exc_info()[1]
                try:
                    self._close_windows_job(job_owner)
                except Exception as close_error:
                    if active_error is not None:
                        active_error.add_note("Job Object close also failed: " f"{close_error!r}")
                    else:
                        raise

    @staticmethod
    def _artifact_signature(path):
        try:
            stat = path.stat()
            if path.is_file():
                return stat.st_mtime_ns, stat.st_size
            return stat.st_mtime_ns, stat.st_size
        except OSError:
            return None

    def _write_report(self, output_dir, result):
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            report_path = output_dir / "build_report.txt"

            with report_path.open("w", encoding="utf-8") as file:
                file.write("BLACK AI DEV TEAM ? EXE BUILD REPORT\n")
                file.write("=" * 45 + "\n")

                for key, value in result.items():
                    file.write(f"\n{key.upper()}:\n{value}\n")

            result["report_path"] = str(report_path)

        except Exception as error:
            result["report_error"] = str(error)

        return result

    @staticmethod
    def _write_runtime_launcher(output_dir, app_name):
        launcher_path = output_dir / f"{app_name}_launcher.cmd"
        runtime_temp = rf"%~dp0.runtime-temp\{app_name}"
        content = "\r\n".join(
            (
                "@echo off",
                "setlocal",
                f'set "APP_RUNTIME_TEMP={runtime_temp}"',
                'if not exist "%APP_RUNTIME_TEMP%\\" mkdir "%APP_RUNTIME_TEMP%" 2>nul',
                'if not exist "%APP_RUNTIME_TEMP%\\" (',
                "  echo ERROR: Cannot create runtime temp directory: %APP_RUNTIME_TEMP%",
                "  exit /b 1",
                ")",
                'set "TEMP=%APP_RUNTIME_TEMP%"',
                'set "TMP=%APP_RUNTIME_TEMP%"',
                f'start "" /D "%~dp0" "%~dp0{app_name}.exe" %*',
                "exit /b 0",
                "",
            )
        )
        launcher_path.write_text(content, encoding="utf-8", newline="")
        return launcher_path

    def _clean_build_directory(self) -> None:
        """Remove stale PyInstaller artifacts from the build directory."""
        for directory in (self.work_root, self.spec_root):
            if directory.is_dir():
                try:
                    shutil.rmtree(directory)
                    directory.mkdir(parents=True, exist_ok=True)
                    logger.debug("Cleaned build directory: %s", directory)
                except OSError as exc:
                    logger.warning("Failed to clean build directory %s: %s", directory, exc)

    def build_project(
        self,
        project_name: str,
        entry_file: str | os.PathLike[str] = "main.py",
        app_name: str | None = None,
        onefile: bool = True,
        windowed: bool = True,
        icon_path: str | Path | None = None,
        timeout: float = 600,
        install_dependencies: bool = False,
        approved_requirements_digest: str | None = None,
    ) -> dict[str, Any]:
        started = datetime.now()
        output_dir = None
        result = {
            "success": False,
            "project": project_name if isinstance(project_name, str) else None,
            "started": started.isoformat(timespec="seconds"),
        }

        logger.info("Starting EXE build for project: '%s' (entry=%s, onefile=%s, windowed=%s)", project_name, entry_file, onefile, windowed)

        try:
            if not self._is_valid_name(project_name):
                raise ValueError("Invalid project name")

            if not isinstance(entry_file, (str, os.PathLike)):
                raise ValueError("Invalid entry file path")

            entry_file = str(entry_file).strip()
            if not entry_file:
                raise ValueError("Entry file path is empty")

            if (
                isinstance(timeout, bool)
                or not isinstance(timeout, (int, float))
                or not math.isfinite(timeout)
                or timeout <= 0
            ):
                raise ValueError("Timeout must be a finite positive number")
            if type(onefile) is not bool or type(windowed) is not bool:
                raise TypeError("Build options must be booleans.")
            if type(install_dependencies) is not bool:
                raise TypeError("install_dependencies must be a bool.")

            logger.info("Validating project directory for: '%s'", project_name)
            project_dir = self._safe_child(self.projects_root, project_name)

            if not project_dir.is_dir():
                raise FileNotFoundError("Project not found")

            # Validate path before subprocess execution
            try:
                validate_project_path(project_dir)
            except (ValueError, FileNotFoundError) as error:
                raise RuntimeError(f"Project path validation failed: {error}") from error

            entry = self._safe_child(project_dir, entry_file)

            if not entry.is_relative_to(project_dir):
                raise ValueError("Invalid entry file path")

            if not entry.is_file() or entry.suffix.lower() != ".py":
                raise FileNotFoundError("Python entry file not found")

            logger.info("Project validated successfully: '%s'", project_name)

            name = app_name or project_name
            if not self._is_valid_name(name):
                raise ValueError("Invalid application name")

            icon = None
            if icon_path:
                icon = Path(icon_path).expanduser()
                if _is_link(icon):
                    raise ValueError("Icon file cannot be a symlink or junction.")
                icon = icon.resolve()
                if not icon.is_file() or icon.suffix.lower() != ".ico":
                    raise ValueError("Icon must be an existing ICO file")
                if icon.stat().st_size > 10_000_000:
                    raise ValueError("Icon file exceeds the 10 MB limit.")

            if _is_link(self.output_root):
                raise ValueError("Build output root cannot be a link.")
            raw_output_dir = self.output_root / project_name
            if _is_link(raw_output_dir):
                raise ValueError("Project build output cannot be a link.")
            output_dir = self._safe_child(self.output_root, project_name)
            output_dir.mkdir(parents=True, exist_ok=True)
            if _is_link(output_dir):
                raise ValueError(f"Build output directory cannot be a link: {output_dir}")

            # Clean build directory before PyInstaller to avoid partial artifacts
            self._clean_build_directory()

            from app.core._imports import get_project_environment, get_windows_sandbox_build_runner

            ProjectTestEnvironment = get_project_environment()
            WindowsSandboxBuildRunner = get_windows_sandbox_build_runner()

            if ProjectTestEnvironment is None or WindowsSandboxBuildRunner is None:
                logger.warning("Sandbox modules not available for build")
                raise RuntimeError("Sandbox modules not available for build")

            logger.info("Preparing project environment for: '%s'", project_name)
            environment = ProjectTestEnvironment(self.projects_root)
            requirements_digest = environment.requirements_signature(
                project_name,
                include_build_tool=True,
            )
            logger.info("Preparing wheelhouse for: '%s'", project_name)
            wheelhouse = environment.prepare(
                project_name,
                install_dependencies=install_dependencies,
                approved_requirements_digest=(approved_requirements_digest),
                include_build_tool=True,
            )
            requirements_payload = environment.requirements_payload(
                project_name,
                include_build_tool=True,
            )
            if requirements_digest is None or hashlib.sha256(requirements_payload).hexdigest() != requirements_digest:
                raise RuntimeError("Build requirements changed after preparation.")

            logger.info("Starting sandbox build for: '%s'", project_name)
            sandbox_result = WindowsSandboxBuildRunner(
                self.projects_root,
                environment_root=environment.environment_root,
                timeout=timeout,
            ).build_project(
                project_name=project_name,
                entry_file=str(entry.relative_to(project_dir)),
                app_name=name,
                onefile=onefile,
                windowed=windowed,
                icon_path=icon,
                wheelhouse=wheelhouse,
                requirements_payload=requirements_payload,
                output_dir=output_dir,
            )
            result.update(sandbox_result)
            result["runtime"] = "Windows Sandbox"
            result["log"] = sandbox_result.get("output", "")

            if result["success"]:
                logger.info("EXE build completed successfully for: '%s'", project_name)
                if onefile:
                    launcher_path = self._write_runtime_launcher(output_dir, name)
                    result["launcher_path"] = str(launcher_path)
                    logger.info("Runtime launcher created: %s", launcher_path)
            else:
                logger.error("EXE build failed for: '%s' — %s", project_name, result.get("error", "unknown"))

        except Exception as error:
            logger.exception("EXE build error for project '%s'", project_name)
            result.update({"success": False, "error": str(error), "runtime_diagnostics": self.last_runtime_diagnostics})

        result["finished"] = datetime.now().isoformat(timespec="seconds")

        if output_dir is not None:
            return self._write_report(output_dir, result)

        return result
