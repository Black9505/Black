import ctypes
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sandbox = Path(sys.argv[2]).resolve()

builder_file = root / "app" / "core" / "exe_builder.py"
lease_file = root / "app" / "core" / "native_handle_owner_lease_v21.py"

expected_builder = "2C58CDF77B93CAC414484BD8DEB5C2B2AA3821F1445D5D448BC0D6D3AF956CD4"
expected_lease = "B52A015148F03EEEEF7B1E2C3B1BA20F09A8853345DECE3FE6BCC60C8DCB7A04"

def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()

print("===== PRE-TEST INTEGRITY =====")
assert sha256(builder_file) == expected_builder, "Builder hash mismatch"
assert sha256(lease_file) == expected_lease, "Lease hash mismatch"
print("PRODUCTION_HASHES_OK")

sys.path.insert(0, str(root / "app" / "core"))
import exe_builder
from exe_builder import EXEBuilder

assert Path(exe_builder.__file__).resolve() == builder_file.resolve()
print("PRODUCTION_MODULE:", Path(exe_builder.__file__).resolve())

pid_file = sandbox / "_V21_PROCESS_TREE_PIDS.json"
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
child_code = "import time; time.sleep(120)"
child = subprocess.Popen(
    [sys.executable, "-c", child_code],
    stdin=subprocess.DEVNULL,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
    close_fds=True,
)
pid_file.write_text(
    json.dumps({"parent_pid": os.getpid(), "child_pid": child.pid}),
    encoding="utf-8"
)
print("V21_TREE_PARENT_STARTED", flush=True)
time.sleep(120)
'''

builder = EXEBuilder(workspace_root=sandbox / "_V21_SMOKE_WORKSPACE")

kwargs = {
    "cwd": str(sandbox),
    "stdout": subprocess.PIPE,
    "stderr": subprocess.PIPE,
    "text": True,
    "encoding": "utf-8",
    "errors": "replace",
    "shell": False,
}

print("\n===== PRODUCTION V21 PROCESS TREE TIMEOUT =====")
started = time.monotonic()

stdout, stderr, return_code, timed_out = builder._run_build_process(
    [sys.executable, "-c", parent_code, str(pid_file)],
    kwargs,
    4.0,
)

elapsed = time.monotonic() - started
print("TIMED_OUT:", timed_out)
print("RETURN_CODE:", return_code)
print("ELAPSED_SECONDS:", round(elapsed, 2))
print("STDOUT:", (stdout or "").strip())
print("STDERR:", (stderr or "").strip())

if not timed_out:
    raise RuntimeError("Expected timeout did not occur.")
if not pid_file.is_file():
    raise RuntimeError("Parent did not create PID record; test is inconclusive.")

pids = json.loads(pid_file.read_text(encoding="utf-8"))
parent_pid = int(pids["parent_pid"])
child_pid = int(pids["child_pid"])
print("PARENT_PID:", parent_pid)
print("CHILD_PID:", child_pid)

if return_code is None:
    raise RuntimeError("Parent process return code is still None.")

print("\n===== WINDOWS PROCESS EXIT VERIFICATION =====")

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
kernel32.OpenProcess.restype = ctypes.c_void_p
kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
kernel32.WaitForSingleObject.restype = ctypes.c_uint32
kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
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
        if error == 87:  # ERROR_INVALID_PARAMETER: PID no longer exists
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

# Give Windows a short moment to finalize process objects.
time.sleep(1)

parent_state = process_state(parent_pid)
child_state = process_state(child_pid)

print("PARENT_STATE:", parent_state)
print("CHILD_STATE:", child_state)

if parent_state in ("STILL_RUNNING", "STILL_ACTIVE") or child_state in ("STILL_RUNNING", "STILL_ACTIVE"):
    raise RuntimeError("At least one process in the tree is still running.")

if parent_state.startswith(("OPEN_FAILED", "WAIT_FAILED", "EXIT_CODE_QUERY_FAILED")):
    raise RuntimeError("Could not reliably verify parent process state.")
if child_state.startswith(("OPEN_FAILED", "WAIT_FAILED", "EXIT_CODE_QUERY_FAILED")):
    raise RuntimeError("Could not reliably verify child process state.")

print("\n===== POST-TEST INTEGRITY =====")
assert sha256(builder_file) == expected_builder, "Builder changed during test"
assert sha256(lease_file) == expected_lease, "Lease module changed during test"
print("PRODUCTION_HASHES_UNCHANGED")

print("\nPRODUCTION_V21_PROCESS_TREE_TIMEOUT_PASSED")
