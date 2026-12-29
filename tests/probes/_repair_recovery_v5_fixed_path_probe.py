import ctypes
import tempfile
import importlib.util
import shutil
from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")
spec = importlib.util.spec_from_file_location("recovery_v3_fixed_path_probe", source)
v3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v3)

K = v3.K

K.SetFileInformationByHandle.argtypes = [
    ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32
]
K.SetFileInformationByHandle.restype = ctypes.c_int

K.CreateFileW.argtypes = [
    ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
    ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p
]
K.CreateFileW.restype = ctypes.c_void_p

K.CloseHandle.argtypes = [ctypes.c_void_p]
K.CloseHandle.restype = ctypes.c_int

INVALID = ctypes.c_void_p(-1).value

def run_one(base, index):
    case = base / f"case_{index:03d}"
    case.mkdir()

    src = case / "source.bin"
    dst = case / "target.bin"
    payload = b"FIXED_PATH_PAYLOAD"
    src.write_bytes(payload)

    encoded = str(dst.resolve()).encode("utf-16-le")
    size = 20 + len(encoded)

    buf = ctypes.create_string_buffer(size)
    address = ctypes.addressof(buf)
    ctypes.memset(address, 0, size)
    ctypes.memmove(address + 16, len(encoded).to_bytes(4, "little"), 4)
    ctypes.memmove(address + 20, encoded, len(encoded))

    raw_before = ctypes.string_at(address, size)
    length_before = int.from_bytes(raw_before[16:20], "little")
    name_before = raw_before[20:20 + length_before]

    h = K.CreateFileW(
        str(src), v3.GENERIC_READ | v3.DELETE, v3.SHARE_ALL,
        None, v3.OPEN_EXISTING, v3.FILE_FLAG_OPEN_REPARSE_POINT, None
    )

    if h is None or h == INVALID:
        raise ctypes.WinError(ctypes.get_last_error())

    try:
        if v3.read_handle(h) != v3.sha(payload):
            raise RuntimeError("SOURCE_HASH_MISMATCH")

        ctypes.set_last_error(0)
        ok = K.SetFileInformationByHandle(h, 3, buf, size)
        error = 0 if ok else ctypes.get_last_error()
    finally:
        K.CloseHandle(h)

    names = sorted(p.name for p in case.iterdir())
    valid = (
        ok
        and names == ["target.bin"]
        and dst.exists()
        and not src.exists()
        and dst.read_bytes() == payload
    )

    return {
        "valid": valid,
        "api_success": bool(ok),
        "error": error,
        "path_length_chars": len(str(dst.resolve())),
        "encoded_length": len(encoded),
        "length_field": length_before,
        "name_bytes_match": name_before == encoded,
        "buffer_hex": raw_before[:24].hex(),
        "actual_names": [ascii(x) for x in names],
    }

def main():
    base = Path(tempfile.mkdtemp(prefix="BLACK_FIXED_PATH_"))
    print("FIXED_BASE:", base)
    print("FIXED_PATH_RENAME PROBE")

    passed = 0
    failed = 0

    try:
        for i in range(30):
            result = run_one(base, i)
            if result["valid"]:
                passed += 1
            else:
                failed += 1
                print("\nFAIL:", i, result)

        print("\nSUMMARY")
        print("PASSED:", passed)
        print("FAILED:", failed)
        print("TOTAL:", passed + failed)
        print("PRODUCTION_SOURCE_MODIFIED: NO")
        print("REAL_PROJECT_MODIFIED: NO")
        print("TEMP_ONLY: YES")
    finally:
        shutil.rmtree(base, ignore_errors=True)

if __name__ == "__main__":
    main()
