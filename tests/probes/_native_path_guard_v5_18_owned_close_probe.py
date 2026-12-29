import hashlib
import importlib.util
import tempfile
from pathlib import Path

candidate = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_18_candidate.py"
)
expected = "754e47638978a96013971d86df3ecec0b5e0170c105f492af050191911afd631"

assert hashlib.sha256(candidate.read_bytes()).hexdigest() == expected

spec = importlib.util.spec_from_file_location("v518_owned_close_probe", candidate)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

temp = tempfile.TemporaryDirectory(prefix="black_v518_owned_close_")
root = Path(temp.name)
(root / "nested").mkdir()
(root / "nested" / "sample.txt").write_bytes(b"owned-close-probe")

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

    def fail_once(handle):
        global injected
        if handle is working_handle and not injected:
            injected = True
            raise OSError(5, "Injected working-handle close failure")
        return original_close(handle)

    module.close_handle = fail_once

    first_close_failed = False
    try:
        guarded.close()
    except RuntimeError as exc:
        first_close_failed = True
        print("FIRST_CLOSE_ERROR:", repr(exc))
    finally:
        module.close_handle = original_close

    assert injected
    assert first_close_failed
    print("INJECTED_WORKING_CLOSE_FAILURE: PASS")

    print("WORKING_HANDLE_RETAINED:", bool(working_handle.value))
    print("PARENT_HANDLE_RETAINED:", bool(directory_handle.value))
    print("PROTECTIVE_HANDLES_RETAINED:", len(guard._protective_handles))
    print("PENDING_HANDLES:", len(guard._cleanup_pending_handles))

    assert working_handle.value
    assert directory_handle.value
    assert len(guard._protective_handles) == 1
    assert guard._cleanup_failed
    print("OWNED_HANDLE_FAILURE_STATE: PASS")

    # Retry through the same GuardedFile object.
    guarded.close()

    print("WORKING_HANDLE_AFTER_RETRY:", working_handle.value)
    print("PARENT_HANDLE_AFTER_RETRY:", directory_handle.value)
    print("OWNED_LIST_LENGTH_AFTER_RETRY:", len(guarded._owned_handles))
    print("GUARD_REGISTRY_AFTER_RETRY:", len(guard._handles))
    print("PENDING_AFTER_RETRY:", len(guard._cleanup_pending_handles))

    assert not working_handle.value
    assert not directory_handle.value
    assert not guard._cleanup_pending_handles
    print("GUARDED_FILE_RETRY: PASS")

    guard.close()
    assert guard._closed
    assert not guard._handles
    assert not guard._protective_handles
    print("FINAL_GUARD_CLEANUP: PASS")

finally:
    module.close_handle = original_close
    if guard is not None and not guard._closed:
        guard.close()
    temp.cleanup()

print("V5.18 OWNED CLOSE PROBE: PASS")
