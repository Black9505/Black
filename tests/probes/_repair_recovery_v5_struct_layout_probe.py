import ctypes
import tempfile
import shutil
from pathlib import Path

class FILE_RENAME_INFO(ctypes.Structure):
    _fields_ = [
        ("ReplaceIfExists", ctypes.c_ubyte),
        ("RootDirectory", ctypes.c_void_p),
        ("FileNameLength", ctypes.c_uint32),
        ("FileName", ctypes.c_wchar * 1),
    ]

K = ctypes.WinDLL("kernel32", use_last_error=True)

K.CreateFileW.argtypes = [
    ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
    ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p
]
K.CreateFileW.restype = ctypes.c_void_p

K.SetFileInformationByHandle.argtypes = [
    ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32
]
K.SetFileInformationByHandle.restype = ctypes.c_int

K.CloseHandle.argtypes = [ctypes.c_void_p]
K.CloseHandle.restype = ctypes.c_int

GENERIC_READ = 0x80000000
DELETE = 0x00010000
SHARE_ALL = 0x7
OPEN_EXISTING = 3
FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
INVALID = ctypes.c_void_p(-1).value

def run_one(base, index, mode):
    case = base / f"case_{index:03d}"
    case.mkdir()

    src = case / "source.bin"
    dst = case / "target.bin"
    payload = b"STRUCT_LAYOUT_TEST"
    src.write_bytes(payload)

    encoded = str(dst.resolve()).encode("utf-16-le")
    offset = FILE_RENAME_INFO.FileName.offset
    size = offset + len(encoded)

    raw = ctypes.create_string_buffer(size)
    info = ctypes.cast(raw, ctypes.POINTER(FILE_RENAME_INFO)).contents

    info.ReplaceIfExists = 0
    info.RootDirectory = None
    info.FileNameLength = len(encoded)

    ctypes.memmove(
        ctypes.addressof(raw) + offset,
        encoded,
        len(encoded)
    )

    h = K.CreateFileW(
        str(src), GENERIC_READ | DELETE, SHARE_ALL,
        None, OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT, None
    )

    if h is None or h == INVALID:
        raise ctypes.WinError(ctypes.get_last_error())

    try:
        ctypes.set_last_error(0)

        if mode == "BYREF":
            pointer = ctypes.byref(raw)
        else:
            pointer = ctypes.addressof(raw)

        ok = K.SetFileInformationByHandle(h, 3, pointer, size)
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

    return valid, error, [ascii(x) for x in names]

def main():
    print("FILE_RENAME_INFO STRUCTURE LAYOUT")
    print("POINTER_SIZE:", ctypes.sizeof(ctypes.c_void_p))
    print("STRUCT_SIZE:", ctypes.sizeof(FILE_RENAME_INFO))
    print("ReplaceIfExists offset:", FILE_RENAME_INFO.ReplaceIfExists.offset)
    print("RootDirectory offset:", FILE_RENAME_INFO.RootDirectory.offset)
    print("FileNameLength offset:", FILE_RENAME_INFO.FileNameLength.offset)
    print("FileName offset:", FILE_RENAME_INFO.FileName.offset)
    print("WCHAR_SIZE:", ctypes.sizeof(ctypes.c_wchar))

    base = Path(tempfile.mkdtemp(prefix="BLACK_STRUCT_LAYOUT_"))
    print("TEMP_BASE:", base)

    try:
        for mode in ("BYREF", "ADDRESS"):
            passed = 0
            failed = 0

            for i in range(10):
                valid, error, names = run_one(base, i + (0 if mode == "BYREF" else 100), mode)

                if valid:
                    passed += 1
                else:
                    failed += 1
                    print("FAIL:", mode, i, "ERROR:", error, "NAMES:", names)

            print("\nMODE:", mode)
            print("PASSED:", passed, "/ 10")
            print("FAILED:", failed)

        print("\nPRODUCTION_SOURCE_MODIFIED: NO")
        print("REAL_PROJECT_MODIFIED: NO")
        print("TEMP_ONLY: YES")
    finally:
        shutil.rmtree(base, ignore_errors=True)

if __name__ == "__main__":
    main()
