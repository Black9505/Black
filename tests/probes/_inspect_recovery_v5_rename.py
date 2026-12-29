import tempfile
import inspect
import importlib.util
from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")
spec = importlib.util.spec_from_file_location("recovery_v3_inspect", source)
v3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v3)

print("=== RENAME FUNCTIONS ===")
for name, obj in inspect.getmembers(v3, inspect.isfunction):
    if "rename" in name.lower():
        print("\nFUNCTION:", name)
        print(inspect.getsource(obj))

print("\n=== RECOVER SOURCE ===")
print(inspect.getsource(v3.recover))

print("\n=== SEQUENTIAL RENAME REPRODUCTION ===")
with tempfile.TemporaryDirectory(prefix="BLACK_RECOVERY_V5_RENAME_") as temp:
    case = v3.create_case(Path(temp), "case")
    print("CASE:", case)

    try:
        result = v3.recover(case)
        print("RECOVERY_RESULT:", repr(result))
    except Exception as exc:
        print("RECOVERY_EXCEPTION:", repr(exc))

    print("\n=== ACTUAL FILE NAMES ===")
    for item in sorted(case.iterdir(), key=lambda p: repr(p.name)):
        print("NAME_REPR:", repr(item.name))
        print("NAME_UNICODE_ESCAPE:", item.name.encode("unicode_escape"))
        print("NAME_CODEPOINTS:", [hex(ord(c)) for c in item.name])
        print("IS_FILE:", item.is_file())
        if item.is_file():
            print("SIZE:", item.stat().st_size)

    expected = case / "patch.quarantine"
    print("\nEXPECTED_QUARANTINE_EXISTS:", expected.exists())
    print("EXPECTED_QUARANTINE_PATH:", repr(expected))

print("\nINSPECTION_FINISHED")
