import ctypes
import sys
from ctypes import wintypes
from pathlib import Path

root = Path(sys.argv[1])
source = root / "source_mixed_acl.tmp"
destination = root / "destination_mixed_acl.tmp"

advapi = ctypes.WinDLL("advapi32", use_last_error=True)
kernel = ctypes.WinDLL("kernel32", use_last_error=True)

LPVOID = ctypes.c_void_p
DWORD = wintypes.DWORD
WORD = wintypes.WORD
BOOL = wintypes.BOOL

GetNamedSecurityInfoW = advapi.GetNamedSecurityInfoW
GetNamedSecurityInfoW.argtypes = [
    wintypes.LPCWSTR, DWORD, DWORD,
    ctypes.POINTER(LPVOID), ctypes.POINTER(LPVOID),
    ctypes.POINTER(LPVOID), ctypes.POINTER(LPVOID),
    ctypes.POINTER(LPVOID)
]
GetNamedSecurityInfoW.restype = DWORD

GetSecurityDescriptorControl = advapi.GetSecurityDescriptorControl
GetSecurityDescriptorControl.argtypes = [
    LPVOID, ctypes.POINTER(WORD), ctypes.POINTER(DWORD)
]
GetSecurityDescriptorControl.restype = BOOL

GetSecurityDescriptorDacl = advapi.GetSecurityDescriptorDacl
GetSecurityDescriptorDacl.argtypes = [
    LPVOID, ctypes.POINTER(BOOL), ctypes.POINTER(LPVOID),
    ctypes.POINTER(BOOL)
]
GetSecurityDescriptorDacl.restype = BOOL

class ACL_SIZE_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("AceCount", DWORD),
        ("AclBytesInUse", DWORD),
        ("AclBytesFree", DWORD),
    ]

GetAclInformation = advapi.GetAclInformation
GetAclInformation.argtypes = [
    LPVOID, LPVOID, DWORD, DWORD
]
GetAclInformation.restype = BOOL

GetAce = advapi.GetAce
GetAce.argtypes = [LPVOID, DWORD, ctypes.POINTER(LPVOID)]
GetAce.restype = BOOL

LocalFree = kernel.LocalFree
LocalFree.argtypes = [LPVOID]
LocalFree.restype = LPVOID

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 1
FILE_SHARE_WRITE = 2
FILE_SHARE_DELETE = 4
CREATE_NEW = 1
FILE_ATTRIBUTE_NORMAL = 0x80
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

class SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("nLength", DWORD),
        ("lpSecurityDescriptor", LPVOID),
        ("bInheritHandle", BOOL),
    ]

CreateFileW = kernel.CreateFileW
CreateFileW.argtypes = [
    wintypes.LPCWSTR, DWORD, DWORD, LPVOID,
    DWORD, DWORD, LPVOID
]
CreateFileW.restype = LPVOID

CloseHandle = kernel.CloseHandle
CloseHandle.argtypes = [LPVOID]
CloseHandle.restype = BOOL

def get_sd(path):
    owner = LPVOID()
    group = LPVOID()
    dacl = LPVOID()
    sacl = LPVOID()
    sd = LPVOID()

    result = GetNamedSecurityInfoW(
        str(path), 1, 0x1 | 0x2 | 0x4,
        ctypes.byref(owner), ctypes.byref(group),
        ctypes.byref(dacl), ctypes.byref(sacl),
        ctypes.byref(sd)
    )
    if result:
        raise OSError(result, "GetNamedSecurityInfoW failed", str(path))
    return sd

def inspect(sd):
    control = WORD()
    revision = DWORD()
    if not GetSecurityDescriptorControl(
        sd, ctypes.byref(control), ctypes.byref(revision)
    ):
        raise ctypes.WinError(ctypes.get_last_error())

    present = BOOL()
    dacl = LPVOID()
    defaulted = BOOL()
    if not GetSecurityDescriptorDacl(
        sd, ctypes.byref(present), ctypes.byref(dacl),
        ctypes.byref(defaulted)
    ):
        raise ctypes.WinError(ctypes.get_last_error())

    if not present.value or not dacl.value:
        raise RuntimeError("DACL отсутствует")

    info = ACL_SIZE_INFORMATION()
    if not GetAclInformation(
        dacl, ctypes.byref(info), ctypes.sizeof(info), 2
    ):
        raise ctypes.WinError(ctypes.get_last_error())

    aces = []
    for index in range(info.AceCount):
        ace_ptr = LPVOID()
        if not GetAce(dacl, index, ctypes.byref(ace_ptr)):
            raise ctypes.WinError(ctypes.get_last_error())

        header = ctypes.string_at(ace_ptr.value, 4)
        ace_size = int.from_bytes(header[2:4], "little")
        raw = ctypes.string_at(ace_ptr.value, ace_size)
        ace_flags = raw[1]

        aces.append({
            "index": index,
            "type": raw[0],
            "flags": ace_flags,
            "inherited": bool(ace_flags & 0x10),
            "bytes": raw,
        })

    return {
        "control": control.value,
        "ai": bool(control.value & 0x0400),
        "p": bool(control.value & 0x1000),
        "aces": aces,
    }

source_sd = get_sd(source)
try:
    sa = SECURITY_ATTRIBUTES(
        ctypes.sizeof(SECURITY_ATTRIBUTES),
        source_sd,
        False
    )

    handle = CreateFileW(
        str(destination),
        GENERIC_READ | GENERIC_WRITE,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
        ctypes.byref(sa),
        CREATE_NEW,
        FILE_ATTRIBUTE_NORMAL,
        None
    )

    if handle == INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())

    CloseHandle(handle)

    destination_sd = get_sd(destination)
    try:
        src = inspect(source_sd)
        dst = inspect(destination_sd)

        print("\n=== MIXED ACL SEMANTIC COMPARISON ===")
        print("SOURCE CONTROL:", hex(src["control"]))
        print("DESTINATION CONTROL:", hex(dst["control"]))
        print("SOURCE AI:", src["ai"])
        print("DESTINATION AI:", dst["ai"])
        print("SOURCE P:", src["p"])
        print("DESTINATION P:", dst["p"])

        print("SOURCE ACE COUNT:", len(src["aces"]))
        print("DESTINATION ACE COUNT:", len(dst["aces"]))

        print("SOURCE EXPLICIT ACE COUNT:",
              sum(not a["inherited"] for a in src["aces"]))
        print("DESTINATION EXPLICIT ACE COUNT:",
              sum(not a["inherited"] for a in dst["aces"]))

        print("SOURCE INHERITED ACE COUNT:",
              sum(a["inherited"] for a in src["aces"]))
        print("DESTINATION INHERITED ACE COUNT:",
              sum(a["inherited"] for a in dst["aces"]))

        print("\nSOURCE ACE FLAGS:")
        for ace in src["aces"]:
            print(
                ace["index"],
                "type=", hex(ace["type"]),
                "flags=", hex(ace["flags"]),
                "inherited=", ace["inherited"]
            )

        print("\nDESTINATION ACE FLAGS:")
        for ace in dst["aces"]:
            print(
                ace["index"],
                "type=", hex(ace["type"]),
                "flags=", hex(ace["flags"]),
                "inherited=", ace["inherited"]
            )

        same_count = len(src["aces"]) == len(dst["aces"])
        same_bytes = (
            same_count and
            all(
                a["bytes"] == b["bytes"]
                for a, b in zip(src["aces"], dst["aces"])
            )
        )
        same_inheritance = (
            same_count and
            all(
                a["inherited"] == b["inherited"]
                for a, b in zip(src["aces"], dst["aces"])
            )
        )

        print("\n=== RESULTS ===")
        print("ACE COUNT MATCH:", same_count)
        print("ACE ORDER AND BYTES EXACT MATCH:", same_bytes)
        print("INHERITANCE FLAGS MATCH:", same_inheritance)
        print("EXPLICIT ACE COUNT MATCH:",
              sum(not a["inherited"] for a in src["aces"]) ==
              sum(not a["inherited"] for a in dst["aces"]))
        print("INHERITED ACE COUNT MATCH:",
              sum(a["inherited"] for a in src["aces"]) ==
              sum(a["inherited"] for a in dst["aces"]))

    finally:
        LocalFree(destination_sd)
finally:
    LocalFree(source_sd)
