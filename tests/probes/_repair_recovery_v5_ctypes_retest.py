import ctypes
import tempfile
import importlib.util
from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")
spec = importlib.util.spec_from_file_location("recovery_v3_retest", source)
v3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v3)

def main():
    print("V5 CTYPES PROTOTYPE RETEST")
    print("MODE: ORIGINAL_V3_FUNCTION_WITH_EXPLICIT_PROTOTYPES")

    # Только в этом тестовом Python-процессе.
    # Файлы проекта и production-код не меняются.
    v3.K.SetFileInformationByHandle.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
    ]
    v3.K.SetFileInformationByHandle.restype = ctypes.c_int

    v3.K.CreateFileW.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
    ]
    v3.K.CreateFileW.restype = ctypes.c_void_p

    v3.K.CloseHandle.argtypes = [ctypes.c_void_p]
    v3.K.CloseHandle.restype = ctypes.c_int

    print("SETFILE_ARGTYPES:", repr(v3.K.SetFileInformationByHandle.argtypes))
    print("SETFILE_RESTYPE:", repr(v3.K.SetFileInformationByHandle.restype))

    passed = 0
    failed = []

    with tempfile.TemporaryDirectory(prefix="BLACK_RENAME_PROTO_") as temp:
        root = Path(temp)

        for i in range(10):
            case = root / ("case_%02d" % i)
            case.mkdir()

            src = case / "source.bin"
            dst = case / "target.bin"
            payload = ("PROTO_TEST_%02d" % i).encode("ascii")
            src.write_bytes(payload)

            try:
                v3.rename_by_handle_no_replace(
                    src, dst, v3.sha(payload)
                )

                entries = sorted(p.name for p in case.iterdir())
                valid = (
                    entries == ["target.bin"]
                    and dst.exists()
                    and not src.exists()
                    and dst.read_bytes() == payload
                )

                if valid:
                    passed += 1
                else:
                    failed.append({
                        "iteration": i,
                        "entries_ascii": [
                            ascii(name) for name in entries
                        ],
                        "target_exists": dst.exists(),
                        "source_exists": src.exists(),
                    })

            except Exception as exc:
                failed.append({
                    "iteration": i,
                    "exception": repr(exc),
                    "entries_ascii": [
                        ascii(p.name) for p in case.iterdir()
                    ],
                })

    print("PASSED:", passed)
    print("FAILED:", len(failed))

    for item in failed:
        print("FAIL_DETAIL:", item)

    print("PRODUCTION_SOURCE_MODIFIED: NO")
    print("REAL_PROJECT_MODIFIED: NO")
    print("TEMP_ONLY: YES")

    if failed:
        print("CTYPES_RETEST_RESULT: FAIL")
        raise SystemExit(1)

    print("CTYPES_RETEST_RESULT: PASS")

if __name__ == "__main__":
    main()
