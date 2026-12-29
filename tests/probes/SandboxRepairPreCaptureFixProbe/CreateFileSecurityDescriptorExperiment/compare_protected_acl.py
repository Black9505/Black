import ctypes
import subprocess
from ctypes import wintypes
from pathlib import Path

root = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\CreateFileSecurityDescriptorExperiment")
src = root / "source_protected_acl.tmp"
dst = root / "created_protected_sd.tmp"

for p in (src, dst):
    try:
        p.unlink()
    except FileNotFoundError:
        pass

src.write_bytes(b"protected source")

result = subprocess.run(
    ["icacls.exe", str(src), "/inheritance:d"],
    capture_output=True, text=True
)
print("ICACLS EXIT:", result.returncode)
print("ICACLS OUTPUT:", (result.stdout + result.stderr).strip())
if result.returncode:
    raise RuntimeError("icacls failed")

advapi = ctypes.WinDLL("advapi32", use_last_error=True)
kernel = ctypes.WinDLL("kernel32", use_last_error=True)

class SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("nLength", wintypes.DWORD),
        ("lpSecurityDescriptor", ctypes.c_void_p),
        ("bInheritHandle", wintypes.BOOL),
    ]

class ACL_SIZE_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("AceCount", wintypes.DWORD),
        ("AclBytesInUse", wintypes.DWORD),
        ("AclBytesFree", wintypes.DWORD),
    ]

def bind(dll, name, restype, argtypes):
    fn = getattr(dll, name)
    fn.restype = restype
    fn.argtypes = argtypes
    return fn

GetNamedSecurityInfoW = bind(
    advapi, "GetNamedSecurityInfoW", wintypes.DWORD,
    [wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD,
     ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
     ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
)
GetSecurityDescriptorControl = bind(
    advapi, "GetSecurityDescriptorControl", wintypes.BOOL,
    [ctypes.c_void_p, ctypes.POINTER(wintypes.WORD), ctypes.POINTER(wintypes.DWORD)]
)
GetSecurityDescriptorOwner = bind(
    advapi, "GetSecurityDescriptorOwner", wintypes.BOOL,
    [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.BOOL)]
)
GetSecurityDescriptorGroup = bind(
    advapi, "GetSecurityDescriptorGroup", wintypes.BOOL,
    [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.BOOL)]
)
GetSecurityDescriptorDacl = bind(
    advapi, "GetSecurityDescriptorDacl", wintypes.BOOL,
    [ctypes.c_void_p, ctypes.POINTER(wintypes.BOOL),
     ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.BOOL)]
)
GetLengthSid = bind(advapi, "GetLengthSid", wintypes.DWORD, [ctypes.c_void_p])
GetAclInformation = bind(
    advapi, "GetAclInformation", wintypes.BOOL,
    [ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_int]
)
GetAce = bind(
    advapi, "GetAce", wintypes.BOOL,
    [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)]
)
CreateFileW = bind(
    kernel, "CreateFileW", wintypes.HANDLE,
    [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
     ctypes.POINTER(SECURITY_ATTRIBUTES), wintypes.DWORD,
     wintypes.DWORD, wintypes.HANDLE]
)
CloseHandle = bind(kernel, "CloseHandle", wintypes.BOOL, [wintypes.HANDLE])
LocalFree = bind(kernel, "LocalFree", ctypes.c_void_p, [ctypes.c_void_p])

def check(ok, label):
    if not ok:
        err = ctypes.get_last_error()
        raise OSError(err, f"{label}: {ctypes.FormatError(err)}")

def get_sd(path):
    sd = ctypes.c_void_p()
    rc = GetNamedSecurityInfoW(str(path), 1, 0x7, None, None, None, None, ctypes.byref(sd))
    if rc:
        raise OSError(rc, f"GetNamedSecurityInfoW: {ctypes.FormatError(rc)}")
    return sd

def sid_bytes(ptr):
    return ctypes.string_at(ptr, GetLengthSid(ptr)) if ptr else None

def inspect(path):
    sd = get_sd(path)
    try:
        control = wintypes.WORD()
        revision = wintypes.DWORD()
        check(GetSecurityDescriptorControl(sd, ctypes.byref(control), ctypes.byref(revision)), "GetSecurityDescriptorControl")

        owner, group = ctypes.c_void_p(), ctypes.c_void_p()
        owner_def, group_def = wintypes.BOOL(), wintypes.BOOL()
        check(GetSecurityDescriptorOwner(sd, ctypes.byref(owner), ctypes.byref(owner_def)), "GetSecurityDescriptorOwner")
        check(GetSecurityDescriptorGroup(sd, ctypes.byref(group), ctypes.byref(group_def)), "GetSecurityDescriptorGroup")

        present, dacl, dacl_def = wintypes.BOOL(), ctypes.c_void_p(), wintypes.BOOL()
        check(GetSecurityDescriptorDacl(sd, ctypes.byref(present), ctypes.byref(dacl), ctypes.byref(dacl_def)), "GetSecurityDescriptorDacl")

        aces = []
        if present.value and dacl.value:
            info = ACL_SIZE_INFORMATION()
            check(GetAclInformation(dacl, ctypes.byref(info), ctypes.sizeof(info), 2), "GetAclInformation")
            for i in range(info.AceCount):
                ptr = ctypes.c_void_p()
                check(GetAce(dacl, i, ctypes.byref(ptr)), f"GetAce[{i}]")
                header = ctypes.string_at(ptr, 4)
                aces.append(ctypes.string_at(ptr, int.from_bytes(header[2:4], "little")))

        return {
            "control": control.value,
            "owner": sid_bytes(owner),
            "group": sid_bytes(group),
            "owner_defaulted": bool(owner_def.value),
            "group_defaulted": bool(group_def.value),
            "dacl_present": bool(present.value),
            "dacl_defaulted": bool(dacl_def.value),
            "aces": aces,
        }
    finally:
        LocalFree(sd)

source_sd = get_sd(src)
try:
    sa = SECURITY_ATTRIBUTES(ctypes.sizeof(SECURITY_ATTRIBUTES), source_sd, False)
    handle = CreateFileW(str(dst), 0x40000000, 0x7, ctypes.byref(sa), 1, 0x80, None)
    if handle == ctypes.c_void_p(-1).value:
        err = ctypes.get_last_error()
        raise OSError(err, f"CreateFileW: {ctypes.FormatError(err)}")
    if not CloseHandle(handle):
        err = ctypes.get_last_error()
        raise OSError(err, f"CloseHandle: {ctypes.FormatError(err)}")
finally:
    LocalFree(source_sd)

a, b = inspect(src), inspect(dst)

print("SOURCE CONTROL:", hex(a["control"]))
print("DESTINATION CONTROL:", hex(b["control"]))
print("SOURCE P:", bool(a["control"] & 0x1000))
print("DESTINATION P:", bool(b["control"] & 0x1000))
print("SOURCE AI:", bool(a["control"] & 0x0400))
print("DESTINATION AI:", bool(b["control"] & 0x0400))
print("OWNER MATCH:", a["owner"] == b["owner"])
print("GROUP MATCH:", a["group"] == b["group"])
print("OWNER DEFAULTED MATCH:", a["owner_defaulted"] == b["owner_defaulted"])
print("GROUP DEFAULTED MATCH:", a["group_defaulted"] == b["group_defaulted"])
print("DACL PRESENT MATCH:", a["dacl_present"] == b["dacl_present"])
print("DACL DEFAULTED MATCH:", a["dacl_defaulted"] == b["dacl_defaulted"])
print("ACE COUNT SOURCE:", len(a["aces"]))
print("ACE COUNT DESTINATION:", len(b["aces"]))
print("ACE ORDER AND BYTES EXACT MATCH:", a["aces"] == b["aces"])

fields = ["owner", "group", "owner_defaulted", "group_defaulted",
          "dacl_present", "dacl_defaulted", "aces"]
semantic_match = all(a[k] == b[k] for k in fields)
print("ACL SEMANTIC STRUCTURE MATCH:", semantic_match)
print("P FLAG PRESERVED:", bool(a["control"] & 0x1000) == bool(b["control"] & 0x1000))
