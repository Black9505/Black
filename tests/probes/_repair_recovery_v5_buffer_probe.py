import ctypes
import tempfile
import importlib.util
from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")
spec = importlib.util.spec_from_file_location("recovery_v3", source)
v3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v3)

class FILE_RENAME_INFO_X64(ctypes.Structure):
    _fields_ = [
        ("Flags", ctypes.c_uint32),
        ("RootDirectory", ctypes.c_void_p),
        ("FileNameLength", ctypes.c_uint32),
        ("FileName", ctypes.c_uint16 * 1),
    ]

def ptr_value(value):
    if value is None:
        return None
    if isinstance(value, int):
        return value
    return value.value

def probe(label, extra_size):
    print("\n---", label, "---")

    with tempfile.TemporaryDirectory(prefix="BLACK_RENAME_BUFFER_") as temp:
        root = Path(temp)
        src = root / "source.bin"
        dst = root / "target.bin"

        payload = ("DATA_" + label).encode("ascii")
        src.write_bytes(payload)

        encoded = str(dst.resolve()).encode("utf-16-le")
        base_size = 20 + len(encoded)
        buffer_size = base_size + extra_size

        buf = ctypes.create_string_buffer(buffer_size)

        ctypes.c_uint32.from_buffer(buf, 16).value = len(encoded)
        ctypes.memmove(
            ctypes.addressof(buf) + 20,
            encoded,
            len(encoded)
        )

        decoded = bytes(buf[20:20 + len(encoded)]).decode("utf-16-le")

        print("DESTINATION_EXPECTED:", str(dst))
        print("DESTINATION_BUFFER:", decoded)
        print("ENCODED_NAME_BYTES:", len(encoded))
        print("BUFFER_SIZE:", len(buf))
        print("BUFFER_HEX_TAIL:", bytes(buf)[-12:].hex())

        h = v3.K.CreateFileW(
            str(src),
            v3.GENERIC_READ | v3.DELETE,
            v3.SHARE_ALL,
            None,
            v3.OPEN_EXISTING,
            v3.FILE_FLAG_OPEN_REPARSE_POINT,
            None
        )

        hv = ptr_value(h)
        invalid = ctypes.c_void_p(-1).value

        if hv is None or hv == invalid:
            raise ctypes.WinError(ctypes.get_last_error())

        try:
            actual = v3.read_handle(h)
            expected_hash = v3.sha(payload)

            print("SOURCE_HASH_VALID:", actual == expected_hash)
            assert actual == expected_hash

            ctypes.set_last_error(0)
            ok = v3.K.SetFileInformationByHandle(
                h,
                3,
                buf,
                len(buf)
            )

            error = 0 if ok else ctypes.get_last_error()
            print("API_SUCCESS:", bool(ok))
            print("WIN32_ERROR:", error)
        finally:
            v3.K.CloseHandle(h)

        print("EXPECTED_TARGET_EXISTS:", dst.exists())
        print("SOURCE_STILL_EXISTS:", src.exists())

        for item in sorted(root.iterdir(), key=lambda p: repr(p.name)):
            print("ACTUAL_NAME_REPR:", repr(item.name))
            print("ACTUAL_NAME_ESCAPE:", item.name.encode("unicode_escape"))
            print("ACTUAL_SIZE:", item.stat().st_size)

        return bool(dst.exists())

def main():
    print("RENAME BUFFER DIAGNOSTIC")
    print("PYTHON_POINTER_BITS:", ctypes.sizeof(ctypes.c_void_p) * 8)

    print("SETFILE_ARGTYPES_BEFORE:",
          getattr(v3.K.SetFileInformationByHandle, "argtypes", None))
    print("SETFILE_RESTYPE_BEFORE:",
          getattr(v3.K.SetFileInformationByHandle, "restype", None))

    print("STRUCT_SIZE:", ctypes.sizeof(FILE_RENAME_INFO_X64))
    print("OFFSET_FLAGS:", FILE_RENAME_INFO_X64.Flags.offset)
    print("OFFSET_ROOT:", FILE_RENAME_INFO_X64.RootDirectory.offset)
    print("OFFSET_LENGTH:", FILE_RENAME_INFO_X64.FileNameLength.offset)
    print("OFFSET_FILENAME:", FILE_RENAME_INFO_X64.FileName.offset)

    # Явно задаём Win32-прототипы только в этом диагностическом процессе.
    v3.K.SetFileInformationByHandle.argtypes = [
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_uint32
    ]
    v3.K.SetFileInformationByHandle.restype = ctypes.c_int

    v3.K.CreateFileW.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p
    ]
    v3.K.CreateFileW.restype = ctypes.c_void_p

    v3.K.CloseHandle.argtypes = [ctypes.c_void_p]
    v3.K.CloseHandle.restype = ctypes.c_int

    tests = [
        ("A_MINIMAL", 0),
        ("B_NULL_TERMINATOR", 2),
        ("C_STRUCT_PADDING", 4),
        ("D_PADDING_AND_NULL", 6),
    ]

    results = {}

    for name, extra in tests:
        results[name] = probe(name, extra)

    print("\n=== BUFFER PROBE SUMMARY ===")
    for name, result in results.items():
        print(name + "_EXPECTED_PATH_CREATED:", result)

    print("PRODUCTION_SOURCE_MODIFIED: NO")
    print("REAL_PROJECT_MODIFIED: NO")
    print("BUFFER_PROBE_FINISHED")

if __name__ == "__main__":
    main()
