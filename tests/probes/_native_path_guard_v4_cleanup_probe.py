import hashlib
import importlib.util
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
V3 = ROOT / "tests" / "_native_path_guard_v3_candidate.py"
V4 = ROOT / "tests" / "_native_path_guard_v4_candidate.py"

EXPECTED_V3 = "FF439050DF65F278F9589459047522D6B9C05E1CFE787FED6BC49C88E9F84B44"
EXPECTED_V4 = "F5A8CB3B5DAFF6D2A5EACC6F449DEDC761932BEFC2160F8864D399E095C2E206"

def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()

def require(condition, message):
    if not condition:
        raise AssertionError(message)

require(V3.is_file(), "V3 candidate missing")
require(V4.is_file(), "V4 candidate missing")
require(sha256(V3) == EXPECTED_V3, "V3 hash mismatch")
require(sha256(V4) == EXPECTED_V4, "V4 hash mismatch")
print("CANDIDATE_HASHES_BEFORE: PASS")

spec = importlib.util.spec_from_file_location("native_guard_v4_probe_module", V4)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
print("V4_MODULE_IMPORT: PASS")

base = Path(tempfile.mkdtemp(prefix="black_native_guard_v4_probe_"))
workspace = base / "workspace"
external = base / "external"
junction = workspace / "redirect"
workspace.mkdir()
external.mkdir()
(external / "marker.txt").write_bytes(b"EXTERNAL_MARKER")

junction_created = False
guards = []

try:
    result = subprocess.run(
        ["cmd.exe", "/c", "mklink", "/J", str(junction), str(external)],
        capture_output=True,
        text=True
    )
    require(
        result.returncode == 0 and junction.is_dir(),
        "Junction creation failed: " + (result.stdout or "") + (result.stderr or "")
    )
    junction_created = True
    print("TEST_JUNCTION_CREATED: PASS")

    # Scenario 1: rejected intermediate directory closes immediately.
    guard1 = module.NativePathGuard(workspace)
    guards.append(guard1)

    original_open = module.nt_open_relative
    original_close = module.close_handle
    opened1 = []
    closed1 = []

    def tracked_open_1(parent, name, access, options):
        handle = original_open(parent, name, access, options)
        if name == "redirect":
            opened1.append(handle)
        return handle

    def tracked_close_1(handle):
        if any(handle is item for item in opened1):
            closed1.append(handle)
        return original_close(handle)

    module.nt_open_relative = tracked_open_1
    module.close_handle = tracked_close_1

    try:
        try:
            guard1.open_file("redirect/marker.txt")
        except RuntimeError as exc:
            require("Reparse point rejected" in str(exc), f"Unexpected rejection: {exc}")
        else:
            raise AssertionError("Junction was not rejected")
    finally:
        module.nt_open_relative = original_open
        module.close_handle = original_close

    require(len(opened1) == 1, "Rejected directory handle was not captured")
    rejected1 = opened1[0]
    require(rejected1.value is None, "Rejected handle was not closed immediately")
    require(not any(item is rejected1 for item in guard1._handles),
            "Closed rejected handle remains in guard handle list")
    require(any(item is rejected1 for item in closed1),
            "close_handle was not invoked for rejected handle")
    print("IMMEDIATE_REJECTED_HANDLE_CLOSE: PASS")
    print("CLOSED_HANDLE_REMOVED_FROM_GUARD: PASS")

    guard1.close()
    guards.remove(guard1)
    print("SCENARIO_1_GUARD_CLEANUP: PASS")

    # Scenario 2: first close attempt fails; handle must be retained for retry.
    guard2 = module.NativePathGuard(workspace)
    guards.append(guard2)

    opened2 = []
    failed_once = {"value": False}

    def tracked_open_2(parent, name, access, options):
        handle = original_open(parent, name, access, options)
        if name == "redirect":
            opened2.append(handle)
        return handle

    def fail_first_close(handle):
        if (
            opened2
            and handle is opened2[0]
            and not failed_once["value"]
        ):
            failed_once["value"] = True
            raise OSError("SIMULATED_CLOSE_FAILURE")
        return original_close(handle)

    module.nt_open_relative = tracked_open_2
    module.close_handle = fail_first_close

    try:
        try:
            guard2.open_file("redirect/marker.txt")
        except RuntimeError as exc:
            require("cleanup also failed" in str(exc),
                    f"Unexpected combined error: {exc}")
        else:
            raise AssertionError("Expected cleanup failure was not raised")
    finally:
        module.nt_open_relative = original_open
        module.close_handle = original_close

    require(len(opened2) == 1, "Second rejected handle was not captured")
    rejected2 = opened2[0]
    require(failed_once["value"], "Simulated close failure did not execute")
    require(rejected2.value is not None, "Failed-close handle was unexpectedly cleared")
    require(any(item is rejected2 for item in guard2._handles),
            "Failed-close handle was lost from guard")
    require(guard2._cleanup_failed is True, "Cleanup failure state was not set")
    print("SIMULATED_CLOSE_FAILURE: PASS")
    print("FAILED_HANDLE_RETAINED: PASS")
    print("CLEANUP_FAILURE_STATE: PASS")

    try:
        guard2.open_file("redirect/marker.txt")
    except RuntimeError as exc:
        require("cleanup" in str(exc).lower(),
                f"Unexpected blocked-operation error: {exc}")
        print("OPERATIONS_BLOCKED_DURING_INCOMPLETE_CLEANUP: PASS")
    else:
        raise AssertionError("Guard allowed operation after cleanup failure")

    # Retry with the real close_handle implementation.
    guard2.close()

    require(rejected2.value is None, "Retry did not close retained handle")
    require(not any(item is rejected2 for item in guard2._handles),
            "Retried handle still remains in guard")
    require(guard2._closed is True, "Guard did not enter closed state")
    require(guard2._cleanup_failed is False, "Cleanup failure state did not reset")
    guards.remove(guard2)

    print("CLEANUP_RETRY: PASS")
    print("RETAINED_HANDLE_RELEASED: PASS")
    print("CLEANUP_STATE_RESET: PASS")

    require(
        (external / "marker.txt").read_bytes() == b"EXTERNAL_MARKER",
        "External target was modified"
    )
    print("EXTERNAL_TARGET_UNTOUCHED: PASS")

finally:
    module.nt_open_relative = original_open
    module.close_handle = original_close

    cleanup_errors = []
    for guard in reversed(guards):
        try:
            guard.close()
        except Exception as exc:
            cleanup_errors.append(repr(exc))

    if cleanup_errors:
        raise RuntimeError("Guard cleanup errors: " + "; ".join(cleanup_errors))

    if junction_created and junction.exists():
        os.rmdir(junction)

    shutil.rmtree(base)
    print("TEMPORARY_TEST_DATA_CLEANED: PASS")

require(sha256(V3) == EXPECTED_V3, "V3 changed during probe")
require(sha256(V4) == EXPECTED_V4, "V4 changed during probe")
print("CANDIDATE_HASHES_AFTER: PASS")
print("NATIVE_PATH_GUARD_V4_CLEANUP_PROBE: PASS")
