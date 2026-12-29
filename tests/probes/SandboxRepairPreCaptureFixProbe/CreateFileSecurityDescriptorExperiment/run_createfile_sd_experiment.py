import ctypes
from ctypes import wintypes
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\CreateFileSecurityDescriptorExperiment")
ROOT.mkdir(parents=True, exist_ok=True)

src = ROOT / "source_inherited_acl.tmp"
dst = ROOT / "created_with_source_sd.tmp"

for p in (src, dst):
    try:
        p.unlink()
    except FileNotFoundError:
        pass

src.write_bytes(b"source")

advapi = ctypes.WinDLL("advapi32", use_last_error=True)
kernel = ctypes.WinDLL("kernel32", use_last_error=True)

GetNamedSecurityInfoW = advapi.GetNamedSecurityInfoW
GetNamedSecurityInfoW.restype = wintypes.DWORD
GetNamedSecurityInfoW.argtypes = [
    wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD,
    ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(ctypes.c_void_p)
]

GetSecurityDescriptorControl = advapi.GetSecurityDescriptorControl
GetSecurityDescriptorControl.restype = wintypes.BOOL
GetSecurityDescriptorControl.argtypes = [
    ctypes.c_void_p, ctypes.POINTER(wintypes.WORD),
    ctypes.POINTER(wintypes.DWORD)
]

ConvertSecurityDescriptorToStringSecurityDescriptorW = advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW
ConvertSecurityDescriptorToStringSecurityDescriptorW.restype = wintypes.BOOL
ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [
    ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
    ctypes.POINTER(wintypes.LPWSTR), ctypes.POINTER(wintypes.DWORD)
]

LocalFree = kernel.LocalFree
LocalFree.restype = ctypes.c_void_p
LocalFree.argtypes = [ctypes.c_void_p]

class SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("nLength", wintypes.DWORD),
        ("lpSecurityDescriptor", ctypes.c_void_p),
        ("bInheritHandle", wintypes.BOOL),
    ]

CreateFileW = kernel.CreateFileW
CreateFileW.restype = wintypes.HANDLE
CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
    ctypes.POINTER(SECURITY_ATTRIBUTES), wintypes.DWORD,
    wintypes.DWORD, wintypes.HANDLE
]

CloseHandle = kernel.CloseHandle
CloseHandle.restype = wintypes.BOOL
CloseHandle.argtypes = [wintypes.HANDLE]

OWNER_SECURITY_INFORMATION = 0x1
GROUP_SECURITY_INFORMATION = 0x2
DACL_SECURITY_INFORMATION = 0x4
SE_FILE_OBJECT = 1
SDDL_REVISION_1 = 1
OWNER_GROUP_DACL = OWNER_SECURITY_INFORMATION | GROUP_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION

def winerr(code, where):
    if code:
        raise OSError(code, f"{where}: {ctypes.FormatError(code)}")

def get_sd(path):
    sd = ctypes.c_void_p()
    owner = ctypes.c_void_p()
    group = ctypes.c_void_p()
    dacl = ctypes.c_void_p()
    rc = GetNamedSecurityInfoW(
        str(path), SE_FILE_OBJECT, OWNER_GROUP_DACL,
        ctypes.byref(owner), ctypes.byref(group), ctypes.byref(dacl),
        None, ctypes.byref(sd)
    )
    winerr(rc, "GetNamedSecurityInfoW")
    return sd

def describe(sd):
    control = wintypes.WORD()
    revision = wintypes.DWORD()
    if not GetSecurityDescriptorControl(sd, ctypes.byref(control), ctypes.byref(revision)):
        winerr(ctypes.get_last_error(), "GetSecurityDescriptorControl")

    sddl = wintypes.LPWSTR()
    sddl_len = wintypes.DWORD()
    if not ConvertSecurityDescriptorToStringSecurityDescriptorW(
        sd, SDDL_REVISION_1, OWNER_GROUP_DACL,
        ctypes.byref(sddl), ctypes.byref(sddl_len)
    ):
        winerr(ctypes.get_last_error(), "ConvertSecurityDescriptorToStringSecurityDescriptorW")

    try:
        value = sddl.value
    finally:
        LocalFree(ctypes.cast(sddl, ctypes.c_void_p))

    return control.value, value

source_sd = get_sd(src)
try:
    source_control, source_sddl = describe(source_sd)
    print("SOURCE CONTROL:", hex(source_control))
    print("SOURCE SDDL:", source_sddl)

    sa = SECURITY_ATTRIBUTES(
        ctypes.sizeof(SECURITY_ATTRIBUTES),
        source_sd,
        False
    )

    handle = CreateFileW(
        str(dst),
        0x40000000,       # GENERIC_WRITE
        0x7,              # SHARE_READ | SHARE_WRITE | SHARE_DELETE
        ctypes.byref(sa),
        1,                # CREATE_NEW
        0x80,             # FILE_ATTRIBUTE_NORMAL
        None
    )

    invalid = ctypes.c_void_p(-1).value
    if handle == invalid:
        winerr(ctypes.get_last_error(), "CreateFileW")

    if not CloseHandle(handle):
        winerr(ctypes.get_last_error(), "CloseHandle")

    destination_sd = get_sd(dst)
    try:
        destination_control, destination_sddl = describe(destination_sd)
        print("DESTINATION CONTROL:", hex(destination_control))
        print("DESTINATION SDDL:", destination_sddl)
        print("CONTROL EXACT MATCH:", source_control == destination_control)
        print("SDDL EXACT MATCH:", source_sddl == destination_sddl)
    finally:
        LocalFree(destination_sd)
finally:
    LocalFree(source_sd)
