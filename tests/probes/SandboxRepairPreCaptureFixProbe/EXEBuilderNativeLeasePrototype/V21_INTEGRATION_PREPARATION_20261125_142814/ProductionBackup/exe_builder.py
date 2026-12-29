import os
import re
import math
import sys
import shutil
import signal
import subprocess
from pathlib import Path
from datetime import datetime


class EXEBuilder:
    PROJECT_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")

    def __init__(self, workspace_root=None):
        default_root = (
            Path(sys.executable).resolve().parent
            if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parents[2]
        )

        self.workspace_root = Path(
            workspace_root or default_root
        ).resolve()

        self.projects_root = (self.workspace_root / "projects").resolve()
        self.output_root = (self.workspace_root / "dist").resolve()
        self.work_root = (
            self.workspace_root / "build" / "pyinstaller_work"
        ).resolve()
        self.spec_root = (
            self.workspace_root / "build" / "pyinstaller_specs"
        ).resolve()

        self.last_runtime_diagnostics = []

    @staticmethod
    def _is_valid_name(value):
        return (
            isinstance(value, str)
            and bool(EXEBuilder.PROJECT_NAME_PATTERN.fullmatch(value))
        )

    @staticmethod
    def _safe_child(root, *parts):
        root = Path(root).resolve()
        candidate = root.joinpath(*map(str, parts)).resolve()

        if not candidate.is_relative_to(root):
            raise ValueError("Path escapes its allowed directory")

        return candidate

    @staticmethod
    def _python_has_pyinstaller(executable, timeout=12):
        try:
            result = subprocess.run(
                [
                    str(executable),
                    "-c",
                    "import PyInstaller; print(PyInstaller.__version__)"
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                shell=False
            )

            return result.returncode == 0, (
                result.stdout.strip() or result.stderr.strip()
            )

        except Exception as error:
            return False, str(error)

    def resolve_python_runtime(self):
        candidates = []

        configured = os.environ.get("BLACK_AI_PYTHON")
        if configured:
            candidates.append(("BLACK_AI_PYTHON", Path(configured)))

        # Search virtual environments in the workspace and its parents.
        for parent in (self.workspace_root, *self.workspace_root.parents):
            candidates.append((
                "workspace venv",
                parent / ".venv" / "Scripts" / "python.exe"
            ))

        # A frozen application must never execute itself as Python.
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

        for label, candidate in candidates:
            try:
                candidate = candidate.expanduser().resolve()
            except Exception as error:
                self.last_runtime_diagnostics.append(
                    f"{label}: invalid path: {error}"
                )
                continue

            key = str(candidate).casefold()
            if key in checked:
                continue
            checked.add(key)

            if not candidate.is_file():
                self.last_runtime_diagnostics.append(
                    f"{label}: not found: {candidate}"
                )
                continue

            valid, details = self._python_has_pyinstaller(candidate)

            if valid:
                self.last_runtime_diagnostics.append(
                    f"{label}: selected {candidate}; PyInstaller {details}"
                )
                return candidate

            self.last_runtime_diagnostics.append(
                f"{label}: PyInstaller unavailable: {candidate}; {details}"
            )

        raise RuntimeError(
            "No usable Python interpreter with PyInstaller was found. "
            "Set BLACK_AI_PYTHON to a Python executable with PyInstaller "
            "installed.\n"
            + "\n".join(self.last_runtime_diagnostics)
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

        kernel32.CreateJobObjectW.argtypes = [
            ctypes.c_void_p,
            wintypes.LPCWSTR
        ]
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE

        kernel32.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD
        ]
        kernel32.SetInformationJobObject.restype = wintypes.BOOL

        handle = kernel32.CreateJobObjectW(None, None)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())

        try:
            info = EXTENDED_LIMIT_INFORMATION()
            # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            info.BasicLimitInformation.LimitFlags = 0x00002000

            # JobObjectExtendedLimitInformation = 9
            ok = kernel32.SetInformationJobObject(
                handle,
                9,
                ctypes.byref(info),
                ctypes.sizeof(info)
            )

            if not ok:
                raise ctypes.WinError(ctypes.get_last_error())

            return handle

        except Exception:
            kernel32.CloseHandle(handle)
            raise

    @staticmethod
    def _assign_and_resume_windows_process(job_handle, process):
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        kernel32.AssignProcessToJobObject.argtypes = [
            wintypes.HANDLE,
            wintypes.HANDLE
        ]
        kernel32.AssignProcessToJobObject.restype = wintypes.BOOL

        ok = kernel32.AssignProcessToJobObject(
            job_handle,
            wintypes.HANDLE(int(process._handle))
        )

        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())

        # Popen has closed the primary thread handle.
        # NtResumeProcess resumes all threads of the suspended process.
        ntdll = ctypes.WinDLL("ntdll")
        ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]
        ntdll.NtResumeProcess.restype = ctypes.c_long

        status = ntdll.NtResumeProcess(
            wintypes.HANDLE(int(process._handle))
        )

        if status != 0:
            raise OSError(
                f"NtResumeProcess failed with NTSTATUS 0x{status & 0xFFFFFFFF:08X}"
            )

    @staticmethod
    def _close_windows_job(job_handle):
        if not job_handle or os.name != "nt":
            return

        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        kernel32.CloseHandle(job_handle)

    @staticmethod
    def _terminate_process_tree(process, job_handle=None):
        if os.name == "nt":
            if job_handle:
                import ctypes
                from ctypes import wintypes

                kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel32.TerminateJobObject.argtypes = [
                    wintypes.HANDLE,
                    wintypes.UINT
                ]
                kernel32.TerminateJobObject.restype = wintypes.BOOL

                if not kernel32.TerminateJobObject(job_handle, 1):
                    raise ctypes.WinError(ctypes.get_last_error())

            elif process.poll() is None:
                subprocess.run(
                    [
                        "taskkill",
                        "/PID", str(process.pid),
                        "/T",
                        "/F"
                    ],
                    capture_output=True,
                    text=True,
                    timeout=12,
                    shell=False,
                    creationflags=getattr(
                        subprocess, "CREATE_NO_WINDOW", 0
                    )
                )

        else:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
            except Exception:
                pass

            try:
                process.wait(timeout=5)
            except Exception:
                pass

    def _run_build_process(self, command, popen_kwargs, timeout):
        job_handle = None
        process = None
        assigned_to_job = False

        try:
            kwargs = dict(popen_kwargs)

            if os.name == "nt":
                job_handle = self._create_windows_job()

                # CREATE_SUSPENDED: 0x00000004
                kwargs["creationflags"] = (
                    kwargs.get("creationflags", 0) | 0x00000004
                )

            elif os.name != "nt":
                kwargs["start_new_session"] = True

            process = subprocess.Popen(command, **kwargs)

            if os.name == "nt":
                try:
                    self._assign_and_resume_windows_process(
                        job_handle,
                        process
                    )
                    assigned_to_job = True
                except Exception:
                    try:
                        process.kill()
                        process.wait(timeout=5)
                    except Exception:
                        pass
                    raise

            try:
                stdout, stderr = process.communicate(timeout=timeout)
                return stdout, stderr, process.returncode, False

            except subprocess.TimeoutExpired:
                self._terminate_process_tree(process, job_handle)

                try:
                    stdout, stderr = process.communicate(timeout=5)
                except Exception:
                    stdout, stderr = "", ""

                return stdout, stderr, process.poll(), True

        finally:
            if job_handle:
                # KILL_ON_JOB_CLOSE also cleans up descendants that
                # outlive the main PyInstaller process.
                self._close_windows_job(job_handle)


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

    def build_project(
        self,
        project_name,
        entry_file="main.py",
        app_name=None,
        onefile=True,
        windowed=True,
        icon_path=None,
        timeout=600
    ):
        started = datetime.now()
        output_dir = None
        result = {
            "success": False,
            "project": project_name if isinstance(project_name, str) else None,
            "started": started.isoformat(timespec="seconds")
        }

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

            project_dir = self._safe_child(
                self.projects_root, project_name
            )

            if not project_dir.is_dir():
                raise FileNotFoundError("Project not found")

            entry = self._safe_child(project_dir, entry_file)

            if not entry.is_relative_to(project_dir):
                raise ValueError("Invalid entry file path")

            if not entry.is_file() or entry.suffix.lower() != ".py":
                raise FileNotFoundError("Python entry file not found")

            name = app_name or project_name
            if not self._is_valid_name(name):
                raise ValueError("Invalid application name")

            icon = None
            if icon_path:
                icon = Path(icon_path).expanduser().resolve()
                if not icon.is_file() or icon.suffix.lower() != ".ico":
                    raise ValueError(
                        "Icon must be an existing ICO file"
                    )

            output_dir = self._safe_child(
                self.output_root, project_name
            )
            work_dir = self._safe_child(
                self.work_root, project_name
            )
            spec_dir = self._safe_child(
                self.spec_root, project_name
            )

            for directory in (output_dir, work_dir, spec_dir):
                directory.mkdir(parents=True, exist_ok=True)

                if directory.is_symlink():
                    raise ValueError(
                        f"Build directory cannot be a symlink: {directory}"
                    )

            python_runtime = self.resolve_python_runtime()

            command = [
                str(python_runtime),
                "-m", "PyInstaller",
                "--noconfirm",
                "--clean",
                "--name", name,
                "--distpath", str(output_dir),
                "--workpath", str(work_dir),
                "--specpath", str(spec_dir),
            ]

            if onefile:
                command.append("--onefile")

            if windowed:
                command.append("--windowed")

            if icon:
                command.extend(["--icon", str(icon)])

            command.append(str(entry))

            exe_path = (
                output_dir / f"{name}.exe"
                if onefile
                else output_dir / name / f"{name}.exe"
            )

            previous_signature = self._artifact_signature(exe_path)

            popen_kwargs = {
                "cwd": str(project_dir),
                "stdout": subprocess.PIPE,
                "stderr": subprocess.PIPE,
                "text": True,
                "encoding": "utf-8",
                "errors": "replace",
                "shell": False
            }

            if os.name != "nt":
                popen_kwargs["start_new_session"] = True

            stdout, stderr, return_code, timed_out = (
                self._run_build_process(
                    command,
                    popen_kwargs,
                    float(timeout)
                )
            )

            output = (stdout or "") + "\n" + (stderr or "")

            if timed_out:
                output += f"\nERROR: Build timeout after {timeout} seconds"

                result.update({
                    "success": False,
                    "error": f"Build timeout after {timeout} seconds",
                    "log": output,
                    "runtime": str(python_runtime),
                    "runtime_diagnostics": self.last_runtime_diagnostics,
                    "return_code": return_code
                })

                result["finished"] = datetime.now().isoformat(
                    timespec="seconds"
                )
                return self._write_report(output_dir, result)

            success = return_code == 0
            current_signature = self._artifact_signature(exe_path)

            if success and current_signature is None:
                success = False
                output += "\nERROR: Expected EXE file was not found."

            elif (
                success
                and previous_signature is not None
                and current_signature == previous_signature
            ):
                success = False
                output += (
                    "\nERROR: Existing EXE artifact was not changed "
                    "by this build. It cannot be reported as a new result."
                )

            result.update({
                "success": success,
                "app_name": name,
                "return_code": return_code,
                "exe_path": str(exe_path) if success else None,
                "output_dir": str(output_dir),
                "runtime": str(python_runtime),
                "runtime_diagnostics": self.last_runtime_diagnostics,
                "log": output
            })

        except Exception as error:
            result.update({
                "success": False,
                "error": str(error),
                "runtime_diagnostics": self.last_runtime_diagnostics
            })

        result["finished"] = datetime.now().isoformat(
            timespec="seconds"
        )

        if output_dir is not None:
            return self._write_report(output_dir, result)

        return result
