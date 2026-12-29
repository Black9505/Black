import hashlib
import importlib.util
import tempfile
from pathlib import Path

candidate = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_18_candidate.py"
)

expected = "754e47638978a96013971d86df3ecec0b5e0170c105f492af050191911afd631"
actual = hashlib.sha256(candidate.read_bytes()).hexdigest()
assert actual == expected, f"Candidate hash mismatch: {actual}"

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v518_close_order_probe",
    candidate
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

temp = tempfile.TemporaryDirectory(prefix="black_v518_close_order_")
root = Path(temp.name)
(root / "sample.txt").write_bytes(b"V5.18_CLOSE_ORDER_PROBE")

guard = None
original_close_handle = module.close_handle
failure_injected = False
result_ok = False

try:
    guard = module.NativePathGuard(str(root))
    item = guard.open_file("sample.txt")

    working = item.handle
    protective = next(iter(guard._protective_handles.values()))

    assert working.value, "Working HANDLE is invalid"
    assert protective.value, "Protective HANDLE is invalid"
    assert protective is not working

    print("WORKING_HANDLE:", hex(working.value))
    print("PROTECTIVE_HANDLE:", hex(protective.value))

    def injected_close(handle):
        global failure_injected

        if handle is working and not failure_injected:
            failure_injected = True
            raise OSError(5, "INJECTED_CLOSE_FAILURE")

        return original_close_handle(handle)

    module.close_handle = injected_close

    caught = None
    try:
        guard.close()
    except Exception as exc:
        caught = exc

    module.close_handle = original_close_handle

    assert failure_injected, "CloseHandle failure was not injected"
    assert caught is not None, "Guard close unexpectedly reported success"

    working_open = bool(working.value)
    protective_open = bool(protective.value)
    protective_registered = (
        protective in guard._handles
        and any(
            value is protective
            for value in guard._protective_handles.values()
        )
    )

    print("INJECTED_CLOSE_FAILURE: YES")
    print("GUARD_CLOSE_EXCEPTION:", repr(caught))
    print("WORKING_HANDLE_STILL_OPEN:", working_open)
    print("PROTECTIVE_HANDLE_STILL_OPEN:", protective_open)
    print("PROTECTIVE_HANDLE_STILL_REGISTERED:", protective_registered)

    invariant_ok = (
        working_open
        and protective_open
        and protective_registered
    )

    print(
        "PROTECTION_INVARIANT:",
        "PASS" if invariant_ok else "FAIL"
    )

    if not invariant_ok:
        raise AssertionError("V5.18 protection invariant failed")

    print("DEFECT_REPRODUCED: NO")

    module.close_handle = original_close_handle
    guard.close()

    assert guard._closed is True
    assert guard._handles == []
    assert guard._cleanup_pending_handles == {}
    assert guard._protective_handles == {}

    print("RETRY_CLEANUP: PASS")
    print("ALL_HANDLES_RELEASED: PASS")

    result_ok = True

finally:
    module.close_handle = original_close_handle

    if guard is not None and not guard._closed:
        guard.close()

    temp.cleanup()

if not result_ok:
    raise SystemExit("PROBE DID NOT COMPLETE")

print("V5.18 CLOSE ORDER PROBE: COMPLETED")
