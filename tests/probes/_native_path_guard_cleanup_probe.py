import ctypes
import importlib.util
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

candidate = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_candidate.py"
)

if not candidate.is_file():
    raise RuntimeError("NativePathGuard candidate not found")

spec = importlib.util.spec_from_file_location(
    "native_path_guard_candidate",
    candidate
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

NativePathGuard = module.NativePathGuard

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

GetCurrentProcess = kernel32.GetCurrentProcess
GetCurrentProcess.restype = ctypes.c_void_p

GetProcessHandleCount = kernel32.GetProcessHandleCount
GetProcessHandleCount.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_ulong)
]
GetProcessHandleCount.restype = ctypes.c_int


def handle_count():
    count = ctypes.c_ulong()
    ok = GetProcessHandleCount(
        GetCurrentProcess(),
        ctypes.byref(count)
    )
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())
    return count.value


def assert_guard_handles_closed(guard):
    handles = getattr(guard, "_handles", None)

    if handles is None:
        raise RuntimeError(
            "Cannot inspect NativePathGuard._handles"
        )

    open_handles = []

    for index, handle in enumerate(handles):
        value = getattr(handle, "value", handle)

        if value not in (None, 0, -1):
            open_handles.append((index, value))

    if open_handles:
        raise RuntimeError(
            f"Handles remain open: {open_handles}"
        )


base = Path(tempfile.mkdtemp(prefix="black_guard_cleanup_"))

workspace = base / "workspace"
external = base / "external"
junction = workspace / "redirect"

guard = None

try:
    workspace.mkdir()
    external.mkdir()

    (workspace / "normal.txt").write_bytes(b"NORMAL_DATA")
    (external / "marker.txt").write_bytes(b"EXTERNAL_DATA")

    result = subprocess.run(
        [
            "cmd.exe",
            "/c",
            "mklink",
            "/J",
            str(junction),
            str(external),
        ],
        capture_output=True,
        text=True,
    )

    if result.returncode != 0 or not junction.exists():
        raise RuntimeError(
            "Could not create test junction: "
            + result.stdout
            + result.stderr
        )

    print("TEST_JUNCTION_CREATED: PASS")

    # --------------------------------------------------
    # TEST 1: Failed open through an intermediate junction
    # --------------------------------------------------

    baseline_error = handle_count()
    guard = NativePathGuard(workspace)

    try:
        guard.open_file("redirect/marker.txt")
    except RuntimeError as exc:
        if "reparse" not in str(exc).lower():
            raise RuntimeError(
                f"Unexpected rejection reason: {exc}"
            ) from exc

        print("INTERMEDIATE_JUNCTION_REJECTED: PASS")
    else:
        raise RuntimeError(
            "Junction path unexpectedly opened"
        )

    guard.close()
    guard.close()

    assert_guard_handles_closed(guard)

    print("FAILED_OPEN_HANDLES_RELEASED: PASS")
    print("REPEATED_GUARD_CLOSE: PASS")

    guard = None

    after_error = handle_count()

    print(f"HANDLE_COUNT_BEFORE_ERROR_TEST: {baseline_error}")
    print(f"HANDLE_COUNT_AFTER_ERROR_TEST: {after_error}")

    if after_error != baseline_error:
        raise RuntimeError(
            "Process handle count changed after failed-open cleanup"
        )

    print("FAILED_OPEN_HANDLE_COUNT_RESTORED: PASS")

    # --------------------------------------------------
    # TEST 2: Repeated open/close of the same file
    # --------------------------------------------------

    baseline_cycles = handle_count()
    guard = NativePathGuard(workspace)

    cycles = 50

    for index in range(cycles):
        opened = guard.open_file("normal.txt")
        opened.close()
        opened.close()

    print(f"REPEATED_FILE_OPEN_CLOSE: PASS ({cycles} cycles)")

    guard.close()
    guard.close()

    assert_guard_handles_closed(guard)

    print("REPEATED_FILE_CLOSE_IDEMPOTENT: PASS")
    print("CYCLE_GUARD_HANDLES_RELEASED: PASS")

    guard = None

    after_cycles = handle_count()

    print(f"HANDLE_COUNT_BEFORE_CYCLES: {baseline_cycles}")
    print(f"HANDLE_COUNT_AFTER_CYCLES: {after_cycles}")

    if after_cycles != baseline_cycles:
        raise RuntimeError(
            "Process handle count changed after repeated open/close"
        )

    print("REPEATED_CYCLE_HANDLE_COUNT_RESTORED: PASS")

    # --------------------------------------------------
    # TEST 3: External target integrity
    # --------------------------------------------------

    marker = external / "marker.txt"

    if marker.read_bytes() != b"EXTERNAL_DATA":
        raise RuntimeError(
            "External junction target was modified"
        )

    print("EXTERNAL_TARGET_UNTOUCHED: PASS")
    print("NATIVE_PATH_GUARD_CLEANUP_PROBE: PASS")

finally:
    if guard is not None:
        guard.close()
        guard.close()

    if junction.exists():
        os.rmdir(junction)

    shutil.rmtree(base, ignore_errors=False)

    print("TEMPORARY_TEST_DATA_CLEANED: PASS")