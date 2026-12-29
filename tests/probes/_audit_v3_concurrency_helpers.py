import importlib.util
import inspect
from pathlib import Path

path = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3_terminated.py")

spec = importlib.util.spec_from_file_location("v3_concurrency_audit", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

print("V3_CONCURRENCY_HELPERS_AUDIT")
print("SOURCE:", path)

for name in (
    "create_case",
    "run_child",
    "child_main",
    "write_journal",
    "recover",
):
    obj = getattr(module, name, None)

    print("\n" + "=" * 75)
    print("FUNCTION:", name)

    if obj is None:
        print("NOT_FOUND")
        continue

    print(inspect.getsource(obj))

print("\nSOURCE_MODIFIED: NO")
print("PRODUCTION_MODIFIED: NO")
