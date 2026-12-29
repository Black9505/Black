import importlib.util
import tempfile
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_16_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_7_failure_recovery_probe",
    MODULE_PATH
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

real_close_handle = module.close_handle
passed = True


def report(name, ok):
    global passed
    print(f"{name}: {'PASS' if ok else 'FAIL'}")
    if not ok:
        passed = False


def make_tree():
    temp = tempfile.TemporaryDirectory(prefix="black_v57_failure_")
    root = Path(temp.name)
    nested = root / "level1" / "level2"
    nested.mkdir(parents=True)
    (nested / "sample.txt").write_bytes(b"FAILURE_RECOVERY_TEST")
    return temp, root


def open_guard(root):
    guard = module.NativePathGuard(str(root))
    item = guard.open_file("level1/level2/sample.txt")
    return guard, item


try:
    # ---------------------------------------------------------
    # TEST 1: final file handle close fails once, then retry.
    # ---------------------------------------------------------
    temp, root = make_tree()
    guard = None

    try:
        guard, item = open_guard(root)

        baseline = len(guard._handles)
        owned = list(item._owned_handles)
        file_handle = item.handle

        report("TEST1_FILE_HANDLE_IS_LAST_OWNED", owned[-1] is file_handle)

        failed_once = {"value": False}

        def fail_file_once(handle):
            if handle is file_handle and not failed_once["value"]:
                failed_once["value"] = True
                raise OSError("Injected one-time file CloseHandle failure")
            return real_close_handle(handle)

        module.close_handle = fail_file_once

        try:
            item.close()
            report("TEST1_INJECTED_FAILURE_PROPAGATED", False)
        except RuntimeError:
            report("TEST1_INJECTED_FAILURE_PROPAGATED", True)

        report("TEST1_FAILURE_WAS_INJECTED", failed_once["value"])
        report("TEST1_FILE_HANDLE_REMAINS_OPEN", file_handle.value is not None)
        report("TEST1_REGISTRY_RETAINS_ALL_OWNED", all(
            any(entry is handle for entry in guard._handles)
            for handle in owned
        ))
        report("TEST1_CLEANUP_FLAG_SET", guard._cleanup_failed is True)
        report("TEST1_GUARD_NOT_CLOSED", guard._closed is False)

        module.close_handle = real_close_handle

        item.close()

        report("TEST1_RETRY_CLOSED_FILE", file_handle.value is None)
        report(
            "TEST1_RETRY_REMOVED_OWNED_HANDLES",
            all(not any(entry is handle for entry in guard._handles)
                for handle in owned)
        )
        report(
            "TEST1_REGISTRY_RETURNED_TO_BASELINE",
            len(guard._handles) == baseline - len(owned)
        )

        guard.close()
        report("TEST1_GUARD_CLEANUP_COMPLETED", guard._closed is True)
        report("TEST1_REGISTRY_EMPTY", len(guard._handles) == 0)

    finally:
        module.close_handle = real_close_handle
        if guard is not None and not guard._closed:
            guard.close()
        temp.cleanup()

    # ---------------------------------------------------------
    # TEST 2: intermediate directory handle close fails once.
    # ---------------------------------------------------------
    temp, root = make_tree()
    guard = None

    try:
        guard, item = open_guard(root)

        owned = list(item._owned_handles)
        file_handle = item.handle
        failed_directory = owned[-2]

        report(
            "TEST2_DIRECTORY_HANDLE_SELECTED",
            failed_directory is not file_handle
        )

        failed_once = {"value": False}

        def fail_directory_once(handle):
            if handle is failed_directory and not failed_once["value"]:
                failed_once["value"] = True
                raise OSError("Injected one-time directory CloseHandle failure")
            return real_close_handle(handle)

        module.close_handle = fail_directory_once

        try:
            item.close()
            report("TEST2_INJECTED_FAILURE_PROPAGATED", False)
        except RuntimeError:
            report("TEST2_INJECTED_FAILURE_PROPAGATED", True)

        report("TEST2_FAILURE_WAS_INJECTED", failed_once["value"])
        report("TEST2_FILE_CLOSED_BEFORE_DIRECTORY_FAILURE",
               file_handle.value is None)
        report("TEST2_FAILED_DIRECTORY_REMAINS_OPEN",
               failed_directory.value is not None)
        report("TEST2_CLEANUP_FLAG_SET", guard._cleanup_failed is True)

        remaining_owned = [
            handle for handle in owned if handle.value is not None
        ]

        report(
            "TEST2_PARENT_HANDLES_RETAINED",
            all(any(entry is handle for entry in guard._handles)
                for handle in remaining_owned)
        )

        module.close_handle = real_close_handle
        item.close()

        report(
            "TEST2_RETRY_CLOSED_ALL_OWNED",
            all(handle.value is None for handle in owned)
        )
        report(
            "TEST2_RETRY_REMOVED_ALL_OWNED",
            all(not any(entry is handle for entry in guard._handles)
                for handle in owned)
        )

        guard.close()
        report("TEST2_GUARD_CLOSED", guard._closed is True)
        report("TEST2_REGISTRY_EMPTY", len(guard._handles) == 0)

    finally:
        module.close_handle = real_close_handle
        if guard is not None and not guard._closed:
            guard.close()
        temp.cleanup()

    # ---------------------------------------------------------
    # TEST 3: Guard.close recovers after wrapper cleanup failure.
    # ---------------------------------------------------------
    temp, root = make_tree()
    guard = None

    try:
        guard, item = open_guard(root)
        owned = list(item._owned_handles)
        file_handle = item.handle

        failed_once = {"value": False}

        def fail_file_once_again(handle):
            if handle is file_handle and not failed_once["value"]:
                failed_once["value"] = True
                raise OSError("Injected failure before Guard.close")
            return real_close_handle(handle)

        module.close_handle = fail_file_once_again

        try:
            item.close()
            report("TEST3_WRAPPER_FAILURE_PROPAGATED", False)
        except RuntimeError:
            report("TEST3_WRAPPER_FAILURE_PROPAGATED", True)

        module.close_handle = real_close_handle

        guard.close()

        report("TEST3_GUARD_CLOSED", guard._closed is True)
        report("TEST3_REGISTRY_EMPTY", len(guard._handles) == 0)
        report("TEST3_FILE_HANDLE_CLOSED", file_handle.value is None)
        report("TEST3_ALL_OWNED_HANDLES_CLOSED",
               all(handle.value is None for handle in owned))
        report("TEST3_CLEANUP_FLAG_CLEAR",
               guard._cleanup_failed is False)

        try:
            item.close()
            report("TEST3_WRAPPER_CLOSE_AFTER_GUARD", True)
        except Exception:
            report("TEST3_WRAPPER_CLOSE_AFTER_GUARD", False)

    finally:
        module.close_handle = real_close_handle
        if guard is not None and not guard._closed:
            guard.close()
        temp.cleanup()

finally:
    module.close_handle = real_close_handle

print(
    "\nV5_7_FAILURE_RECOVERY_PROBE:",
    "PASS" if passed else "FAIL"
)

if not passed:
    raise SystemExit(1)
