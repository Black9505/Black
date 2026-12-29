import ast
from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3_terminated.py")
clone = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v4_mutex.py")

text = source.read_text(encoding="utf-8-sig")
tree = ast.parse(text)

# 1. Replace the shared journal.tmp writer with unique same-directory files.
old_writer = '''def write_journal(path, data):
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
'''

new_writer = '''def write_journal(path, data):
    path = Path(path)
    tmp = path.with_name(
        path.name + f".{os.getpid()}.{uuid.uuid4().hex}.tmp"
    )

    try:
        with open(tmp, "x", encoding="utf-8") as f:
            json.dump(data, f, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())

        os.replace(tmp, path)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
'''

if text.count(old_writer) != 1:
    raise RuntimeError("EXPECTED_EXACTLY_ONE_JOURNAL_WRITER")

text = text.replace(old_writer, new_writer, 1)

# 2. Rename the existing recovery implementation.
tree = ast.parse(text)
recover_nodes = [
    node for node in tree.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    and node.name == "recover"
]

if len(recover_nodes) != 1:
    raise RuntimeError("EXPECTED_EXACTLY_ONE_RECOVER_FUNCTION")

node = recover_nodes[0]
lines = text.splitlines(keepends=True)
start = node.lineno - 1
end = node.end_lineno

lines[start] = lines[start].replace(
    "def recover(", "def _recover_unlocked(", 1
)

text = "".join(lines)

# 3. Insert a Windows named mutex wrapper immediately after the implementation.
tree = ast.parse(text)
node = next(
    n for n in tree.body
    if isinstance(n, ast.FunctionDef) and n.name == "_recover_unlocked"
)

insert_at = sum(len(line) for line in text.splitlines(keepends=True)[:node.end_lineno])

wrapper = '''

def recover(case, failpoint=None):
    """Serialize the complete recovery transaction across Windows processes."""
    case_path = Path(case).resolve()
    identity = str(case_path).casefold().encode("utf-8")
    digest = hashlib.sha256(identity).hexdigest()
    mutex_name = "Local\\\\BLACK_RECOVERY_" + digest

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    kernel32.CreateMutexW.argtypes = [
        ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p
    ]
    kernel32.CreateMutexW.restype = ctypes.c_void_p

    kernel32.WaitForSingleObject.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32
    ]
    kernel32.WaitForSingleObject.restype = ctypes.c_uint32

    kernel32.ReleaseMutex.argtypes = [ctypes.c_void_p]
    kernel32.ReleaseMutex.restype = ctypes.c_bool

    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_bool

    handle = kernel32.CreateMutexW(None, False, mutex_name)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())

    acquired = False

    try:
        result = kernel32.WaitForSingleObject(handle, 0xFFFFFFFF)

        if result not in (0x00000000, 0x00000080):
            if result == 0xFFFFFFFF:
                raise ctypes.WinError(ctypes.get_last_error())
            raise RuntimeError(f"RECOVERY_MUTEX_WAIT_FAILED:{result}")

        # WAIT_ABANDONED also grants ownership to this process.
        acquired = True
        return _recover_unlocked(case_path, failpoint)

    finally:
        if acquired:
            if not kernel32.ReleaseMutex(handle):
                print("WARNING: MUTEX_RELEASE_FAILED:",
                      ctypes.get_last_error())

        kernel32.CloseHandle(handle)
'''

text = text[:insert_at] + wrapper + text[insert_at:]

# 4. Add required imports without changing existing imports.
tree = ast.parse(text)
existing_imports = set()

for node in tree.body:
    if isinstance(node, ast.Import):
        existing_imports.update(alias.name for alias in node.names)
    elif isinstance(node, ast.ImportFrom):
        existing_imports.add(node.module)

required = [
    ("ctypes", "import ctypes"),
    ("hashlib", "import hashlib"),
    ("uuid", "import uuid"),
]

missing = [statement for name, statement in required if name not in existing_imports]

if missing:
    text = "\n".join(missing) + "\n" + text

# 5. Validate syntax and required definitions before writing.
compiled = compile(text, str(clone), "exec")
check_tree = ast.parse(text)

names = {
    node.name for node in check_tree.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
}

if not {"write_journal", "_recover_unlocked", "recover"} <= names:
    raise RuntimeError("V4_REQUIRED_FUNCTIONS_MISSING")

if "uuid.uuid4()" not in text:
    raise RuntimeError("UNIQUE_TEMP_NAME_MISSING")

if "CreateMutexW" not in text or "WaitForSingleObject" not in text:
    raise RuntimeError("WINDOWS_MUTEX_MISSING")

clone.write_text(text, encoding="utf-8")

# 6. Verify clone on disk.
saved = clone.read_text(encoding="utf-8")
compile(saved, str(clone), "exec")

print("SOURCE:", source)
print("CLONE:", clone)
print("CLONE_EXISTS:", clone.exists())
print("CLONE_SYNTAX: PASS")
print("UNIQUE_JOURNAL_TEMP: PRESENT")
print("WINDOWS_NAMED_MUTEX: PRESENT")
print("RECOVERY_WRAPPER: PRESENT")
print("SOURCE_V3_MODIFIED: NO")
print("PRODUCTION_MODIFIED: NO")
