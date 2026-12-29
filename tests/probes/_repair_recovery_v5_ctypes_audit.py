import ctypes
import inspect
import importlib.util
from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")
spec = importlib.util.spec_from_file_location("recovery_v3_audit", source)
v3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v3)

print("V5 CTYPES API AUDIT")
print("PYTHON_BITS:", ctypes.sizeof(ctypes.c_void_p) * 8)
print("SIZEOF_VOID_P:", ctypes.sizeof(ctypes.c_void_p))
print("SIZEOF_HANDLE_TYPE:", ctypes.sizeof(ctypes.c_void_p))
print("SIZEOF_C_LONG:", ctypes.sizeof(ctypes.c_long))
print("SIZEOF_C_UINT32:", ctypes.sizeof(ctypes.c_uint32))
print("KERNEL32_OBJECT:", repr(v3.K))

for name in (
    "CreateFileW",
    "SetFileInformationByHandle",
    "CloseHandle",
    "ReadFile",
    "GetFileSizeEx",
    "SetFilePointerEx",
):
    fn = getattr(v3.K, name, None)
    print("\nAPI:", name)
    print("FUNCTION:", repr(fn))
    if fn is not None:
        print("ARGTYPES:", repr(getattr(fn, "argtypes", None)))
        print("RESTYPE:", repr(getattr(fn, "restype", None)))

print("\nRENAME CONSTANTS")
for name in (
    "FILE_RENAME_INFO_CLASS",
    "GENERIC_READ",
    "DELETE",
    "SHARE_ALL",
    "OPEN_EXISTING",
    "FILE_FLAG_OPEN_REPARSE_POINT",
):
    print(name, "=", repr(getattr(v3, name, "<MISSING>")))

print("\nORIGINAL rename_by_handle_no_replace SOURCE")
print(inspect.getsource(v3.rename_by_handle_no_replace))

print("\nORIGINAL read_handle SOURCE")
print(inspect.getsource(v3.read_handle))

print("\nAUDIT_COMPLETE")
