import ast
import hashlib
from pathlib import Path

root = Path(__file__).parent
v18_path = root / "native_handle_owner_lease_hardened_v18_candidate.py"
v19_path = root / "native_handle_owner_lease_universal_v19_candidate.py"

EXPECTED_V18 = "b339833c58122bf648f1b0c4c5f4e8dee0dd6fb51bbf6335f5b35e68743c293f"
EXPECTED_V19 = "b0b804c4002b14946e9ffb404b8ae6facb927b20228d33bd11263b9e2cf461ef"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def parse(path):
    return ast.parse(path.read_text(encoding="utf-8-sig"))

def find_class(tree, name):
    matches = [
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == name
    ]
    assert len(matches) == 1, f"{name}: expected one class, found {len(matches)}"
    return matches[0]

def find_method(cls, name):
    matches = [
        node for node in cls.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == name
    ]
    assert len(matches) == 1, f"{name}: expected one method, found {len(matches)}"
    return matches[0]

def dump(node):
    return ast.dump(node, include_attributes=False)

checks = []

def check(name, fn):
    try:
        result = fn()
        checks.append(True)
        print("PASS:", name, "-", result)
    except BaseException as exc:
        checks.append(False)
        print("FAIL:", name, "-", type(exc).__name__, repr(exc))

tree18 = parse(v18_path)
tree19 = parse(v19_path)

owner18 = find_class(tree18, "NativeHandleOwner")
owner19 = find_class(tree19, "NativeHandleOwner")
lease19 = find_class(tree19, "NativeHandleLease")

def check_hashes():
    h18, h19 = sha(v18_path), sha(v19_path)
    assert h18 == EXPECTED_V18, f"V18 hash mismatch: {h18}"
    assert h19 == EXPECTED_V19, f"V19 hash mismatch: {h19}"
    return f"V18={h18}; V19={h19}"

def check_close_identical():
    assert dump(find_method(owner18, "close")) == dump(find_method(owner19, "close"))
    return "close() AST exactly matches V18"

def check_borrow_yields_lease():
    borrow = find_method(owner19, "borrow")
    yields = [n for n in ast.walk(borrow) if isinstance(n, ast.Yield)]
    assert len(yields) == 1
    assert isinstance(yields[0].value, ast.Name)
    assert yields[0].value.id == "lease"
    return "borrow() yields the lease variable"

def check_no_public_handle_property():
    for node in owner19.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        assert node.name != "handle", "Public handle() method found"
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Name):
                assert decorator.id != "property" or node.name != "handle"
            elif isinstance(decorator, ast.Attribute):
                assert not (
                    decorator.attr == "property" and node.name == "handle"
                )
    return "No public handle() method or handle property found"

def check_lease_structure():
    slots = [
        n for n in lease19.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "__slots__" for t in n.targets)
    ]
    assert slots, "__slots__ missing"
    find_method(lease19, "invoke")
    find_method(lease19, "_deactivate")
    return "Lease has __slots__, invoke(), and _deactivate()"

def check_registry():
    init = find_method(owner19, "__init__")
    found = any(
        isinstance(n, ast.Call)
        and isinstance(n.func, ast.Name)
        and n.func.id == "MappingProxyType"
        for n in ast.walk(init)
    )
    assert found, "MappingProxyType not found in __init__"
    return "Adapter registry is wrapped in MappingProxyType"

def check_adapter_dispatch():
    invoke = find_method(lease19, "invoke")
    nodes = list(ast.walk(invoke))

    # Find: owner._operations[operation_name]
    registry_lookup = any(
        isinstance(n, ast.Subscript)
        and isinstance(n.value, ast.Attribute)
        and isinstance(n.value.value, ast.Name)
        and n.value.value.id == "owner"
        and n.value.attr == "_operations"
        for n in nodes
    )
    assert registry_lookup, "No owner._operations[...] adapter lookup found"

    # Find: operation(owner._handle, *args, **kwargs)
    adapter_call = any(
        isinstance(n, ast.Call)
        and isinstance(n.func, ast.Name)
        and n.func.id == "operation"
        and len(n.args) >= 1
        and isinstance(n.args[0], ast.Attribute)
        and isinstance(n.args[0].value, ast.Name)
        and n.args[0].value.id == "owner"
        and n.args[0].attr == "_handle"
        for n in nodes
    )
    assert adapter_call, "No adapter call with owner._handle found"
    return "Registered adapter is looked up and called with owner._handle"

def check_thread_and_expiry_guards():
    invoke = find_method(lease19, "invoke")
    source = dump(invoke)
    for token in ("__active", "__thread_id", "get_ident"):
        assert token in source, f"Missing guard token: {token}"
    return "Active-state and creating-thread checks are present"

print("===== V19 CORRECTED STATIC AUDIT =====")
check("V18/V19 SHA-256 pins", check_hashes)
check("close() AST identity", check_close_identical)
check("borrow() yields lease", check_borrow_yields_lease)
check("No public handle property", check_no_public_handle_property)
check("Lease structure", check_lease_structure)
check("Immutable adapter registry", check_registry)
check("Adapter dispatch structure", check_adapter_dispatch)
check("Lease expiry/thread guards", check_thread_and_expiry_guards)

passed = sum(checks)
failed = len(checks) - passed

print()
print(f"RESULT: {passed}/{len(checks)} PASS; {failed} FAIL")
print("V18_SHA256=" + sha(v18_path))
print("V19_SHA256=" + sha(v19_path))

if failed:
    raise SystemExit(1)
