from pathlib import Path
import ast
import hashlib
import sys

source = Path(sys.argv[1])
target = Path(sys.argv[2])
expected = "b339833c58122bf648f1b0c4c5f4e8dee0dd6fb51bbf6335f5b35e68743c293f"

def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

if sha256(source) != expected:
    raise SystemExit("ABORT: V18 SHA-256 mismatch")
if target.exists():
    raise SystemExit("ABORT: V19 target already exists")

text = source.read_text(encoding="utf-8")

def replace_once(old, new, label):
    global text
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"ABORT: expected exactly one match for {label}, got {count}")
    text = text.replace(old, new, 1)

replace_once(
    "import threading\nfrom contextlib import contextmanager",
    "import threading\nfrom collections.abc import Mapping\nfrom types import MappingProxyType\nfrom contextlib import contextmanager",
    "imports",
)

lease_class = '''

class NativeHandleLease:
    """Thread-bound scoped capability for registered native-handle operations.

    The lease never intentionally returns the owned HANDLE through its API.
    Registered adapters are trusted code and must not retain or expose it.
    This Python wrapper is an API boundary, not a security boundary.
    """

    __slots__ = ("__owner", "__thread_id", "__active")

    def __init__(self, owner, thread_id):
        self.__owner = owner
        self.__thread_id = thread_id
        self.__active = True

    def invoke(self, operation_name, *args, **kwargs):
        if not self.__active:
            raise RuntimeError("HANDLE lease is no longer active")

        if threading.get_ident() != self.__thread_id:
            raise RuntimeError("HANDLE lease may only be used by its creating thread")

        if not isinstance(operation_name, str) or not operation_name:
            raise TypeError("operation_name must be a non-empty string")

        owner = self.__owner
        try:
            operation = owner._operations[operation_name]
        except KeyError:
            raise KeyError(
                "HANDLE operation is not registered: " + operation_name
            ) from None

        # The adapter runs without the owner's Condition lock held.
        # Adapters are trusted and must not retain or expose the raw HANDLE.
        return operation(owner._handle, *args, **kwargs)

    def _deactivate(self):
        self.__active = False

'''

replace_once(
    "\n\nclass NativeHandleOwner:",
    lease_class + "\nclass NativeHandleOwner:",
    "lease class insertion",
)

replace_once(
    "    def __init__(self, handle, close_func):",
    "    def __init__(self, handle, close_func, operations=None):",
    "constructor signature",
)

replace_once(
    '''        if not callable(close_func):
            raise TypeError("close_func must be callable")

        self._handle = handle
        self._close_func = close_func
''',
    '''        if not callable(close_func):
            raise TypeError("close_func must be callable")

        if operations is None:
            operations = {}
        if not isinstance(operations, Mapping):
            raise TypeError("operations must be a mapping of names to callables")

        normalized_operations = dict(operations)
        for name, operation in normalized_operations.items():
            if not isinstance(name, str) or not name:
                raise ValueError("operation names must be non-empty strings")
            if not callable(operation):
                raise TypeError("every registered operation must be callable")

        self._handle = handle
        self._close_func = close_func
        self._operations = MappingProxyType(normalized_operations)
''',
    "constructor operation registry",
)

replace_once(
    "            handle = self._handle\n\n        except BaseException as primary_error:",
    "\n        except BaseException as primary_error:",
    "borrow raw-handle local removal",
)

replace_once(
    '''        try:
            if entry_release_error is not None:
                raise entry_release_error

            yield handle

        finally:
            if registered:
''',
    '''        lease = None
        try:
            if entry_release_error is not None:
                raise entry_release_error

            lease = NativeHandleLease(self, borrower_thread)
            yield lease

        finally:
            if lease is not None:
                lease._deactivate()

            if registered:
''',
    "borrow lease yield and deactivation",
)

# Keep the original close() implementation intact.
ast.parse(text, filename=str(target))

if "yield handle" in text:
    raise SystemExit("ABORT: raw HANDLE is still yielded by the source")
if "yield lease" not in text:
    raise SystemExit("ABORT: lease yield marker missing")

tree = ast.parse(text)
owner_classes = [
    node for node in tree.body
    if isinstance(node, ast.ClassDef) and node.name == "NativeHandleOwner"
]
lease_classes = [
    node for node in tree.body
    if isinstance(node, ast.ClassDef) and node.name == "NativeHandleLease"
]
if len(owner_classes) != 1 or len(lease_classes) != 1:
    raise SystemExit("ABORT: unexpected class structure")

owner_methods = {
    node.name for node in owner_classes[0].body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
}
lease_methods = {
    node.name for node in lease_classes[0].body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
}
if not {"__init__", "borrow", "close"}.issubset(owner_methods):
    raise SystemExit("ABORT: required owner methods missing")
if not {"__init__", "invoke", "_deactivate"}.issubset(lease_methods):
    raise SystemExit("ABORT: required lease methods missing")

# Confirm close() source is byte-for-byte identical at the AST level.
def method_dump(class_node, method_name):
    for node in class_node.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == method_name:
            return ast.dump(node, include_attributes=False)
    raise SystemExit("ABORT: method not found: " + method_name)

v18_tree = ast.parse(source.read_text(encoding="utf-8"))
v18_owner = next(
    n for n in v18_tree.body
    if isinstance(n, ast.ClassDef) and n.name == "NativeHandleOwner"
)
v19_owner = owner_classes[0]

if method_dump(v18_owner, "close") != method_dump(v19_owner, "close"):
    raise SystemExit("ABORT: close() changed unexpectedly")

# Confirm V18 borrow cleanup/finalization body remains present.
if "Borrower registry repair failed" not in text:
    raise SystemExit("ABORT: V18 borrow cleanup marker missing")
if "Finalization detail:" not in text:
    raise SystemExit("ABORT: V18 close diagnostic marker missing")

target.write_text(text, encoding="utf-8", newline="\n")

# Re-read and verify the actual artifact.
created = target.read_text(encoding="utf-8")
ast.parse(created, filename=str(target))

print("V19_CREATED=YES")
print("V18_SHA256=" + sha256(source))
print("V19_SHA256=" + sha256(target))
print("V19_BYTES=" + str(target.stat().st_size))
print("OWNER_CLASS_COUNT=" + str(len(owner_classes)))
print("LEASE_CLASS_COUNT=" + str(len(lease_classes)))
print("BORROW_YIELDS_LEASE=YES")
print("BORROW_YIELDS_RAW_HANDLE=NO")
print("CLOSE_METHOD_AST_UNCHANGED=YES")
print("V18_BORROW_CLEANUP_MARKERS=PRESENT")
print("V19_SYNTAX=PASS")
