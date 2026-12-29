import ast
import hashlib
import py_compile
from pathlib import Path

root = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
source = root / "tests" / "_native_path_guard_v4_candidate.py"
target = root / "tests" / "_native_path_guard_v5_candidate.py"

EXPECTED_V4 = (
    "F5A8CB3B5DAFF6D2A5EACC6F449DEDC761932BEFC2160F8864D399E095C2E206"
)

def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()

if not source.is_file():
    raise SystemExit("V4_SOURCE_MISSING")

actual = sha256(source)
if actual != EXPECTED_V4:
    raise SystemExit(
        f"V4_HASH_MISMATCH: expected={EXPECTED_V4}, actual={actual}"
    )

if target.exists():
    raise SystemExit("V5_TARGET_ALREADY_EXISTS")

text = source.read_text(encoding="utf-8")

def replace_once(old, new, label):
    global text
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected 1 occurrence, got {count}")
    text = text.replace(old, new, 1)

# 1. Add the signed NT_SUCCESS helper.
replace_once(
    "INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value\n",
    "INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value\n"
    "\n"
    "\n"
    "def nt_success(status):\n"
    "    \"\"\"NT_SUCCESS: signed NTSTATUS is nonnegative.\"\"\"\n"
    "    return int(status) >= 0\n",
    "ADD_NT_SUCCESS"
)

# 2. Allow nt_open_relative to retain a handle if cleanup itself fails.
replace_once(
    "def nt_open_relative(parent, name, access, options):",
    "def nt_open_relative(parent, name, access, options, "
    "handle_sink=None, owner=None):",
    "NT_OPEN_SIGNATURE"
)

# 3. Use NT_SUCCESS and clean up unexpected handles on failed status.
replace_once(
    '''    code = status & 0xFFFFFFFF

    if code != 0:
        raise RuntimeError(
            f"NtCreateFile({name}) failed: "
            f"NTSTATUS=0x{code:08X}"
        )

    return result
''',
    '''    code = int(status) & 0xFFFFFFFF

    if not nt_success(status):
        cleanup_error = None

        if result.value:
            try:
                close_handle(result)
            except Exception as exc:
                cleanup_error = exc
                if handle_sink is not None:
                    handle_sink.append(result)
                if owner is not None:
                    owner._cleanup_failed = True

        message = (
            f"NtCreateFile({name}) failed: "
            f"NTSTATUS=0x{code:08X}"
        )

        if cleanup_error is not None:
            raise RuntimeError(
                message + "; returned handle cleanup failed: "
                + repr(cleanup_error)
            ) from cleanup_error

        raise RuntimeError(message)

    if not result.value:
        raise RuntimeError(
            f"NtCreateFile({name}) returned success "
            "without a valid handle"
        )

    return result
''',
    "NTSTATUS_AND_PARTIAL_HANDLE"
)

# 4. Pass the guard's handle registry into both relative-open call sites.
replace_once(
    '''                    FILE_DIRECTORY_FILE |
                    FILE_SYNCHRONOUS_IO_NONALERT
                )

                self._handles.append(child)''',
    '''                    FILE_DIRECTORY_FILE |
                    FILE_SYNCHRONOUS_IO_NONALERT,
                    handle_sink=self._handles,
                    owner=self
                )

                self._handles.append(child)''',
    "CONSTRUCTOR_RELATIVE_OPEN"
)

replace_once(
    '''                FILE_DIRECTORY_FILE |
                FILE_SYNCHRONOUS_IO_NONALERT
            )

            self._handles.append(child)''',
    '''                FILE_DIRECTORY_FILE |
                FILE_SYNCHRONOUS_IO_NONALERT,
                handle_sink=self._handles,
                owner=self
            )

            self._handles.append(child)''',
    "OPEN_FILE_DIRECTORY_RELATIVE_OPEN"
)

# 5. Register final file handle before querying it.
replace_once(
    '''        try:
            attrs, tag = query_tag(file_handle)
''',
    '''        self._handles.append(file_handle)

        try:
            attrs, tag = query_tag(file_handle)
''',
    "REGISTER_FILE_HANDLE_BEFORE_VALIDATION"
)

# 6. Do not append it a second time on success.
replace_once(
    '''            self._handles.append(file_handle)
            return GuardedFile(file_handle, links, self._lock)

        except Exception:
            close_handle(file_handle)
            raise
''',
    '''            return GuardedFile(file_handle, links, self._lock)

        except Exception:
            try:
                close_handle(file_handle)
            except Exception:
                self._cleanup_failed = True
                raise

            for index in range(len(self._handles) - 1, -1, -1):
                if self._handles[index] is file_handle:
                    del self._handles[index]
                    break

            raise
''',
    "FINAL_FILE_HANDLE_CLEANUP"
)

# Validate source before creating the new file.
ast.parse(text)
target.write_text(text, encoding="utf-8", newline="\n")

py_compile.compile(str(target), doraise=True)

print("V5_CREATED: PASS")
print("V4_SHA256:", sha256(source))
print("V5_SHA256:", sha256(target))
print("V5_BYTES:", target.stat().st_size)
print("AST_PARSE: PASS")
print("PY_COMPILE: PASS")
print("V4_UNCHANGED: PASS")
