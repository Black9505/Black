import importlib.util
import tempfile
from pathlib import Path
import ctypes

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\V12RegressionStage\repair_patch_acl_lazy_v10_experimental.py"
)

spec = importlib.util.spec_from_file_location("repair_patch_v4_atomic_test_fixed", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

real_copy_acl = module.copy_owner_group_dacl
checks = {"replace": 0, "free": 0}


with tempfile.TemporaryDirectory(prefix="black_localfree_v4_") as directory:
    root = Path(directory)
    target = root / "target.bin"

    original = b"ORIGINAL_CONTENT_MUST_SURVIVE"
    replacement = b"REPLACEMENT_MUST_NOT_APPEAR"

    target.write_bytes(original)
    original_hash = module.RepairPatch._file_hash(target)

    def fake_copy_acl(source, destination):
        def get_named(*args):
            descriptor = ctypes.cast(
                args[7], ctypes.POINTER(ctypes.c_void_p)
            )
            descriptor[0] = ctypes.c_void_p(0x1234)
            return 0

        def set_named(*args):
            return 0

        def get_control(*args):
            return 1

        def failed_local_free(pointer):
            checks["free"] += 1
            return 0x5678

        module._load_win32_api = lambda: (
            get_named,
            set_named,
            get_control,
            failed_local_free,
        )

        # Call the original helper, not the patched module attribute.
        real_copy_acl(source, destination)

    module.copy_owner_group_dacl = fake_copy_acl

    real_replace = module.os.replace

    def tracked_replace(source, destination):
        checks["replace"] += 1
        return real_replace(source, destination)

    module.os.replace = tracked_replace

    try:
        module.RepairPatch._atomic_replace(target, replacement)
    except OSError as exc:
        assert "0x5678" in str(exc), repr(exc)
        print("PASS: LocalFree failure propagated from _atomic_replace")
    else:
        raise AssertionError("_atomic_replace unexpectedly succeeded")
    finally:
        module.os.replace = real_replace

    assert checks["free"] == 1, checks
    assert checks["replace"] == 0, checks
    assert target.read_bytes() == original
    assert module.RepairPatch._file_hash(target) == original_hash

    leftovers = list(root.glob(".black_repair_*.tmp"))
    assert leftovers == [], leftovers

    print("PASS: LocalFree called exactly once")
    print("PASS: os.replace was not called")
    print("PASS: original content and hash preserved")
    print("PASS: temporary file removed")
    print("ALL ATOMIC LOCALFREE CHECKS PASSED")
