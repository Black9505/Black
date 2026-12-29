import ctypes
import tempfile
import importlib.util
from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")
spec = importlib.util.spec_from_file_location("recovery_v3_write_methods", source)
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
    with tempfile.TemporaryDirectory(prefix="BLACK_ROOT_WRITE_") as temp:
        root = Path(temp)
        src = root / "source.bin"
        dst = root / "target.bin"
        payload = f"{mode}_{index}".encode("ascii")
        src.write_bytes(payload)

        encoded = str(dst.resolve()).encode("utf-16-le")
        buf = ctypes.create_string_buffer(20 + len(encoded))

        # Все варианты начинают с одного нулевого буфера.
        if mode == "A_NO_ROOT_WRITE":
            pass
        elif mode == "B_MEMMOVE_ROOT_ZERO":
            ctypes.memmove(ctypes.addressof(buf) + 8, b"\x00" * 8, 8)
        elif mode == "C_MEMSET_ROOT_ZERO":
            ctypes.memset(ctypes.addressof(buf) + 8, 0, 8)
        elif mode == "D_MEMMOVE_FULL_HEADER":
            header = (
                b"\x00" * 8
                + len(encoded).to_bytes(4, "little")
            )
            ctypes.memmove(ctypes.addressof(buf), header, len(header))
        else:
            raise ValueError(mode)

        # Длина записывается одинаковым способом во всех случаях.
        ctypes.c_uint32.from_buffer(buf, 16).value = len(encoded)

        ctypes.memmove(
            ctypes.addressof(buf) + 20,
            encoded,
            len(encoded)
        )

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
            ok = K.SetFileInformationByHandle(h, 3, buf, len(buf))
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
    print("V5 ROOT FIELD WRITE METHODS")
    modes = [
        "A_NO_ROOT_WRITE",
        "B_MEMMOVE_ROOT_ZERO",
        "C_MEMSET_ROOT_ZERO",
        "D_MEMMOVE_FULL_HEADER",
    ]

    totals = {}

    for mode in modes:
        passed = 0
        errors = []

        for i in range(5):
            valid, error, names = run_one(mode, i)
            if valid:
                passed += 1
            else:
                errors.append({
                    "iteration": i,
                    "win32_error": error,
                    "names": names,
                })

        totals[mode] = passed
        print("\nMODE:", mode)
        print("PASSED:", passed)
        print("FAILED:", 5 - passed)
        for item in errors:
            print("FAIL_DETAIL:", item)

    print("\nSUMMARY")
    for mode, count in totals.items():
        print(mode, "=", count, "/ 5")

    print("PRODUCTION_SOURCE_MODIFIED: NO")
    print("REAL_PROJECT_MODIFIED: NO")
    print("TEMP_ONLY: YES")

    if all(value == 5 for value in totals.values()):
        print("ROOT_WRITE_METHODS_RESULT: ALL_PASS")
    else:
        print("ROOT_WRITE_METHODS_RESULT: DIFFERENCE_DETECTED")

if __name__ == "__main__":
    main()
