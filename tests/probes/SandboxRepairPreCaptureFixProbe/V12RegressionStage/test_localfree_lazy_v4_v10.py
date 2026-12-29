
import ctypes
import importlib.util
from pathlib import Path

MODULE_PATH = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\V12RegressionStage\repair_patch_acl_lazy_v10_experimental.py")

spec = importlib.util.spec_from_file_location("repair_patch_lazy_v4_tested", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def make_api(get_result=0, set_result=0, free_result=None, free_exception=None):
    calls = {"free": 0}

    def get_named(*args):
        descriptor_pointer = ctypes.cast(
            args[7], ctypes.POINTER(ctypes.c_void_p)
        )
        descriptor_pointer[0] = ctypes.c_void_p(0x1234)
        return get_result

    def set_named(*args):
        return set_result

    def get_control(*args):
        return 1

    def local_free(pointer):
        calls["free"] += 1
        if free_exception is not None:
            raise free_exception
        return free_result

    module._load_win32_api = lambda: (
        get_named,
        set_named,
        get_control,
        local_free,
    )
    return calls


def check(condition, message):
    if not condition:
        raise AssertionError(message)


# 1. Successful ACL copy + LocalFree returns NULL.
calls = make_api(free_result=None)
result = module.copy_owner_group_dacl("source", "destination")
check(result is None, "Normal success returned unexpected value")
check(calls["free"] == 1, "LocalFree must be called exactly once")
print("PASS 1: successful ACL copy + successful LocalFree")


# 2. Successful ACL copy + LocalFree returns non-NULL.
calls = make_api(free_result=0x5678)
try:
    module.copy_owner_group_dacl("source", "destination")
except OSError as exc:
    check("0x5678" in str(exc), "Cleanup error must include returned pointer")
else:
    raise AssertionError("LocalFree failure was silently ignored")
check(calls["free"] == 1, "LocalFree must be called exactly once")
print("PASS 2: LocalFree non-NULL result raises cleanup error")


# 3. SetNamedSecurityInfoW fails and LocalFree also fails.
calls = make_api(set_result=5, free_result=0x5678)
try:
    module.copy_owner_group_dacl("source", "destination")
except OSError as exc:
    check(exc.args[0] == 5, "Primary ACL error must remain intact")
    notes = getattr(exc, "__notes__", [])
    check(
        any("LocalFree" in note and "0x5678" in note for note in notes),
        "Secondary cleanup failure must be attached as an exception note",
    )
else:
    raise AssertionError("Expected primary SetNamedSecurityInfoW error")
check(calls["free"] == 1, "LocalFree must be called exactly once")
print("PASS 3: primary ACL error preserved; cleanup failure attached")


# 4. GetNamedSecurityInfoW fails after returning a descriptor.
calls = make_api(get_result=5, free_result=0x5678)
try:
    module.copy_owner_group_dacl("source", "destination")
except OSError as exc:
    check(exc.args[0] == 5, "Primary GetNamedSecurityInfoW error was replaced")
    notes = getattr(exc, "__notes__", [])
    check(
        any("LocalFree" in note for note in notes),
        "Cleanup failure note is missing",
    )
else:
    raise AssertionError("Expected primary GetNamedSecurityInfoW error")
check(calls["free"] == 1, "Descriptor must be freed exactly once")
print("PASS 4: GetNamedSecurityInfoW error preserved during cleanup failure")


# 5. LocalFree itself raises an exception after successful ACL copy.
calls = make_api(free_exception=RuntimeError("mock LocalFree exception"))
try:
    module.copy_owner_group_dacl("source", "destination")
except RuntimeError as exc:
    check("mock LocalFree exception" in str(exc), "Unexpected cleanup exception")
else:
    raise AssertionError("LocalFree exception was silently ignored")
check(calls["free"] == 1, "LocalFree must be called exactly once")
print("PASS 5: LocalFree exception propagated after successful ACL copy")

print("ALL 5 TESTS PASSED")


# 6. KeyboardInterrupt from LocalFree must not be swallowed.
calls = make_api(free_exception=KeyboardInterrupt())
try:
    module.copy_owner_group_dacl("source", "destination")
except KeyboardInterrupt:
    pass
else:
    raise AssertionError("KeyboardInterrupt was swallowed")
check(calls["free"] == 1, "LocalFree must be called exactly once")
print("PASS 6: KeyboardInterrupt is not swallowed")
