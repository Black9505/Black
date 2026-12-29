import ctypes
import tempfile
import importlib.util
from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")
spec = importlib.util.spec_from_file_location("recovery_v3_pointer_probe", source)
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

def run_one(mode, index):
    with tempfile.TemporaryDirectory(prefix="BLACK_POINTER_ARG_") as temp:
        root = Path(temp)
        src = root / "source.bin"
        dst = root / "target.bin"
        payload = f"POINTER_{mode}_{index}".encode("ascii")
        src.write_bytes(payload)

        encoded = str(dst.resolve()).encode("utf-16-le")
        size = 20 + len(encoded)

        buf = ctypes.create_string_buffer(size)
        address = ctypes.addressof(buf)

        if mode.startswith("BUF_"):
            ctypes.memset(buf, 0, size)
        else:
            ctypes.memset(address, 0, size)

        ctypes.c_uint32.from_buffer(buf, 16).value = len(encoded)
        ctypes.memmove(address + 20, encoded, len(encoded))

        api_buffer = buf if mode.endswith("_BUF") else address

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
            ok = K.SetFileInformationByHandle(h, 3, api_buffer, size)
            error = 0 if ok else ctypes.get_last_error()
        finally:
            K.CloseHandle(h)

        names = sorted(p.name for p in root.iterdir())
        valid = (
            ok
            and names == ["target.bin"]
            and dst.exists()
            and not src.exists()
            and dst.read_bytes() == payload
        )

        return valid, error, [ascii(x) for x in names]

def main():
    print("V5 POINTER ARGUMENT AND MEMSET PROBE")
    modes = (
        "BUF_MEMSET_BUF",
        "BUF_MEMSET_ADDR",
        "ADDR_MEMSET_BUF",
        "ADDR_MEMSET_ADDR",
    )

    totals = {}

    for mode in modes:
        results = [run_one(mode, i) for i in range(10)]
        passed = sum(1 for item in results if item[0])
        totals[mode] = passed

        print("\nMODE:", mode)
        print("PASSED:", passed, "/ 10")
        print("FAILED:", 10 - passed)

        for index, item in enumerate(results):
            if not item[0]:
                print("FAIL_DETAIL:", index, {
                    "win32_error": item[1],
                    "names": item[2],
                })

    print("\nSUMMARY:", totals)
    print("PRODUCTION_SOURCE_MODIFIED: NO")
    print("REAL_PROJECT_MODIFIED: NO")
    print("TEMP_ONLY: YES")

if __name__ == "__main__":
    main()
