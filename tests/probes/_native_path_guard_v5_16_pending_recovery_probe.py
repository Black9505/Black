import importlib.util
import tempfile
from pathlib import Path

CANDIDATE = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_16_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_14_pending_probe",
    CANDIDATE,
)
if spec is None or spec.loader is None:
    raise RuntimeError("Cannot load V5.14 candidate")

module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

passed = True

def check(condition, label):
    global passed
    print(f"{label}: {'PASS' if condition else 'FAIL'}")
    if not condition:
        passed = False

real_close_handle = module.close_handle
guard = None

try:
    with tempfile.TemporaryDirectory(prefix="native_guard_v514_") as temp:
        project = Path(temp)

        paths = [
            ("one", "nested_a", "file_a.txt"),
            ("two", "nested_b", "file_b.txt"),
        ]

        for folder, nested, filename in paths:
            directory = project / folder / nested
            directory.mkdir(parents=True)
            (directory / filename).write_text(
                f"V5.14 recovery test: {filename}",
                encoding="utf-8",
            )

        guard = module.NativePathGuard(str(project))

        item1 = guard.open_file("one/nested_a/file_a.txt")
        item2 = guard.open_file("two/nested_b/file_b.txt")

        owned1 = list(item1._owned_handles)
        owned2 = list(item2._owned_handles)

        ids1 = {id(handle) for handle in owned1}
        ids2 = {id(handle) for handle in owned2}

        check(bool(owned1) and bool(owned2), "TWO_WRAPPERS_OPENED")
        check(not (ids1 & ids2), "OWNED_HANDLE_SETS_ARE_DISTINCT")

        targets = {
            id(item1.handle): item1.handle,
            id(item2.handle): item2.handle,
        }

        injected = set()
        attempts = {key: 0 for key in targets}

        def fail_each_file_once(handle):
            key = id(handle)

            if key in targets:
                attempts[key] += 1
                if key not in injected:
                    injected.add(key)
                    raise OSError(
                        f"V5_14_INJECTED_CLOSE_FAILURE_{key}"
                    )

            return real_close_handle(handle)

        module.close_handle = fail_each_file_once

        # Inject one failure into each independent wrapper.
        for number, item in ((1, item1), (2, item2)):
            try:
                item.close()
                check(False, f"WRAPPER_{number}_FAILURE_PROPAGATED")
            except RuntimeError:
                check(True, f"WRAPPER_{number}_FAILURE_PROPAGATED")

        expected_pending = ids1 | ids2
        actual_pending = set(guard._cleanup_pending_handles)

        check(len(injected) == 2, "TWO_FAILURES_INJECTED")
        check(
            expected_pending.issubset(actual_pending),
            "BOTH_WRAPPERS_REGISTERED_AS_PENDING",
        )
        check(
            guard._cleanup_failed is True,
            "CLEANUP_BLOCK_FLAG_SET",
        )

        # Restore the real close operation before recovery.
        module.close_handle = real_close_handle

        # Recover only wrapper 1.
        item1.close()

        pending_after_first = set(guard._cleanup_pending_handles)

        check(
            all(handle.value is None for handle in owned1),
            "FIRST_WRAPPER_ALL_HANDLES_CLOSED",
        )
        check(
            pending_after_first == ids2,
            "SECOND_WRAPPER_REMAINS_PENDING",
        )
        check(
            guard._cleanup_failed is True,
            "FLAG_REMAINS_SET_WHILE_SECOND_PENDING",
        )

        # New opens must remain blocked while wrapper 2 is pending.
        try:
            guard.open_file("one/nested_a/file_a.txt")
            check(False, "NEW_OPEN_BLOCKED_WHILE_PENDING")
        except RuntimeError:
            check(True, "NEW_OPEN_BLOCKED_WHILE_PENDING")

        # Recover wrapper 2.
        item2.close()

        check(
            all(handle.value is None for handle in owned2),
            "SECOND_WRAPPER_ALL_HANDLES_CLOSED",
        )
        check(
            not guard._cleanup_pending_handles,
            "PENDING_REGISTRY_EMPTY",
        )
        check(
            guard._cleanup_failed is False,
            "CLEANUP_BLOCK_FLAG_CLEARED",
        )

        # New open must now be allowed.
        item3 = guard.open_file("one/nested_a/file_a.txt")
        check(
            item3.handle.value is not None,
            "NEW_OPEN_ALLOWED_AFTER_FULL_RECOVERY",
        )
        item3.close()
        check(
            item3.handle.value is None,
            "POST_RECOVERY_FILE_CLOSED",
        )

        guard.close()
        check(guard._closed is True, "GUARD_CLOSED")
        check(not guard._handles, "GUARD_HANDLE_REGISTRY_EMPTY")
        check(
            not guard._cleanup_pending_handles,
            "FINAL_PENDING_REGISTRY_EMPTY",
        )

finally:
    module.close_handle = real_close_handle

    if guard is not None and not guard._closed:
        guard.close()

print()
print("===== V5.14 RESULT =====")
print("V5_14_PENDING_RECOVERY_PROBE:", "PASS" if passed else "FAIL")

if not passed:
    raise SystemExit(1)
