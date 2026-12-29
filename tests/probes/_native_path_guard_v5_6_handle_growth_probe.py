import importlib.util
import tempfile
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_2_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_6_growth_probe",
    MODULE_PATH
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

passed = True

def report(name, ok):
    global passed
    print(f"{name}: {'PASS' if ok else 'FAIL'}")
    if not ok:
        passed = False

temp = tempfile.TemporaryDirectory(prefix="black_v56_growth_")
root = Path(temp.name)
nested = root / "level1" / "level2"
nested.mkdir(parents=True)
(nested / "sample.txt").write_bytes(b"V5_6_HANDLE_GROWTH")

guard = None

try:
    guard = module.NativePathGuard(str(root))

    baseline_registry = len(guard._handles)
    baseline_ids = {id(h) for h in guard._handles}

    print("BASELINE_REGISTRY_SIZE:", baseline_registry)

    iterations = 100
    closed_file_handles = 0
    opened_file_ids = set()
    errors = []

    for index in range(iterations):
        try:
            guarded = guard.open_file("level1/level2/sample.txt")
            opened_file_ids.add(id(guarded.handle))

            if not guarded.handle.value:
                errors.append(f"Invalid handle at iteration {index}")
                continue

            guarded.close()

            if guarded.handle.value is None:
                closed_file_handles += 1
            else:
                errors.append(f"Handle still open at iteration {index}")

        except Exception as exc:
            errors.append(f"Iteration {index}: {exc!r}")

    print("ITERATIONS:", iterations)
    print("CLOSED_FILE_HANDLES:", closed_file_handles)
    print("UNIQUE_FILE_HANDLE_OBJECTS:", len(opened_file_ids))
    print("REGISTRY_SIZE_AFTER_CYCLES:", len(guard._handles))
    print("REGISTRY_GROWTH:", len(guard._handles) - baseline_registry)

    report("ALL_100_OPEN_CLOSE_CYCLES", not errors)
    report("ALL_FILE_HANDLES_CLOSED", closed_file_handles == iterations)
    report("UNIQUE_FILE_HANDLE_OBJECTS", len(opened_file_ids) == iterations)

    if errors:
        print("FIRST_ERRORS:")
        for item in errors[:10]:
            print(item)

    live_registry = [
        h for h in guard._handles
        if h is not None and h.value
    ]

    print("LIVE_HANDLES_IN_REGISTRY:", len(live_registry))

    report(
        "NO_DUPLICATE_HANDLE_OBJECTS_IN_REGISTRY",
        len({id(h) for h in guard._handles}) == len(guard._handles)
    )

    report(
        "BASELINE_HANDLES_STILL_REGISTERED",
        baseline_ids.issubset({id(h) for h in guard._handles})
    )

    guard.close()

    report("GUARD_CLOSED", guard._closed is True)
    report("REGISTRY_EMPTY_AFTER_GUARD_CLOSE", len(guard._handles) == 0)
    report("CLEANUP_FLAG_CLEAR", guard._cleanup_failed is False)

finally:
    if guard is not None and not guard._closed:
        try:
            guard.close()
        except Exception as exc:
            print("FINAL_CLEANUP_WARNING:", repr(exc))
            passed = False

    temp.cleanup()

print(
    "V5_6_HANDLE_GROWTH_PROBE:",
    "PASS" if passed else "FAIL"
)

if not passed:
    raise SystemExit(1)
