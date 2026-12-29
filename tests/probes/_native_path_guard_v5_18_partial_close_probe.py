import hashlib
import importlib.util
import tempfile
from pathlib import Path

candidate = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_18_candidate.py")
expected = "754e47638978a96013971d86df3ecec0b5e0170c105f492af050191911afd631"
assert hashlib.sha256(candidate.read_bytes()).hexdigest() == expected

spec = importlib.util.spec_from_file_location("v518_partial_close_probe", candidate)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

temp = tempfile.TemporaryDirectory(prefix="black_v518_partial_close_")
root = Path(temp.name)
(root / "nested").mkdir()
(root / "nested" / "sample.txt").write_bytes(b"partial-close-probe")

guard = None
original_close = module.close_handle
injected = False

try:
    guard = module.NativePathGuard(str(root))
    guarded = guard.open_file("nested/sample.txt")

    owned = list(guarded._owned_handles)
    assert len(owned) == 2, f"Expected directory + file handles: {len(owned)}"
    directory_handle, working_handle = owned
    assert directory_handle.value and working_handle.value

    def fail_parent_once(handle):
        global injected
        if handle is directory_handle and not injected:
            injected = True
            raise OSError(5, "Injected parent-directory close failure")
        return original_close(handle)

    module.close_handle = fail_parent_once
    first_close_failed = False

    try:
        guarded.close()
    except RuntimeError as exc:
        first_close_failed = True
        print("FIRST_CLOSE_ERROR:", repr(exc))
    finally:
        module.close_handle = original_close

    assert injected, "Parent close failure was not injected"
    assert first_close_failed, "Expected first close to fail"
    print("INJECTED_PARENT_CLOSE_FAILURE: PASS")

    print("WORKING_HANDLE_AFTER_PARTIAL_CLOSE:", working_handle.value)
    print("PARENT_HANDLE_RETAINED:", bool(directory_handle.value))
    print("PROTECTIVE_HANDLES_RETAINED:", len(guard._protective_handles))
    print("PENDING_HANDLES:", len(guard._cleanup_pending_handles))
    print("CLEANUP_FAILED:", guard._cleanup_failed)

    assert working_handle.value is None
    assert directory_handle.value
    assert directory_handle in guard._cleanup_pending_handles
    assert working_handle not in guard._handles
    assert directory_handle in guard._handles
    assert len(guard._protective_handles) == 1
    assert all(h.value for h in guard._protective_handles.values())
    assert guard._cleanup_failed
    print("PARTIAL_CLOSE_STATE: PASS")

    guarded.close()

    print("WORKING_HANDLE_AFTER_RETRY:", working_handle.value)
    print("PARENT_HANDLE_AFTER_RETRY:", directory_handle.value)
    print("PENDING_AFTER_RETRY:", len(guard._cleanup_pending_handles))
    print("PROTECTIVE_HANDLES_AFTER_RETRY:", len(guard._protective_handles))
    print("CLEANUP_FAILED_AFTER_RETRY:", guard._cleanup_failed)

    assert working_handle.value is None
    assert directory_handle.value is None
    assert not guard._cleanup_pending_handles
    assert not guard._cleanup_failed
    assert len(guard._protective_handles) == 1
    assert all(h.value for h in guard._protective_handles.values())
    print("PARTIAL_CLOSE_RETRY: PASS")

    guard.close()
    assert guard._closed
    assert not guard._handles
    assert not guard._protective_handles
    assert not guard._cleanup_pending_handles
    print("FINAL_GUARD_CLEANUP: PASS")

finally:
    module.close_handle = original_close
    if guard is not None and not guard._closed:
        guard.close()
    temp.cleanup()

print("V5.18 PARTIAL CLOSE PROBE: PASS")