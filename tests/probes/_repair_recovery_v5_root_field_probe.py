import ctypes
import tempfile
import importlib.util
from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")
spec = importlib.util.spec_from_file_location("recovery_v3_root_probe", source)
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

def run_case(label, root_mode):
    with tempfile.TemporaryDirectory(prefix="BLACK_ROOT_FIELD_") as temp:
        root = Path(temp)
        src = root / "source.bin"
        dst = root / "target.bin"
        payload = ("ROOT_FIELD_" + label).encode("ascii")
        src.write_bytes(payload)

        encoded = str(dst.resolve()).encode("utf-16-le")
        offset = 20
        buf = ctypes.create_string_buffer(offset + len(encoded))

        if root_mode == "NONE":
            ctypes.c_void_p.from_buffer(buf, 8).value = None
        elif root_mode == "UINT64_ZERO":
            ctypes.c_uint64.from_buffer(buf, 8).value = 0

        ctypes.c_uint32.from_buffer(buf, 16).value = len(encoded)
        ctypes.memmove(ctypes.addressof(buf) + offset, encoded, len(encoded))

        print("\nCASE:", label)
        print("ROOT_MODE:", root_mode)
        print("ROOT_BYTES:", bytes(buf[8:16]).hex())
        print("LENGTH_FIELD:", ctypes.c_uint32.from_buffer(buf, 16).value)
        print("BUFFER_SIZE:", len(buf))
        print("EXPECTED_PATH:", str(dst))
        print("BUFFER_PATH:", bytes(buf[20:20+len(encoded)]).decode("utf-16-le"))

        h = K.CreateFileW(
            str(src), v3.GENERIC_READ | v3.DELETE, v3.SHARE_ALL,
            None, v3.OPEN_EXISTING, v3.FILE_FLAG_OPEN_REPARSE_POINT, None
        )

        if h is None or h == INVALID:
            raise ctypes.WinError(ctypes.get_last_error())

        try:
            actual = v3.read_handle(h)
            if actual != v3.sha(payload):
                raise RuntimeError("SOURCE_HASH_MISMATCH")

            ctypes.set_last_error(0)
            ok = K.SetFileInformationByHandle(h, 3, buf, len(buf))
            error = 0 if ok else ctypes.get_last_error()
            print("API_SUCCESS:", bool(ok))
            print("WIN32_ERROR:", error)
        finally:
            K.CloseHandle(h)

        names = sorted(p.name for p in root.iterdir())
        print("ACTUAL_NAMES:", [ascii(x) for x in names])
        print("EXPECTED_TARGET_EXISTS:", dst.exists())
        print("SOURCE_EXISTS:", src.exists())
        print("CONTENT_VALID:", dst.exists() and dst.read_bytes() == payload)

        return (
            names == ["target.bin"]
            and dst.exists()
            and not src.exists()
            and dst.read_bytes() == payload
        )

def main():
    print("V5 ROOTDIRECTORY FIELD ISOLATION")
    cases = [
        ("A_ZERO_INITIALIZED", "OMIT"),
        ("B_C_VOID_P_NONE", "NONE"),
        ("C_C_UINT64_ZERO", "UINT64_ZERO"),
    ]

    results = {}
    for label, mode in cases:
        results[label] = run_case(label, mode)

    print("\nSUMMARY")
    for label, result in results.items():
        print(label + ":", "PASS" if result else "FAIL")

    print("PRODUCTION_SOURCE_MODIFIED: NO")
    print("REAL_PROJECT_MODIFIED: NO")
    print("TEMP_ONLY: YES")

    if all(results.values()):
        print("ROOT_FIELD_PROBE: ALL_PASS")
    else:
        print("ROOT_FIELD_PROBE: DIFFERENCE_DETECTED")

if __name__ == "__main__":
    main()
