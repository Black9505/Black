import ast
import hashlib
import os
import sys
from pathlib import Path

candidate = Path(sys.argv[1])
backup = Path(sys.argv[2])

expected = "3f2f63e779dce07486cf7eca90c02aa18dd5010b608481732406fe3596167c9f"

def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

print("CANDIDATE BEFORE:", sha256(candidate))
print("BACKUP SHA256:", sha256(backup))

if sha256(candidate) != expected:
    raise SystemExit("STOP: candidate hash mismatch")

if sha256(backup) != expected:
    raise SystemExit("STOP: backup hash mismatch")

raw = candidate.read_bytes()
has_bom = raw.startswith(b"\xef\xbb\xbf")
source = raw.decode("utf-8-sig")
newline = "\r\n" if b"\r\n" in raw else "\n"
normalized = source.replace("\r\n", "\n")

constants_anchor = (
    "_NATIVE_FILE_SHARE_WRITE = 0x00000002\n"
)

if normalized.count(constants_anchor) != 1:
    raise SystemExit("STOP: native constants anchor mismatch")

normalized = normalized.replace(
    constants_anchor,
    constants_anchor
    + "_NATIVE_FILE_SHARE_DELETE = 0x00000004\n"
    + "_NATIVE_FILE_READ_ATTRIBUTES = 0x00000080\n"
    + "_NATIVE_OPEN_EXISTING = 3\n",
    1,
)

helper_anchor = (
    "@contextmanager\n"
    "def _native_exclusive_transaction_lock(path: Path):"
)

helper = '''def _reject_reparse_chain(path: Path) -> None:
    """
    Inspect every existing lexical path component without following
    the final component when it is a reparse point.

    Missing tail components are allowed. Existing intermediate
    components must be directories.

    This is path-chain screening, not a race-free filesystem sandbox.
    """
    absolute = Path(os.path.abspath(os.fspath(path)))
    parts = absolute.parts

    if not parts:
        raise JournalError("Empty filesystem path")

    current = Path(parts[0])

    for index, part in enumerate(parts):
        if index:
            current = current / part

        must_be_directory = index < len(parts) - 1

        handle = _NATIVE_KERNEL32.CreateFileW(
            str(current),
            _NATIVE_FILE_READ_ATTRIBUTES,
            (
                _NATIVE_FILE_SHARE_READ
                | _NATIVE_FILE_SHARE_WRITE
                | _NATIVE_FILE_SHARE_DELETE
            ),
            None,
            _NATIVE_OPEN_EXISTING,
            (
                _NATIVE_FILE_FLAG_OPEN_REPARSE_POINT
                | _NATIVE_FILE_FLAG_BACKUP_SEMANTICS
            ),
            None,
        )

        if handle == _NATIVE_INVALID_HANDLE_VALUE:
            error = ctypes.get_last_error()

            # A missing component means the remaining tail cannot
            # currently contain an existing reparse point.
            if error in (2, 3):
                return

            raise JournalError(
                f"Could not inspect path component {current}: "
                f"{ctypes.WinError(error)}"
            )

        try:
            info = _NativeByHandleFileInformation()

            if not _NATIVE_KERNEL32.GetFileInformationByHandle(
                handle,
                ctypes.byref(info),
            ):
                error = ctypes.get_last_error()
                raise JournalError(
                    f"Could not inspect path component {current}: "
                    f"{ctypes.WinError(error)}"
                )

            attributes = int(info.attributes)

            if attributes & _NATIVE_FILE_ATTRIBUTE_REPARSE_POINT:
                raise JournalError(
                    f"Reparse point is not allowed: {current}"
                )

            is_directory = bool(
                attributes & _NATIVE_FILE_ATTRIBUTE_DIRECTORY
            )

            if must_be_directory and not is_directory:
                raise JournalError(
                    f"Intermediate path component is not a directory: "
                    f"{current}"
                )

        finally:
            _NATIVE_KERNEL32.CloseHandle(handle)


'''

if normalized.count(helper_anchor) != 1:
    raise SystemExit("STOP: native lock insertion anchor mismatch")

normalized = normalized.replace(
    helper_anchor,
    helper + helper_anchor,
    1,
)

old_reject = '''    @staticmethod
    def _reject_reparse(path: Path) -> None:
        try:
            info = path.lstat()
        except FileNotFoundError:
            return

        attrs = getattr(info, "st_file_attributes", 0)
        reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
        if stat.S_ISLNK(info.st_mode) or (attrs & reparse):
            raise JournalError(f"Reparse point is not allowed: {path}")
'''

new_reject = '''    @staticmethod
    def _reject_reparse(path: Path) -> None:
        _reject_reparse_chain(path)
'''

if normalized.count(old_reject) != 1:
    raise SystemExit("STOP: _reject_reparse source block mismatch")

normalized = normalized.replace(old_reject, new_reject, 1)

root_mkdir = (
    "        self.root.mkdir(parents=True, exist_ok=True)\n"
    "        self._reject_reparse(self.root)"
)

if normalized.count(root_mkdir) != 2:
    raise SystemExit(
        "STOP: expected exactly two root mkdir/check blocks; found "
        + str(normalized.count(root_mkdir))
    )

normalized = normalized.replace(
    root_mkdir,
    "        self._reject_reparse(self.root)\n"
    "        self.root.mkdir(parents=True, exist_ok=True)\n"
    "        self._reject_reparse(self.root)",
)

# Ensure all expected edits are present before writing.
if normalized.count("def _reject_reparse_chain(path: Path) -> None:") != 1:
    raise SystemExit("STOP: helper insertion verification failed")

if normalized.count("_NATIVE_FILE_SHARE_DELETE = 0x00000004") != 1:
    raise SystemExit("STOP: share-delete constant verification failed")

if normalized.count("_reject_reparse_chain(path)") != 1:
    raise SystemExit("STOP: _reject_reparse delegation verification failed")

# Syntax validation before touching the candidate.
ast.parse(normalized)

output = normalized.replace("\n", newline)
encoded = output.encode("utf-8")

if has_bom:
    encoded = b"\xef\xbb\xbf" + encoded

# Write a temporary sibling and atomically replace the sandbox candidate.
temp = candidate.with_name(candidate.name + ".p0411.tmp")

if temp.exists():
    raise SystemExit(f"STOP: temporary patch file already exists: {temp}")

try:
    with temp.open("xb") as stream:
        stream.write(encoded)
        stream.flush()
        os.fsync(stream.fileno())

    os.replace(temp, candidate)
finally:
    try:
        temp.unlink(missing_ok=True)
    except OSError:
        pass

# Post-write validation.
patched = candidate.read_bytes()
patched_text = patched.decode("utf-8-sig")
ast.parse(patched_text)

print("\nPATCH RESULT: APPLIED")
print("CANDIDATE AFTER:", sha256(candidate))
print("BACKUP AFTER:", sha256(backup))
print("BACKUP UNCHANGED:", sha256(backup) == expected)
print("SOURCE SIZE BEFORE:", len(raw))
print("SOURCE SIZE AFTER:", len(patched))
print("AST SYNTAX: PASS")
print("HELPER COUNT:", patched_text.count("def _reject_reparse_chain("))
print("ROOT PRECHECK BLOCKS:", patched_text.count(
    "        self._reject_reparse(self.root)\n"
    "        self.root.mkdir(parents=True, exist_ok=True)\n"
    "        self._reject_reparse(self.root)"
))
print("PATCH SCRIPT COMPLETE")
