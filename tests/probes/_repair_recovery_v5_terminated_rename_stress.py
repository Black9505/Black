import ctypes
import tempfile
import shutil
import importlib.util
from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")
spec = importlib.util.spec_from_file_location("recovery_v3_terminated_stress", source)
v3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v3)

K = v3.K
INVALID = ctypes.c_void_p(-1).value
ERROR_ALREADY_EXISTS = 183

def rename_with_terminator(src, dst):
    encoded = str(dst.resolve()).encode("utf-16-le")

    # FileNameLength excludes the UTF-16 terminator.
    size = 20 + len(encoded) + 2
    buf = ctypes.create_string_buffer(size)

    # ReplaceIfExists = FALSE; RootDirectory = NULL;
    # FileNameLength at offset 16.
    ctypes.c_uint32.from_buffer(buf, 16).value = len(encoded)

    ctypes.memmove(
        ctypes.addressof(buf) + 20,
        encoded,
        len(encoded)
    )

    # create_string_buffer initializes the trailing two bytes to 00 00.
    if bytes(buf)[20 + len(encoded):22 + len(encoded)] != b"\x00\x00":
        raise RuntimeError("TERMINATOR_NOT_ZERO")

    h = K.CreateFileW(
        str(src),
        v3.GENERIC_READ | v3.DELETE,
        v3.SHARE_ALL,
        None,
        v3.OPEN_EXISTING,
        v3.FILE_FLAG_OPEN_REPARSE_POINT,
        None
    )

    if h is None or h == INVALID:
        raise ctypes.WinError(ctypes.get_last_error())

    try:
        ctypes.set_last_error(0)
        ok = K.SetFileInformationByHandle(h, 3, buf, size)
        error = 0 if ok else ctypes.get_last_error()
    finally:
        K.CloseHandle(h)

    return bool(ok), error

def success_case(base, index):
    case = base / f"success_{index:03d}"
    case.mkdir()

    current = case
    depth = index % 9

    for _ in range(depth):
        current = current / "d" * 0 if False else current
        # Create nested directories without changing the test path semantics.
        child = current / ("d" * 8)
        child.mkdir()
        current = child

    src = current / "source.bin"
    dst = current / "target.bin"
    payload = f"SUCCESS_PAYLOAD_{index}".encode("ascii")
    expected = v3.sha(payload)
    src.write_bytes(payload)

    ok, error = rename_with_terminator(src, dst)

    names = sorted(p.name for p in current.iterdir())
    valid = (
        ok
        and names == ["target.bin"]
        and dst.exists()
        and not src.exists()
        and v3.sha(dst.read_bytes()) == expected
    )

    return valid, ok, error, names

def collision_case(base, index):
    case = base / f"collision_{index:03d}"
    case.mkdir()

    src = case / "source.bin"
    dst = case / "target.bin"

    source_payload = f"SOURCE_{index}".encode("ascii")
    target_payload = f"COMPETITOR_{index}".encode("ascii")

    src.write_bytes(source_payload)
    dst.write_bytes(target_payload)

    ok, error = rename_with_terminator(src, dst)

    valid = (
        not ok
        and error == ERROR_ALREADY_EXISTS
        and src.exists()
        and dst.exists()
        and src.read_bytes() == source_payload
        and dst.read_bytes() == target_payload
    )

    return valid, ok, error

def main():
    base = Path(tempfile.mkdtemp(prefix="BLACK_TERMINATED_STRESS_"))

    print("TERMINATED_RENAME_STRESS")
    print("TEMP_BASE:", base)

    try:
        success_pass = 0
        success_fail = 0

        for i in range(100):
            valid, ok, error, names = success_case(base, i)

            if valid:
                success_pass += 1
            else:
                success_fail += 1
                print(
                    "SUCCESS_CASE_FAIL",
                    "ITER", i,
                    "API", ok,
                    "ERROR", error,
                    "NAMES", [ascii(x) for x in names]
                )

        print(
            "SUCCESS_SUMMARY",
            "EXACT", success_pass,
            "FAILED", success_fail,
            "TOTAL", 100
        )

        collision_pass = 0
        collision_fail = 0

        for i in range(20):
            valid, ok, error = collision_case(base, i)

            if valid:
                collision_pass += 1
            else:
                collision_fail += 1
                print(
                    "COLLISION_CASE_FAIL",
                    "ITER", i,
                    "API", ok,
                    "ERROR", error
                )

        print(
            "COLLISION_SUMMARY",
            "SAFE", collision_pass,
            "FAILED", collision_fail,
            "TOTAL", 20
        )

        print("PRODUCTION_SOURCE_MODIFIED: NO")
        print("REAL_PROJECT_MODIFIED: NO")
        print("TEMP_ONLY: YES")

    finally:
        shutil.rmtree(base, ignore_errors=True)

if __name__ == "__main__":
    main()
