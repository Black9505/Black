import ctypes
import tempfile
import importlib.util
import shutil
from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")
spec = importlib.util.spec_from_file_location("recovery_v3_path_length", source)
v3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v3)

K = v3.K
INVALID = ctypes.c_void_p(-1).value

def run_case(base, index, depth):
    case = base / f"c{index:02d}"
    case.mkdir()

    for n in range(depth):
        case = case / ("d" * 8)
        case.mkdir()

    src = case / "source.bin"
    dst = case / "target.bin"
    payload = b"PATH_LENGTH_PROBE"
    src.write_bytes(payload)

    destination = str(dst.resolve())
    encoded = destination.encode("utf-16-le")
    size = 20 + len(encoded)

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
        assert v3.read_handle(h) == v3.sha(payload)
        ctypes.set_last_error(0)
        ok = K.SetFileInformationByHandle(h, 3, buf, size)
        error = 0 if ok else ctypes.get_last_error()
    finally:
        K.CloseHandle(h)

    names = sorted(p.name for p in case.iterdir())
    valid = (
        bool(ok)
        and names == ["target.bin"]
        and dst.exists()
        and not src.exists()
        and dst.read_bytes() == payload
        and v3.sha(dst.read_bytes()) == v3.sha(payload)
    )

    return {
        "valid": valid,
        "api": bool(ok),
        "error": error,
        "chars": len(destination),
        "bytes": len(encoded),
        "names": [ascii(x) for x in names]
    }

def main():
    base = Path(tempfile.mkdtemp(prefix="BLACK_PATH_LENGTH_"))
    print("PATH_LENGTH_PROBE")
    print("TEMP_BASE:", base)

    try:
        for i, depth in enumerate(range(0, 9)):
            result = run_case(base, i, depth)
            print(
                f"DEPTH={depth}",
                f"CHARS={result['chars']}",
                f"UTF16_BYTES={result['bytes']}",
                f"API={result['api']}",
                f"ERROR={result['error']}",
                f"EXACT_RESULT={result['valid']}",
                f"NAMES={result['names']}"
            )

        print("PRODUCTION_SOURCE_MODIFIED: NO")
        print("REAL_PROJECT_MODIFIED: NO")
        print("TEMP_ONLY: YES")
    finally:
        shutil.rmtree(base, ignore_errors=True)

if __name__ == "__main__":
    main()
