import os
import tempfile
from pathlib import Path

from _v18_owned_create_handle import OwnedCreateHandle


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def test_create_write_read_and_identity():
    with tempfile.TemporaryDirectory(prefix="v18_handle_basic_") as temp:
        target = Path(temp) / "owned.bin"
        payload = b"V18 HANDLE TEST PAYLOAD"

        owned = OwnedCreateHandle(target)
        try:
            identity = owned.identity()
            require(len(identity) == 3, "Unexpected identity shape")

            owned.write_all(payload)
            owned.flush()

            require(owned.read_all() == payload, "Handle read mismatch")
            require(target.exists(), "Created path missing")

            print("TEST 1: PASS - create, identity, write, flush, read")
        finally:
            owned.close()

        require(owned.handle is None, "Handle reference not cleared")
        require(target.read_bytes() == payload, "Closed file content mismatch")


def test_exclusive_creation():
    with tempfile.TemporaryDirectory(prefix="v18_handle_exclusive_") as temp:
        target = Path(temp) / "existing.bin"
        target.write_bytes(b"DO NOT REPLACE")

        try:
            OwnedCreateHandle(target)
        except OSError:
            pass
        else:
            raise AssertionError("CREATE_NEW replaced an existing file")

        require(target.read_bytes() == b"DO NOT REPLACE",
                "Existing file content changed")

        print("TEST 2: PASS - CREATE_NEW preserves existing destination")


def test_external_path_operations_blocked():
    with tempfile.TemporaryDirectory(prefix="v18_handle_lock_") as temp:
        target = Path(temp) / "locked.bin"
        replacement = Path(temp) / "replacement.bin"
        replacement.write_bytes(b"REPLACEMENT")

        owned = OwnedCreateHandle(target)
        payload = b"OWNED CONTENT"

        try:
            owned.write_all(payload)
            owned.flush()

            write_blocked = False
            try:
                with target.open("r+b") as stream:
                    stream.write(b"EXTERNAL")
            except OSError:
                write_blocked = True

            require(write_blocked, "External in-place write was not blocked")

            unlink_blocked = False
            try:
                target.unlink()
            except OSError:
                unlink_blocked = True

            require(unlink_blocked, "External unlink was not blocked")

            replace_blocked = False
            try:
                os.replace(replacement, target)
            except OSError:
                replace_blocked = True

            require(replace_blocked, "External replace was not blocked")
            require(replacement.read_bytes() == b"REPLACEMENT",
                    "Replacement source was damaged")
            require(owned.read_all() == payload,
                    "Owned content changed after external attempts")

            print("TEST 3: PASS - external write, unlink and replace blocked")
        finally:
            owned.close()


def test_handle_based_delete():
    with tempfile.TemporaryDirectory(prefix="v18_handle_delete_") as temp:
        target = Path(temp) / "delete.bin"
        owned = OwnedCreateHandle(target)

        owned.write_all(b"DELETE THROUGH HANDLE")
        owned.flush()
        owned.mark_delete()
        owned.close()

        require(not target.exists(), "Delete-marked file still exists")

        print("TEST 4: PASS - handle-based delete")


def test_close_failure_retains_reference():
    with tempfile.TemporaryDirectory(prefix="v18_handle_close_") as temp:
        target = Path(temp) / "close.bin"
        owned = OwnedCreateHandle(target)

        original_api = owned._api()
        original_close = original_api.CloseHandle

        class FakeAPI:
            def __getattr__(self, name):
                return getattr(original_api, name)

            @staticmethod
            def CloseHandle(handle):
                ctypes_error = 5
                import ctypes
                ctypes.set_last_error(ctypes_error)
                return 0

        try:
            owned.__class__._kernel32 = FakeAPI()

            old_handle = owned.handle
            try:
                owned.close()
            except OSError:
                pass
            else:
                raise AssertionError("Injected CloseHandle failure ignored")

            require(owned.handle == old_handle,
                    "Handle reference cleared after failed CloseHandle")

            print("TEST 5: PASS - failed CloseHandle retains handle reference")
        finally:
            owned.__class__._kernel32 = original_api
            owned.close()


tests = [
    test_create_write_read_and_identity,
    test_exclusive_creation,
    test_external_path_operations_blocked,
    test_handle_based_delete,
    test_close_failure_retains_reference,
]

failures = []

for test in tests:
    try:
        test()
    except BaseException as exc:
        failures.append((test.__name__, exc))
        print("FAIL:", test.__name__, repr(exc))

print()
print("========== V18 HANDLE TEST SUMMARY ==========")
print("Passed:", len(tests) - len(failures))
print("Failed:", len(failures))

if failures:
    for name, exc in failures:
        print("FAILURE DETAIL:", name, repr(exc))
    raise SystemExit(1)

print("ALL V18 HANDLE TESTS PASSED")
