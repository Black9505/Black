import importlib.util
import inspect
from pathlib import Path

path = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3_terminated.py")

spec = importlib.util.spec_from_file_location("terminated_v3_writer_audit", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

print("TERMINATED_V3_JOURNAL_WRITER_AUDIT")
print("SOURCE:", path)

for name in ("write_journal", "load_journal", "recover"):
    obj = getattr(module, name)
    print("\n" + "=" * 70)
    print("FUNCTION:", name)
    print(inspect.getsource(obj))

print("\nSOURCE_MODIFIED: NO")
print("PRODUCTION_MODIFIED: NO")
