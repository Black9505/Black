import importlib.util
import os
import shutil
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

base = Path(tempfile.mkdtemp(prefix="black_guard_race_"))
workspace = base / "workspace"
moved = base / "workspace_moved"
replacement = base / "replacement.bin"

guard = None

try:
    workspace.mkdir()

    target = workspace / "normal.txt"
    target.write_bytes(b"ORIGINAL_CONTENT")

    replacement.write_bytes(b"REPLACEMENT_CONTENT")

    guard = NativePathGuard(workspace)
    guarded_file = guard.open_file("normal.txt")

    print("GUARD_AND_FILE_HANDLE_OPEN: PASS")

    # 1. Directory rename must be blocked while its handle is pinned.
    try:
        os.rename(workspace, moved)
    except OSError as exc:
        code = getattr(exc, "winerror", None)

        if code not in (5, 32):
            raise RuntimeError(
                f"Unexpected directory rename error: "
                f"winerror={code}, error={exc}"
            ) from exc

        print(
            f"DIRECTORY_RENAME_BLOCKED: PASS (WinError={code})"
        )
    else:
        raise RuntimeError(
            "Directory rename unexpectedly succeeded "
            "while directory handle was pinned"
        )

    if not workspace.is_dir() or moved.exists():
        raise RuntimeError(
            "Directory state changed after blocked rename"
        )

    print("DIRECTORY_STATE_UNCHANGED: PASS")

    # 2. Replacing an opened file must be blocked.
    try:
        os.replace(replacement, target)
    except OSError as exc:
        code = getattr(exc, "winerror", None)

        if code not in (5, 32):
            raise RuntimeError(
                f"Unexpected file replacement error: "
                f"winerror={code}, error={exc}"
            ) from exc

        print(
            f"OPEN_FILE_REPLACEMENT_BLOCKED: PASS "
            f"(WinError={code})"
        )
    else:
        raise RuntimeError(
            "File replacement unexpectedly succeeded "
            "while file handle was open"
        )

    if target.read_bytes() != b"ORIGINAL_CONTENT":
        raise RuntimeError(
            "Target file changed after blocked replacement"
        )

    if not replacement.is_file():
        raise RuntimeError(
            "Replacement source disappeared after blocked operation"
        )

    print("FILE_CONTENT_UNCHANGED: PASS")
    print("REPLACEMENT_SOURCE_PRESERVED: PASS")

    # 3. Close every guard handle.
    guard.close()
    guard = None
    guarded_file = None

    print("ALL_GUARD_HANDLES_CLOSED: PASS")

    # 4. The same operations should now succeed.
    os.rename(workspace, moved)

    if workspace.exists() or not moved.is_dir():
        raise RuntimeError(
            "Directory rename after close did not complete correctly"
        )

    print("DIRECTORY_RENAME_AFTER_CLOSE: PASS")

    moved_target = moved / "normal.txt"
    os.replace(replacement, moved_target)

    if moved_target.read_bytes() != b"REPLACEMENT_CONTENT":
        raise RuntimeError(
            "File replacement after close produced wrong content"
        )

    if replacement.exists():
        raise RuntimeError(
            "Replacement source still exists after successful replace"
        )

    print("FILE_REPLACEMENT_AFTER_CLOSE: PASS")
    print("FINAL_FILE_CONTENT_VALID: PASS")
    print("NATIVE_PATH_GUARD_RACE_PROBE: PASS")

finally:
    if guard is not None:
        guard.close()

    shutil.rmtree(base, ignore_errors=False)
    print("TEMPORARY_TEST_DATA_CLEANED: PASS")