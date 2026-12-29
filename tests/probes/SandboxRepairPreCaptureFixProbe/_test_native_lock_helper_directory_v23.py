import importlib.util
import sys
import tempfile
from pathlib import Path

candidate = Path(sys.argv[1]).resolve()

spec = importlib.util.spec_from_file_location(
    "native_lock_candidate",
    candidate,
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    directory_path = root / ".directory.lock"
    directory_path.mkdir()

    print("=== ORDINARY DIRECTORY REJECTION ===")

    try:
        with module.exclusive_native_lock(directory_path):
            raise AssertionError(
                "Helper unexpectedly accepted an ordinary directory"
            )
    except module.NativeLockError as exc:
        message = str(exc)
        print("REJECTED:", message)

        assert "directory" in message.lower(), (
            "Directory was rejected, but not for the expected reason"
        )

    assert directory_path.is_dir()
    print("DIRECTORY STILL EXISTS: CONFIRMED")

    print("\n=== NORMAL FILE STILL ACCEPTED ===")

    normal_path = root / ".normal.lock"

    with module.exclusive_native_lock(normal_path) as fd:
        print("NORMAL FILE FD:", fd)
        assert normal_path.is_file()
        assert normal_path.stat().st_size == 1

    print("NORMAL FILE ACCEPTED: CONFIRMED")

print("\nORDINARY DIRECTORY REJECTION TEST: PASSED")
