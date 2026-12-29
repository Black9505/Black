import ast
import hashlib
import textwrap
from pathlib import Path

SOURCE = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_2_candidate.py"
)
TARGET = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_7_candidate.py"
)

EXPECTED_HASH = (
    "DBE17FE787B72D1AE1F3E3F41AC09DA2452FAE1E8F2D50A87CC7012B246A0E3D"
)

if TARGET.exists():
    raise FileExistsError(TARGET)

original_bytes = SOURCE.read_bytes()
actual_hash = hashlib.sha256(original_bytes).hexdigest().upper()

if actual_hash != EXPECTED_HASH:
    raise RuntimeError(
        f"Source hash mismatch: {actual_hash}"
    )

source = original_bytes.decode("utf-8-sig")
tree = ast.parse(source)

guarded_class = None
guard_class = None

for node in tree.body:
    if isinstance(node, ast.ClassDef):
        if node.name == "GuardedFile":
            guarded_class = node
        elif node.name == "NativePathGuard":
            guard_class = node

if guarded_class is None or guard_class is None:
    raise RuntimeError("Required classes not found")

def find_method(cls, name):
    matches = [
        node for node in cls.body
        if isinstance(node, ast.FunctionDef)
        and node.name == name
    ]
    if len(matches) != 1:
        raise RuntimeError(
            f"Expected exactly one {cls.name}.{name}, found {len(matches)}"
        )
    return matches[0]

open_method = find_method(guard_class, "_open_file_locked")
close_method = find_method(guard_class, "_close_locked")

new_guarded_file = textwrap.dedent('''
class GuardedFile:
    def __init__(
        self,
        handle,
        link_count,
        shared_lock,
        owner,
        owned_handles
    ):
        self.handle = handle
        self.link_count = link_count
        self._lock = shared_lock
        self._owner = owner
        self._owned_handles = list(owned_handles)

    def close(self):
        with self._lock:
            self._owner._close_owned_handles_locked(
                self._owned_handles
            )
''').lstrip()

new_open_method = textwrap.dedent('''
def _open_file_locked(self, relative_path):
    self._ensure_open()
    parts = self._split_relative(relative_path)

    # Capture every handle registered by this operation, including
    # a partially returned handle retained by nt_open_relative.
    previous_ids = {
        id(handle) for handle in self._handles
    }

    owned_handles = []

    try:
        current = self._root_handle

        for component in parts[:-1]:
            child = nt_open_relative(
                current,
                component,
                FILE_LIST_DIRECTORY |
                FILE_READ_ATTRIBUTES |
                SYNCHRONIZE,
                FILE_DIRECTORY_FILE |
                FILE_SYNCHRONOUS_IO_NONALERT,
                handle_sink=self._handles,
                owner=self
            )

            self._handles.append(child)
            owned_handles.append(child)

            self._validate_directory(child, component)
            current = child

        filename = parts[-1]

        file_handle = nt_open_relative(
            current,
            filename,
            FILE_READ_ATTRIBUTES | SYNCHRONIZE,
            FILE_NON_DIRECTORY_FILE |
            FILE_SYNCHRONOUS_IO_NONALERT,
            handle_sink=self._handles,
            owner=self
        )

        self._handles.append(file_handle)
        owned_handles.append(file_handle)

        attrs, tag = query_tag(file_handle)

        if attrs & FILE_ATTRIBUTE_REPARSE_POINT:
            raise RuntimeError(
                f"File reparse point rejected: {filename}, "
                f"tag=0x{tag:08X}"
            )

        if attrs & FILE_ATTRIBUTE_DIRECTORY:
            raise RuntimeError(
                f"Expected a file, got directory: {filename}"
            )

        standard = query_standard(file_handle)
        links = int(standard.NumberOfLinks)

        if links != 1:
            raise RuntimeError(
                f"Hardlink rejected: {filename}, "
                f"NumberOfLinks={links}"
            )

        return GuardedFile(
            file_handle,
            links,
            self._lock,
            self,
            owned_handles
        )

    except Exception as operation_error:
        # Include handles retained by nt_open_relative after a
        # failed native open, not just handles returned normally.
        newly_registered = [
            handle
            for handle in self._handles
            if id(handle) not in previous_ids
        ]

        if newly_registered:
            try:
                self._close_owned_handles_locked(
                    newly_registered
                )
            except Exception as cleanup_error:
                self._cleanup_failed = True
                raise RuntimeError(
                    "Path open failed and operation cleanup failed: "
                    f"{cleanup_error!r}"
                ) from operation_error

        raise
''').strip("\\n")

new_cleanup_method = textwrap.dedent('''
def _close_owned_handles_locked(self, handles):
    # Handles are stored in open order:
    # parent directory -> child directory -> file.
    # Close in reverse order.
    errors = []

    for handle in reversed(handles):
        try:
            close_handle(handle)
        except Exception as exc:
            errors.append(exc)
            # Keep parent handles alive if a child/file close failed.
            break
        else:
            # Remove only after successful closure.
            for index in range(len(self._handles) - 1, -1, -1):
                if self._handles[index] is handle:
                    del self._handles[index]
                    break

    if errors:
        self._cleanup_failed = True
        raise RuntimeError(
            "Owned handle cleanup failed; handles retained for retry: "
            + "; ".join(repr(error) for error in errors)
        ) from errors[0]
''').strip("\\n")

lines = source.splitlines(keepends=True)

def replace_node(node, replacement):
    start = node.lineno - 1
    end = node.end_lineno
    indent = " " * node.col_offset

    replacement_lines = replacement.splitlines()
    rendered = [
        indent + line + "\n"
        for line in replacement_lines
    ]

    lines[start:end] = rendered

# Replace the complete GuardedFile class.
replace_node(guarded_class, new_guarded_file)

# Reparse after the first replacement to get current source positions.
intermediate = "".join(lines)
tree2 = ast.parse(intermediate)

guard2 = next(
    node for node in tree2.body
    if isinstance(node, ast.ClassDef)
    and node.name == "NativePathGuard"
)

open2 = find_method(guard2, "_open_file_locked")
close2 = find_method(guard2, "_close_locked")

replace_node(open2, new_open_method)

# Reparse again and insert the cleanup helper before _close_locked.
intermediate = "".join(lines)
tree3 = ast.parse(intermediate)

guard3 = next(
    node for node in tree3.body
    if isinstance(node, ast.ClassDef)
    and node.name == "NativePathGuard"
)

close3 = find_method(guard3, "_close_locked")
insert_at = close3.lineno - 1

helper_lines = [
    "    " + line + "\n"
    for line in new_cleanup_method.splitlines()
]
helper_lines.append("\n")

lines[insert_at:insert_at] = helper_lines

result = "".join(lines)
final_tree = ast.parse(result)

# Structural assertions.
classes = {
    node.name: node
    for node in final_tree.body
    if isinstance(node, ast.ClassDef)
}

assert "GuardedFile" in classes
assert "NativePathGuard" in classes

guarded_methods = {
    node.name for node in classes["GuardedFile"].body
    if isinstance(node, ast.FunctionDef)
}
guard_methods = {
    node.name for node in classes["NativePathGuard"].body
    if isinstance(node, ast.FunctionDef)
}

assert {"__init__", "close"} <= guarded_methods
assert {
    "_open_file_locked",
    "_close_owned_handles_locked",
    "_close_locked",
    "open_file",
    "close",
} <= guard_methods

if "GuardedFile(file_handle, links, self._lock)" in result:
    raise RuntimeError("Old GuardedFile constructor call remains")

TARGET.write_text(result, encoding="utf-8", newline="\n")

written_hash = hashlib.sha256(TARGET.read_bytes()).hexdigest().upper()

print("SOURCE_SHA256:", actual_hash)
print("CANDIDATE_SHA256:", written_hash)
print("SOURCE_BYTES:", len(original_bytes))
print("CANDIDATE_BYTES:", TARGET.stat().st_size)
print("GUARDED_FILE_METHODS:", sorted(guarded_methods))
print("NATIVE_PATH_GUARD_METHODS:", sorted(guard_methods))
print("AST_PARSE: PASS")
print("STRUCTURAL_ASSERTIONS: PASS")
print("V5_7_BUILDER: PASS")
