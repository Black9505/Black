import importlib.util
import tempfile
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_15_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_8_multiple_failure_probe",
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


temp = tempfile.TemporaryDirectory(prefix="black_v58_multiple_failure_")
root = Path(temp.name)
nested = root / "level1" / "level2"
nested.mkdir(parents=True)
target = nested / "sample.txt"
target.write_bytes(b"V5_8_MULTIPLE_FAILURE")

guard = None

try:
    guard = module.NativePathGuard(str(root))
    item = guard.open_file("level1/level2/sample.txt")

    original_handles = list(guard._handles)
    file_handle = item.handle

    # Два разных handles: конечный файл и корневой handle тома.
    failed_handles = [
        file_handle,
        original_handles[0],
    ]

    report(
        "TWO_DISTINCT_FAILURE_TARGETS",
        failed_handles[0] is not failed_handles[1]
    )

    attempts = {id(handle): 0 for handle in failed_handles}
    injected = set()

    def fail_two_handles_once(handle):
        key = id(handle)

        if key in attempts:
            attempts[key] += 1

            if key not in injected:
                injected.add(key)
                raise OSError(
                    "Injected one-time CloseHandle failure"
                )

        return real_close_handle(handle)

    module.close_handle = fail_two_handles_once

    # Первая попытка: два отказа в рамках одного Guard.close().
    try:
        guard.close()
        report("FIRST_CLOSE_FAILURE_PROPAGATED", False)
    except RuntimeError:
        report("FIRST_CLOSE_FAILURE_PROPAGATED", True)

    report("BOTH_FAILURES_INJECTED", len(injected) == 2)

    report(
        "GUARD_NOT_MARKED_CLOSED",
        guard._closed is False
    )

    report(
        "CLEANUP_FAILURE_FLAG_SET",
        guard._cleanup_failed is True
    )

    report(
        "REGISTRY_CONTAINS_ONLY_TWO_FAILED_HANDLES",
        len(guard._handles) == 2
        and all(
            any(entry is failed for entry in guard._handles)
            for failed in failed_handles
        )
    )

    report(
        "FAILED_HANDLES_REMAIN_OPEN",
        all(handle.value is not None for handle in failed_handles)
    )

    report(
        "OTHER_HANDLES_CLOSED",
        all(
            handle.value is None
            for handle in original_handles
            if all(handle is not failed for failed in failed_handles)
        )
    )

    print("REGISTRY_AFTER_FIRST_CLOSE:", len(guard._handles))
    print("FAILED_HANDLE_ATTEMPTS:", attempts)

    # Восстанавливаем настоящую функцию закрытия.
    module.close_handle = real_close_handle

    # Вторая попытка должна закрыть оставшиеся два handles.
    guard.close()

    report(
        "SECOND_CLOSE_COMPLETED",
        guard._closed is True
    )

    report(
        "REGISTRY_EMPTY_AFTER_RETRY",
        len(guard._handles) == 0
    )

    report(
        "BOTH_FAILED_HANDLES_NOW_CLOSED",
        all(handle.value is None for handle in failed_handles)
    )

    report(
        "CLEANUP_FLAG_RESET",
        guard._cleanup_failed is False
    )

    # Повторное закрытие не должно вызывать новые попытки закрытия.
    attempts_before_repeat = dict(attempts)
    guard.close()

    report(
        "REPEATED_GUARD_CLOSE_IS_IDEMPOTENT",
        guard._closed is True
        and len(guard._handles) == 0
        and attempts == attempts_before_repeat
    )

    # Wrapper должен безопасно закрываться после закрытия Guard.
    try:
        item.close()
        report("WRAPPER_CLOSE_AFTER_GUARD", True)
    except Exception as exc:
        print("WRAPPER_CLOSE_ERROR:", repr(exc))
        report("WRAPPER_CLOSE_AFTER_GUARD", False)

finally:
    module.close_handle = real_close_handle

    if guard is not None and not guard._closed:
        try:
            guard.close()
        except Exception as exc:
            print("FINAL_CLEANUP_ERROR:", repr(exc))
            passed = False

    temp.cleanup()

print(
    "\nV5_8_MULTIPLE_FAILURE_PROBE:",
    "PASS" if passed else "FAIL"
)

if not passed:
    raise SystemExit(1)

