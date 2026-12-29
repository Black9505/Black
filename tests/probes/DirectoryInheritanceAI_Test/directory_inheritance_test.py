import ctypes
from ctypes import wintypes
from pathlib import Path

root = Path(__file__).parent
source = root / "source_dir"
destination = root / "destination_dir"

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
GetAclInformation.argtypes = [LPVOID, LPVOID, DWORD, DWORD]
GetAclInformation.restype = BOOL

GetAce = advapi.GetAce
GetAce.argtypes = [LPVOID, DWORD, ctypes.POINTER(LPVOID)]
GetAce.restype = BOOL

LocalFree = kernel.LocalFree
LocalFree.argtypes = [LPVOID]
LocalFree.restype = LPVOID

class SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("nLength", DWORD),
        ("lpSecurityDescriptor", LPVOID),
        ("bInheritHandle", BOOL),
    ]

CreateDirectoryW = kernel.CreateDirectoryW
CreateDirectoryW.argtypes = [wintypes.LPCWSTR, LPVOID]
CreateDirectoryW.restype = BOOL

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

def inspect(path):
    sd = get_sd(path)
    try:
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
            raise RuntimeError(f"DACL отсутствует: {path}")

        info = ACL_SIZE_INFORMATION()
        if not GetAclInformation(
            dacl, ctypes.byref(info), ctypes.sizeof(info), 2
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        aces = []
        for i in range(info.AceCount):
            ptr = LPVOID()
            if not GetAce(dacl, i, ctypes.byref(ptr)):
                raise ctypes.WinError(ctypes.get_last_error())

            header = ctypes.string_at(ptr.value, 4)
            size = int.from_bytes(header[2:4], "little")
            raw = ctypes.string_at(ptr.value, size)

            aces.append({
                "bytes": raw,
                "flags": raw[1],
                "inherited": bool(raw[1] & 0x10),
            })

        return {
            "control": control.value,
            "ai": bool(control.value & 0x0400),
            "p": bool(control.value & 0x1000),
            "aces": aces,
        }
    finally:
        LocalFree(sd)

# Obtain the source directory's security descriptor.
source_sd = get_sd(source)

try:
    sa = SECURITY_ATTRIBUTES(
        ctypes.sizeof(SECURITY_ATTRIBUTES),
        source_sd,
        False
    )

    if not CreateDirectoryW(str(destination), ctypes.byref(sa)):
        raise ctypes.WinError(ctypes.get_last_error())
finally:
    LocalFree(source_sd)

# Create a child file in each directory using normal inheritance.
source_child = source / "child.txt"
destination_child = destination / "child.txt"

source_child.write_text("inheritance test", encoding="utf-8")
destination_child.write_text("inheritance test", encoding="utf-8")

paths = [
    ("SOURCE DIRECTORY", source),
    ("DESTINATION DIRECTORY", destination),
    ("SOURCE CHILD FILE", source_child),
    ("DESTINATION CHILD FILE", destination_child),
]

results = {}
for label, path in paths:
    data = inspect(path)
    results[label] = data

    print(f"\n=== {label} ===")
    print("CONTROL:", hex(data["control"]))
    print("AI:", data["ai"])
    print("P:", data["p"])
    print("ACE COUNT:", len(data["aces"]))
    print("EXPLICIT ACE COUNT:",
          sum(not a["inherited"] for a in data["aces"]))
    print("INHERITED ACE COUNT:",
          sum(a["inherited"] for a in data["aces"]))

    for i, ace in enumerate(data["aces"]):
        print(
            f"ACE {i}: flags={hex(ace['flags'])}, "
            f"inherited={ace['inherited']}"
        )

def compare(label, a, b):
    same_count = len(a["aces"]) == len(b["aces"])
    same_bytes = (
        same_count and
        all(x["bytes"] == y["bytes"]
            for x, y in zip(a["aces"], b["aces"]))
    )
    same_inheritance = (
        same_count and
        all(x["inherited"] == y["inherited"]
            for x, y in zip(a["aces"], b["aces"]))
    )

    print(f"\n=== {label} COMPARISON ===")
    print("ACE COUNT MATCH:", same_count)
    print("ACE BYTES AND ORDER MATCH:", same_bytes)
    print("INHERITANCE FLAGS MATCH:", same_inheritance)
    print("AI SOURCE / DESTINATION:", a["ai"], "/", b["ai"])
    return same_bytes and same_inheritance

directory_match = compare(
    "DIRECTORY",
    results["SOURCE DIRECTORY"],
    results["DESTINATION DIRECTORY"]
)

child_match = compare(
    "CHILD FILE",
    results["SOURCE CHILD FILE"],
    results["DESTINATION CHILD FILE"]
)

print("\n=== FINAL RESULT ===")
print("DIRECTORY ACL MATCH:", directory_match)
print("CHILD FILE ACL MATCH:", child_match)
