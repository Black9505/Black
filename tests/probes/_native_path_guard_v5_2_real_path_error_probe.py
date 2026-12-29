import hashlib
import importlib.util
import tempfile
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_2_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_2_real_path_probe",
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

def handle_state(guard):
    return tuple(id(handle) for handle in guard._handles)

def expect_open_failure(guard, relative_path, label, baseline):
    try:
        result = guard.open_file(relative_path)
    except Exception as exc:
        report(label + "_REJECTED", True)
        print(label + "_ERROR:", type(exc).__name__, str(exc)[:240])
    else:
        report(label + "_REJECTED", False)
        try:
            result.close()
        except Exception:
            pass

    report(
        label + "_HANDLE_REGISTRY_UNCHANGED",
        handle_state(guard) == baseline
    )
    report(
        label + "_GUARD_STILL_OPEN",
        guard._closed is False
    )
    report(
        label + "_CLEANUP_FLAG_CLEAR",
        guard._cleanup_failed is False
    )

temp = tempfile.TemporaryDirectory(prefix="black_v52_real_paths_")
root = Path(temp.name)

(root / "ordinary.txt").write_bytes(b"ORDINARY_FILE")
(root / "not_a_directory.txt").write_bytes(b"NOT_A_DIRECTORY")
(root / "ordinary_dir").mkdir()

guard = None

try:
    guard = module.NativePathGuard(str(root))
    baseline = handle_state(guard)

    print("BASELINE_HANDLE_COUNT:", len(baseline))

    # 1. Missing final file.
    expect_open_failure(
        guard,
        "missing.txt",
        "MISSING_FINAL_FILE",
        baseline
    )

    # 2. Directory supplied where a file is expected.
    expect_open_failure(
        guard,
        "ordinary_dir",
        "DIRECTORY_AS_FINAL_FILE",
        baseline
    )

    # 3. Missing intermediate directory.
    expect_open_failure(
        guard,
        "missing_parent\\child.txt",
        "MISSING_INTERMEDIATE_DIRECTORY",
        baseline
    )

    # 4. Ordinary file supplied as an intermediate directory.
    expect_open_failure(
        guard,
        "not_a_directory.txt\\child.txt",
        "FILE_AS_INTERMEDIATE_DIRECTORY",
        baseline
    )

    # Verify that the ordinary file remains unchanged.
    report(
        "ORDINARY_FILE_CONTENT_UNCHANGED",
        (root / "ordinary.txt").read_bytes() == b"ORDINARY_FILE"
    )
    report(
        "INTERMEDIATE_FILE_CONTENT_UNCHANGED",
        (root / "not_a_directory.txt").read_bytes() == b"NOT_A_DIRECTORY"
    )

    report(
        "FINAL_HANDLE_REGISTRY_RESTORED",
        handle_state(guard) == baseline
    )

finally:
    if guard is not None:
        try:
            guard.close()
        except Exception as exc:
            print("GUARD_CLOSE_WARNING:", repr(exc))
            passed = False

    temp.cleanup()

print(
    "V5_2_REAL_PATH_ERROR_PROBE:",
    "PASS" if passed else "FAIL"
)

if not passed:
    raise SystemExit(1)
