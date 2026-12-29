import ctypes
import tempfile
import importlib.util
from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")
spec = importlib.util.spec_from_file_location("recovery_v3_alignment_probe", source)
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
    with tempfile.TemporaryDirectory(prefix="BLACK_ALIGN_") as temp:
        root = Path(temp)
        src = root / "source.bin"
        dst = root / "target.bin"
        payload = f"ALIGN_{mode}_{index}".encode("ascii")
        src.write_bytes(payload)

        encoded = str(dst.resolve()).encode("utf-16-le")
        size = 20 + len(encoded)

        if mode == "STRING_BUFFER":
            buf = ctypes.create_string_buffer(size)
            address = ctypes.addressof(buf)
        elif mode == "UINT64_ALIGNED":
            words = (ctypes.c_uint64 * ((size + 7) // 8))()
            buf = words
            address = ctypes.addressof(buf)
        else:
            raise ValueError(mode)

        ctypes.memset(address, 0, size)
        ctypes.memmove(address + 16, len(encoded).to_bytes(4, "little"), 4)
        ctypes.memmove(address + 20, encoded, len(encoded))

        length_before = int.from_bytes(
            ctypes.string_at(address + 16, 4), "little"
        )
        name_before = ctypes.string_at(address + 20, length_before)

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
            ok = K.SetFileInformationByHandle(h, 3, address, size)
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

        return {
            "valid": valid,
            "error": error,
            "address_mod_8": address % 8,
            "buffer_size": size,
            "length_field": length_before,
            "name_bytes_match": name_before == encoded,
            "names": [ascii(x) for x in names],
        }

def main():
    print("V5 BUFFER ALIGNMENT PROBE")
    totals = {}

    for mode in ("STRING_BUFFER", "UINT64_ALIGNED"):
        results = [run_one(mode, i) for i in range(20)]
        passed = sum(1 for x in results if x["valid"])
        totals[mode] = passed

        print("\nMODE:", mode)
        print("PASSED:", passed, "/ 20")
        print("ADDRESS_MOD_8_VALUES:",
              sorted(set(x["address_mod_8"] for x in results)))
        print("BUFFER_SIZES:",
              sorted(set(x["buffer_size"] for x in results)))
        print("LENGTH_FIELDS:",
              sorted(set(x["length_field"] for x in results)))
        print("NAME_BYTES_MATCH_ALL:",
              all(x["name_bytes_match"] for x in results))

        for i, item in enumerate(results):
            if not item["valid"]:
                print("FAIL_DETAIL:", i, item)

    print("\nSUMMARY:", totals)
    print("PRODUCTION_SOURCE_MODIFIED: NO")
    print("REAL_PROJECT_MODIFIED: NO")
    print("TEMP_ONLY: YES")

if __name__ == "__main__":
    main()
