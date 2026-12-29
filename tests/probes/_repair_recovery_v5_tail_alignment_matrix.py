import ctypes
import tempfile
import importlib.util
import shutil
from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")
spec = importlib.util.spec_from_file_location("recovery_v3_tail_matrix", source)
v3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v3)

K = v3.K
INVALID = ctypes.c_void_p(-1).value

def run_one(base, index, extra):
    case = base / f"case_{index:03d}"
    case.mkdir()

    src = case / "source.bin"
    dst = case / "target.bin"
    payload = b"TAIL_ALIGNMENT_MATRIX"
    expected_hash = v3.sha(payload)
    src.write_bytes(payload)

    encoded = str(dst.resolve()).encode("utf-16-le")
    size = 20 + len(encoded) + extra
    buf = ctypes.create_string_buffer(size)

    ctypes.c_uint32.from_buffer(buf, 16).value = len(encoded)
    ctypes.memmove(ctypes.addressof(buf) + 20, encoded, len(encoded))

    h = K.CreateFileW(
        str(src), v3.GENERIC_READ | v3.DELETE, v3.SHARE_ALL,
        None, v3.OPEN_EXISTING, v3.FILE_FLAG_OPEN_REPARSE_POINT, None
    )

    if h is None or h == INVALID:
        raise ctypes.WinError(ctypes.get_last_error())

    try:
        if v3.read_handle(h) != expected_hash:
            raise RuntimeError("SOURCE_HASH_MISMATCH")

        ctypes.set_last_error(0)
        ok = K.SetFileInformationByHandle(h, 3, buf, size)
        error = 0 if ok else ctypes.get_last_error()
    finally:
        K.CloseHandle(h)

    names = sorted(p.name for p in case.iterdir())
    exact = (
        bool(ok)
        and names == ["target.bin"]
        and dst.exists()
        and not src.exists()
        and v3.sha(dst.read_bytes()) == expected_hash
    )

    return exact, bool(ok), error, names

def main():
    base = Path(tempfile.mkdtemp(prefix="BLACK_TAIL_MATRIX_"))
    print("TAIL_ALIGNMENT_MATRIX")
    print("TEMP_BASE:", base)

    try:
        for extra in (0, 2, 4, 6):
            passed = 0
            api_errors = 0
            corrupted = 0

            for i in range(10):
                exact, api_ok, error, names = run_one(
                    base, extra * 100 + i, extra
                )

                if exact:
                    passed += 1
                elif not api_ok:
                    api_errors += 1
                    print("API_FAIL", "EXTRA", extra, "ITER", i,
                          "ERROR", error, "NAMES", [ascii(x) for x in names])
                else:
                    corrupted += 1
                    print("NAME_OR_DATA_FAIL", "EXTRA", extra, "ITER", i,
                          "NAMES", [ascii(x) for x in names])

            print(
                "SUMMARY",
                "EXTRA_BYTES", extra,
                "EXACT", passed,
                "API_ERRORS", api_errors,
                "CORRUPTED", corrupted,
                "TOTAL", 10
            )

        print("PRODUCTION_SOURCE_MODIFIED: NO")
        print("REAL_PROJECT_MODIFIED: NO")
        print("TEMP_ONLY: YES")
    finally:
        shutil.rmtree(base, ignore_errors=True)

if __name__ == "__main__":
    main()
