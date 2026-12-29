import ctypes
from ctypes import wintypes
from pathlib import Path

root = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\CreateFileSecurityDescriptorExperiment")
src = root / "source_inherited_acl.tmp"
dst = root / "created_with_source_sd.tmp"

advapi = ctypes.WinDLL("advapi32", use_last_error=True)
kernel = ctypes.WinDLL("kernel32", use_last_error=True)

class ACL_SIZE_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("AceCount", wintypes.DWORD),
        ("AclBytesInUse", wintypes.DWORD),
        ("AclBytesFree", wintypes.DWORD),
    ]

GetNamedSecurityInfoW = advapi.GetNamedSecurityInfoW
GetNamedSecurityInfoW.restype = wintypes.DWORD
GetNamedSecurityInfoW.argtypes = [
    wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)
]

GetSecurityDescriptorControl = advapi.GetSecurityDescriptorControl
GetSecurityDescriptorControl.restype = wintypes.BOOL
GetSecurityDescriptorControl.argtypes = [
    ctypes.c_void_p, ctypes.POINTER(wintypes.WORD),
    ctypes.POINTER(wintypes.DWORD)
]

GetSecurityDescriptorOwner = advapi.GetSecurityDescriptorOwner
GetSecurityDescriptorOwner.restype = wintypes.BOOL
GetSecurityDescriptorOwner.argtypes = [
    ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(wintypes.BOOL)
]

GetSecurityDescriptorGroup = advapi.GetSecurityDescriptorGroup
GetSecurityDescriptorGroup.restype = wintypes.BOOL
GetSecurityDescriptorGroup.argtypes = [
    ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(wintypes.BOOL)
]

GetSecurityDescriptorDacl = advapi.GetSecurityDescriptorDacl
GetSecurityDescriptorDacl.restype = wintypes.BOOL
GetSecurityDescriptorDacl.argtypes = [
    ctypes.c_void_p, ctypes.POINTER(wintypes.BOOL),
    ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.BOOL)
]

GetLengthSid = advapi.GetLengthSid
GetLengthSid.restype = wintypes.DWORD
GetLengthSid.argtypes = [ctypes.c_void_p]

GetAclInformation = advapi.GetAclInformation
GetAclInformation.restype = wintypes.BOOL
GetAclInformation.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_int
]

GetAce = advapi.GetAce
GetAce.restype = wintypes.BOOL
GetAce.argtypes = [
    ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)
]

LocalFree = kernel.LocalFree
LocalFree.restype = ctypes.c_void_p
LocalFree.argtypes = [ctypes.c_void_p]

def check(ok, label):
    if not ok:
        err = ctypes.get_last_error()
        raise OSError(err, f"{label}: {ctypes.FormatError(err)}")

def get_sd(path):
    sd = ctypes.c_void_p()
    rc = GetNamedSecurityInfoW(
        str(path), 1, 0x7,
        None, None, None, None, ctypes.byref(sd)
    )
    if rc:
        raise OSError(rc, f"GetNamedSecurityInfoW: {ctypes.FormatError(rc)}")
    return sd

def sid_bytes(ptr):
    if not ptr:
        return None
    length = GetLengthSid(ptr)
    return ctypes.string_at(ptr, length)

def inspect(path):
    sd = get_sd(path)
    try:
        control = wintypes.WORD()
        revision = wintypes.DWORD()
        check(GetSecurityDescriptorControl(sd, ctypes.byref(control), ctypes.byref(revision)), "GetSecurityDescriptorControl")

        owner = ctypes.c_void_p()
        owner_defaulted = wintypes.BOOL()
        check(GetSecurityDescriptorOwner(sd, ctypes.byref(owner), ctypes.byref(owner_defaulted)), "GetSecurityDescriptorOwner")

        group = ctypes.c_void_p()
        group_defaulted = wintypes.BOOL()
        check(GetSecurityDescriptorGroup(sd, ctypes.byref(group), ctypes.byref(group_defaulted)), "GetSecurityDescriptorGroup")

        present = wintypes.BOOL()
        dacl = ctypes.c_void_p()
        dacl_defaulted = wintypes.BOOL()
        check(GetSecurityDescriptorDacl(sd, ctypes.byref(present), ctypes.byref(dacl), ctypes.byref(dacl_defaulted)), "GetSecurityDescriptorDacl")

        ace_list = []
        acl_bytes = None
        acl_revision = None

        if present.value and dacl.value:
            info = ACL_SIZE_INFORMATION()
            check(GetAclInformation(dacl, ctypes.byref(info), ctypes.sizeof(info), 2), "GetAclInformation")

            acl_header = ctypes.string_at(dacl, 8)
            acl_revision = acl_header[0]
            acl_bytes = ctypes.string_at(dacl, info.AclBytesInUse)

            for i in range(info.AceCount):
                ace_ptr = ctypes.c_void_p()
                check(GetAce(dacl, i, ctypes.byref(ace_ptr)), f"GetAce[{i}]")
                ace_header = ctypes.string_at(ace_ptr, 4)
                ace_size = int.from_bytes(ace_header[2:4], "little")
                ace_list.append(ctypes.string_at(ace_ptr, ace_size))

        return {
            "control": control.value,
            "owner": sid_bytes(owner),
            "group": sid_bytes(group),
            "owner_defaulted": bool(owner_defaulted.value),
            "group_defaulted": bool(group_defaulted.value),
            "dacl_present": bool(present.value),
            "dacl_defaulted": bool(dacl_defaulted.value),
            "acl_revision": acl_revision,
            "ace_list": ace_list,
            "acl_bytes": acl_bytes,
        }
    finally:
        LocalFree(sd)

a = inspect(src)
b = inspect(dst)

print("SOURCE CONTROL:", hex(a["control"]))
print("DESTINATION CONTROL:", hex(b["control"]))
print("SOURCE AI:", bool(a["control"] & 0x0400))
print("DESTINATION AI:", bool(b["control"] & 0x0400))
print("SOURCE P:", bool(a["control"] & 0x1000))
print("DESTINATION P:", bool(b["control"] & 0x1000))
print("OWNER EXACT MATCH:", a["owner"] == b["owner"])
print("GROUP EXACT MATCH:", a["group"] == b["group"])
print("OWNER DEFAULTED MATCH:", a["owner_defaulted"] == b["owner_defaulted"])
print("GROUP DEFAULTED MATCH:", a["group_defaulted"] == b["group_defaulted"])
print("DACL PRESENT MATCH:", a["dacl_present"] == b["dacl_present"])
print("DACL DEFAULTED MATCH:", a["dacl_defaulted"] == b["dacl_defaulted"])
print("ACL REVISION MATCH:", a["acl_revision"] == b["acl_revision"])
print("ACE COUNT SOURCE:", len(a["ace_list"]))
print("ACE COUNT DESTINATION:", len(b["ace_list"]))
print("ACE ORDER AND BYTES EXACT MATCH:", a["ace_list"] == b["ace_list"])
print("WHOLE ACL BYTES EXACT MATCH:", a["acl_bytes"] == b["acl_bytes"])

semantic_fields = [
    "owner", "group", "owner_defaulted", "group_defaulted",
    "dacl_present", "dacl_defaulted", "acl_revision", "ace_list"
]
semantic_match = all(a[k] == b[k] for k in semantic_fields)
print("ACL SEMANTIC STRUCTURE MATCH:", semantic_match)
print("AI FLAG ONLY DIFFERENCE:", semantic_match and ((a["control"] ^ b["control"]) == 0x0400))
