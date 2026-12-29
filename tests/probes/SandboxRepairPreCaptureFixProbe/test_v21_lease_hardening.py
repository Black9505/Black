import importlib.util
import threading
from pathlib import Path

source = Path(__file__).with_name(
    "native_handle_owner_lease_universal_v21_candidate.py"
)
spec = importlib.util.spec_from_file_location("v20_hardening", source)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

Owner = module.NativeHandleOwner
Lease = module.NativeHandleLease

passed = 0
failed = 0

def check(name, fn):
    global passed, failed
    try:
        fn()
        passed += 1
        print("PASS:", name)
    except BaseException as exc:
        failed += 1
        print("FAIL:", name, type(exc).__name__, repr(exc))

def test_direct_constructor_rejected():
    owner = Owner(12345, lambda h: None, {"inspect": lambda h: h})
    try:
        Lease(owner, threading.get_ident())
    except RuntimeError:
        return
    raise AssertionError("Direct lease construction unexpectedly succeeded")

def test_valid_owner_lease():
    owner = Owner(12345, lambda h: None, {"inspect": lambda h: h})
    with owner.borrow() as lease:
        assert lease.invoke("inspect") == 12345
        assert owner.active_borrows == 1
    assert owner.active_borrows == 0

def test_lease_expires_after_context():
    owner = Owner(12345, lambda h: None, {"inspect": lambda h: h})
    with owner.borrow() as lease:
        pass
    try:
        lease.invoke("inspect")
    except RuntimeError:
        return
    raise AssertionError("Expired lease remained usable")

def test_token_constructed_lease_rejected_without_active_borrow():
    owner = Owner(12345, lambda h: None, {"inspect": lambda h: h})
    forged = Lease(
        owner,
        threading.get_ident(),
        _creation_token=module._LEASE_CREATION_TOKEN,
    )
    try:
        forged.invoke("inspect")
    except RuntimeError:
        return
    raise AssertionError("Lease without active borrow was accepted")

check("direct constructor rejected", test_direct_constructor_rejected)
check("owner-issued lease works", test_valid_owner_lease)
check("lease expires after context", test_lease_expires_after_context)
check(
    "token-created lease rejected without active borrow",
    test_token_constructed_lease_rejected_without_active_borrow,
)

print(f"RESULT: {passed}/4 PASS; {failed} FAIL")
if failed:
    raise SystemExit(1)
