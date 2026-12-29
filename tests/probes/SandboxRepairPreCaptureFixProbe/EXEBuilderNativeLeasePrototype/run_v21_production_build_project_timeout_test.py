import ctypes
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sandbox = Path(sys.argv[2]).resolve()
workspace = Path(sys.argv[3]).resolve()

builder_file = root / "app" / "core" / "exe_builder.py"
lease_file = root / "app" / "core" / "native_handle_owner_lease_v21.py"

expected_builder = "2C58CDF77B93CAC414484BD8DEB5C2B2AA3821F1445D5D448BC0D6D3AF956CD4"
expected_lease = "B52A015148F03EEEEF7B1E2C3B1BA20F09A8853345DECE3FE6BCC60C8DCB7A04"

def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()

print("===== PRE-TEST INTEGRITY =====")
assert sha256(builder_file) == expected_builder, "Production Builder hash mismatch"
assert sha256(lease_file) == expected_lease, "Production Lease hash mismatch"
print("PRODUCTION_HASHES_OK")

sys.path.insert(0, str(root / "app" / "core"))
import exe_builder
from exe_builder import EXEBuilder

assert Path(exe_builder.__file__).resolve() == builder_file.resolve()
print("PRODUCTION_MODULE:", Path(exe_builder.__file__).resolve())

project_dir = workspace / "projects" / "V21TimeoutProbe"
entry_file = project_dir / "main.py"
assert entry_file.is_file(), f"Sandbox test project missing: {entry_file}"

pid_file = sandbox / "_V21_BUILD_PROJECT_TIMEOUT_PIDS.json"
if pid_file.exists():
    pid_file.unlink()

parent_code = r'''
import json
import os
import subprocess
import sys
import time
from pathlib import Path

pid_file = Path(sys.argv[1])
child = subprocess.Popen(
    [sys.executable, "-c", "import time; time.sleep(120)"],
    stdin=subprocess.DEVNULL,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
    close_fds=True,
)
pid_file.write_text(
    json.dumps({"parent_pid": os.getpid(), "child_pid": child.pid}),
    encoding="utf-8"
)
print("V21_BUILD_PROJECT_TREE_STARTED", flush=True)
time.sleep(120)
'''

builder = EXEBuilder(workspace_root=workspace)

# Intercept only the command execution for this test instance.
# Keep the real Production _run_build_process implementation.
def controlled_run(command, popen_kwargs, timeout):
    test_kwargs = dict(popen_kwargs)
    test_kwargs["cwd"] = str(sandbox)
    test_kwargs["stdout"] = subprocess.PIPE
    test_kwargs["stderr"] = subprocess.PIPE
    test_kwargs["text"] = True
    test_kwargs["encoding"] = "utf-8"
    test_kwargs["errors"] = "replace"
    test_kwargs["shell"] = False

    return EXEBuilder._run_build_process(
        builder,
        [sys.executable, "-c", parent_code, str(pid_file)],
        test_kwargs,
        4.0,
    )

builder._run_build_process = controlled_run

print("\n===== PRODUCTION build_project() TIMEOUT =====")
started = time.monotonic()

result = builder.build_project(
    project_name="V21TimeoutProbe",
    entry_file="main.py",
    app_name="V21TimeoutProbe",
    onefile=True,
    windowed=False,
    timeout=4,
)

elapsed = time.monotonic() - started

print("RESULT_TYPE:", type(result).__name__)
print("RESULT:", json.dumps(result, ensure_ascii=False, default=str, indent=2))
print("ELAPSED_SECONDS:", round(elapsed, 2))

if not isinstance(result, dict):
    raise RuntimeError("build_project() did not return a dictionary.")

if result.get("success") is not False:
    raise RuntimeError("Expected success=False for timed-out build.")

error_text = str(result.get("error", ""))
if "timeout" not in error_text.lower():
    raise RuntimeError(f"Expected timeout error, got: {error_text!r}")

if not pid_file.is_file():
    raise RuntimeError("Test parent did not write PID record.")

pids = json.loads(pid_file.read_text(encoding="utf-8"))
parent_pid = int(pids["parent_pid"])
child_pid = int(pids["child_pid"])

print("PARENT_PID:", parent_pid)
print("CHILD_PID:", child_pid)

report_value = result.get("report_path")
report_path = Path(report_value) if report_value else (
    workspace / "dist" / "V21TimeoutProbe" / "build_report.txt"
)

if not report_path.is_absolute():
    report_path = (workspace / report_path).resolve()

print("\n===== BUILD REPORT =====")
print("REPORT_PATH:", report_path)

if not report_path.is_file():
    raise RuntimeError("build_project() did not create the expected report.")

report_text = report_path.read_text(encoding="utf-8", errors="replace")
print(report_text)

if "Build timeout" not in report_text:
    raise RuntimeError("Build report does not contain the timeout record.")
if "SUCCESS:" not in report_text or "False" not in report_text:
    raise RuntimeError("Build report does not record SUCCESS: False.")
if "V21_BUILD_PROJECT_TREE_STARTED" not in report_text:
    raise RuntimeError("Build report does not contain the test process output.")

print("\n===== WINDOWS PROCESS EXIT VERIFICATION =====")

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
kernel32.OpenProcess.restype = ctypes.c_void_p
kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
kernel32.WaitForSingleObject.restype = ctypes.c_uint32
kernel32.GetExitCodeProcess.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_uint32),
]
kernel32.GetExitCodeProcess.restype = ctypes.c_int
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
kernel32.CloseHandle.restype = ctypes.c_int

SYNCHRONIZE = 0x00100000
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 0x102
STILL_ACTIVE = 259

def process_state(pid):
    handle = kernel32.OpenProcess(
        SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION,
        False,
        pid,
    )
    if not handle:
        error = ctypes.get_last_error()
        if error == 87:
            return "NOT_RUNNING"
        return f"OPEN_FAILED_WINERROR_{error}"

    try:
        wait_result = kernel32.WaitForSingleObject(handle, 0)
        if wait_result == WAIT_TIMEOUT:
            return "STILL_RUNNING"
        if wait_result != WAIT_OBJECT_0:
            return f"WAIT_FAILED_{wait_result}"

        exit_code = ctypes.c_uint32()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
            return f"EXIT_CODE_QUERY_FAILED_{ctypes.get_last_error()}"

        if exit_code.value == STILL_ACTIVE:
            return "STILL_ACTIVE"
        return f"EXITED_{exit_code.value}"
    finally:
        kernel32.CloseHandle(handle)

time.sleep(1)
parent_state = process_state(parent_pid)
child_state = process_state(child_pid)

print("PARENT_STATE:", parent_state)
print("CHILD_STATE:", child_state)

for name, state in (("parent", parent_state), ("child", child_state)):
    if state in ("STILL_RUNNING", "STILL_ACTIVE"):
        raise RuntimeError(f"{name} process is still running.")
    if state.startswith(("OPEN_FAILED", "WAIT_FAILED", "EXIT_CODE_QUERY_FAILED")):
        raise RuntimeError(f"Could not reliably verify {name} process: {state}")

print("\n===== POST-TEST INTEGRITY =====")
assert sha256(builder_file) == expected_builder, "Production Builder changed"
assert sha256(lease_file) == expected_lease, "Production Lease changed"
print("PRODUCTION_HASHES_UNCHANGED")

print("\nPRODUCTION_V21_BUILD_PROJECT_TIMEOUT_PASSED")
