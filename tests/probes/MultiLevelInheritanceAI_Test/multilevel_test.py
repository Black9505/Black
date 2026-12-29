import os
import ctypes
import struct
from pathlib import Path
from ctypes import wintypes

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM\tests\MultiLevelInheritanceAI_Test")
SOURCE = ROOT / "source"
DEST = ROOT / "destination"

advapi = ctypes.WinDLL("advapi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

GetNamedSecurityInfoW = advapi.GetNamedSecurityInfoW
GetNamedSecurityInfoW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(ctypes.c_void_p),
]
GetNamedSecurityInfoW.restype = wintypes.DWORD

GetSecurityDescriptorControl = advapi.GetSecurityDescriptorControl
GetSecurityDescriptorControl.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(wintypes.WORD),
    ctypes.POINTER(wintypes.DWORD),
]
GetSecurityDescriptorControl.restype = wintypes.BOOL

GetAclInformation = advapi.GetAclInformation
GetAclInformation.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_int
]
GetAclInformation.restype = wintypes.BOOL

GetAce = advapi.GetAce
GetAce.argtypes = [ctypes.c_void_p, wintypes.DWORD,
                   ctypes.POINTER(ctypes.c_void_p)]
GetAce.restype = wintypes.BOOL

CreateDirectoryW = kernel32.CreateDirectoryW
CreateDirectoryW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p]
CreateDirectoryW.restype = wintypes.BOOL

LocalFree = kernel32.LocalFree
LocalFree.argtypes = [ctypes.c_void_p]
LocalFree.restype = ctypes.c_void_p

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

def get_sd(path):
    owner = ctypes.c_void_p()
    group = ctypes.c_void_p()
    dacl = ctypes.c_void_p()
    sd = ctypes.c_void_p()

    result = GetNamedSecurityInfoW(
        str(path), 1, 0x7,
        ctypes.byref(owner), ctypes.byref(group),
        ctypes.byref(dacl), None, ctypes.byref(sd)
    )
    if result:
        raise OSError(result, "GetNamedSecurityInfoW failed")

    return sd, dacl

def inspect(path):
    sd, dacl = get_sd(path)
    try:
        control = wintypes.WORD()
        revision = wintypes.DWORD()

        if not GetSecurityDescriptorControl(
            sd, ctypes.byref(control), ctypes.byref(revision)
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        info = ACL_SIZE_INFORMATION()
        if not GetAclInformation(
            dacl, ctypes.byref(info), ctypes.sizeof(info), 2
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        aces = []
        inherited = 0
        explicit = 0

        for i in range(info.AceCount):
            ace_ptr = ctypes.c_void_p()
            if not GetAce(dacl, i, ctypes.byref(ace_ptr)):
                raise ctypes.WinError(ctypes.get_last_error())

            header = ctypes.string_at(ace_ptr, 4)
            ace_type, ace_flags, ace_size = struct.unpack("<BBH", header)
            raw = ctypes.string_at(ace_ptr, ace_size)
            aces.append(raw)

            if ace_flags & 0x10:
                inherited += 1
            else:
                explicit += 1

        return {
            "control": control.value,
            "AI": bool(control.value & 0x0400),
            "P": bool(control.value & 0x1000),
            "aces": aces,
            "inherited": inherited,
            "explicit": explicit,
        }
    finally:
        LocalFree(sd)

def create_destination_from_source_sd():
    sd, _ = get_sd(SOURCE)
    try:
        attrs = SECURITY_ATTRIBUTES(
            ctypes.sizeof(SECURITY_ATTRIBUTES), sd, False
        )
        if not CreateDirectoryW(str(DEST), ctypes.byref(attrs)):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        LocalFree(sd)

def compare(label, source_path, dest_path):
    a = inspect(source_path)
    b = inspect(dest_path)

    ace_match = a["aces"] == b["aces"]

    print(f"\n=== {label} ===")
    print("SOURCE CONTROL:", hex(a["control"]))
    print("DEST CONTROL:", hex(b["control"]))
    print("SOURCE ACE COUNT:", len(a["aces"]))
    print("DEST ACE COUNT:", len(b["aces"]))
    print("SOURCE EXPLICIT / INHERITED:",
          a["explicit"], "/", a["inherited"])
    print("DEST EXPLICIT / INHERITED:",
          b["explicit"], "/", b["inherited"])
    print("ACE COUNT MATCH:", len(a["aces"]) == len(b["aces"]))
    print("ACE BYTES AND ORDER MATCH:", ace_match)
    print("INHERITANCE COUNTS MATCH:",
          a["inherited"] == b["inherited"]
          and a["explicit"] == b["explicit"])
    print("AI SOURCE / DEST:", a["AI"], "/", b["AI"])
    print("P SOURCE / DEST:", a["P"], "/", b["P"])

    return ace_match and len(a["aces"]) == len(b["aces"])

def main():
    source_nested = SOURCE / "level1"
    dest_nested = DEST / "level1"

    # Создаём копию корневой папки с исходным security descriptor.
    create_destination_from_source_sd()

    # Следующие уровни создаются обычным способом,
    # чтобы проверить реальное наследование Windows.
    source_nested.mkdir()
    dest_nested.mkdir()

    (source_nested / "child.txt").write_text(
        "ACL inheritance test", encoding="utf-8"
    )
    (dest_nested / "child.txt").write_text(
        "ACL inheritance test", encoding="utf-8"
    )

    results = []
    results.append(compare("ROOT DIRECTORY", SOURCE, DEST))
    results.append(compare("NESTED DIRECTORY",
                           source_nested, dest_nested))
    results.append(compare("CHILD FILE",
                           source_nested / "child.txt",
                           dest_nested / "child.txt"))

    print("\n=== FINAL RESULT ===")
    print("ALL ACE COMPARISONS MATCH:", all(results))

if __name__ == "__main__":
    main()
