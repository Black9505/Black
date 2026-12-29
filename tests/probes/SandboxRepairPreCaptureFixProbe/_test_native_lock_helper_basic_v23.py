import importlib.util
import os
import sys
import tempfile
from pathlib import Path

candidate_path = Path(sys.argv[1]).resolve()

spec = importlib.util.spec_from_file_location(
    "native_lock_candidate",
    candidate_path,
)

module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)

    normal = root / ".normal.lock"

    print("=== NORMAL FILE ===")

    with module.exclusive_native_lock(normal) as fd:
        print("FD:", fd)
        print("SIZE:", os.fstat(fd).st_size)
        print("POSITION:", os.lseek(fd, 0, os.SEEK_CUR))

        assert os.fstat(fd).st_size >= 1

        print("NORMAL LOCK: ACQUIRED")

    print("NORMAL LOCK: RELEASED")

    target = root / "target"
    junction = root / ".junction.lock"

    target.mkdir()

    import subprocess

    result = subprocess.run(
        ["cmd.exe", "/c", "mklink", "/J", str(junction), str(target)],
        capture_output=True,
        text=True,
    )

    print("\n=== JUNCTION ===")
    print("MKLINK EXIT:", result.returncode)

    assert result.returncode == 0, result.stderr

    try:
        with module.exclusive_native_lock(junction):
            raise AssertionError(
                "JUNCTION WAS INCORRECTLY ACCEPTED"
            )

    except module.NativeLockError as exc:
        print("JUNCTION REJECTED:", exc)

    print("JUNCTION REJECTION: PASSED")

print("\nBASIC NATIVE LOCK HELPER TEST: PASSED")
