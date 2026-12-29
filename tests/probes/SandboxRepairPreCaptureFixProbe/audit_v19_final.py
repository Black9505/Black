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
    if len(matches) != 1:
        raise AssertionError(f"Expected exactly one class {name}, found {len(matches)}")
    return matches[0]

def find_method(cls, name):
    matches = [
        node for node in cls.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == name
    ]
    if len(matches) != 1:
        raise AssertionError(f"Expected exactly one method {name}, found {len(matches)}")
    return matches[0]

def dump(node):
    return ast.dump(node, include_attributes=False)

checks = []

def check(name, fn):
    try:
        result = fn()
        checks.append((name, True, result))
        print("PASS:", name, "-", result)
    except BaseException as exc:
        checks.append((name, False, repr(exc)))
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
    close18 = find_method(owner18, "close")
    close19 = find_method(owner19, "close")
    assert dump(close18) == dump(close19), "close() AST differs"
    return "V19 close() AST exactly matches V18"

def check_borrow_yields_lease():
    borrow = find_method(owner19, "borrow")
    yields = [n for n in ast.walk(borrow) if isinstance(n, ast.Yield)]
    assert len(yields) == 1, f"Expected one yield, found {len(yields)}"
    assert isinstance(yields[0].value, ast.Name), "Yield is not a simple name"
    assert yields[0].value.id == "lease", f"Yielded {ast.dump(yields[0].value)}"
    return "borrow() yields lease, not the raw handle"

def check_no_public_handle_property():
    names = {
        node.name for node in owner19.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    assert "handle" not in names, "Public handle() method exists"
    assert not any(
        isinstance(node, ast.Name) and node.id == "handle"
        for node in ast.walk(owner19)
    ), "Unexpected bare handle identifier found in owner class"
    return "No public handle property or method detected"

def check_lease_structure():
    slots = [
        node for node in lease19.body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "__slots__" for t in node.targets)
    ]
    assert slots, "Lease __slots__ missing"
    invoke = find_method(lease19, "invoke")
    deactivate = find_method(lease19, "_deactivate")
    assert invoke and deactivate
    return "Lease has slots, invoke(), and _deactivate()"

def check_registry():
    init = find_method(owner19, "__init__")
    calls = [
        n for n in ast.walk(init)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Name)
        and n.func.id == "MappingProxyType"
    ]
    assert calls, "MappingProxyType registry wrapper not detected"
    return "Operation registry is wrapped in MappingProxyType"

def check_raw_handle_boundary():
    invoke = find_method(lease19, "invoke")
    attrs = [
        n.attr for n in ast.walk(invoke)
        if isinstance(n, ast.Attribute)
    ]
    assert "_handle" in attrs, "Adapter dispatch no longer references owner handle"
    assert "operation" in attrs, "Operation dispatch structure not detected"
    return "Raw HANDLE is passed internally to registered adapter; Python boundary is not a security boundary"

def check_thread_and_expiry_guards():
    invoke = find_method(lease19, "invoke")
    source = dump(invoke)
    assert "__active" in source, "Lease active-state check missing"
    assert "__thread_id" in source, "Thread binding check missing"
    assert "get_ident" in source, "Current thread identity check missing"
    return "invoke() contains active-state and creating-thread checks"

print("===== V19 FINAL STATIC AUDIT =====")
check("V18/V19 SHA-256 pins", check_hashes)
check("close() AST identity", check_close_identical)
check("borrow() lease yield", check_borrow_yields_lease)
check("No public handle property", check_no_public_handle_property)
check("Lease structure", check_lease_structure)
check("Immutable operation registry", check_registry)
check("Raw HANDLE adapter boundary", check_raw_handle_boundary)
check("Lease expiry/thread guards", check_thread_and_expiry_guards)

print()
print("===== SUMMARY =====")
passed = sum(1 for _, ok, _ in checks if ok)
failed = len(checks) - passed
print(f"RESULT: {passed}/{len(checks)} PASS; {failed} FAIL")
print("V18_SHA256=" + sha(v18_path))
print("V19_SHA256=" + sha(v19_path))

if failed:
    raise SystemExit(1)
