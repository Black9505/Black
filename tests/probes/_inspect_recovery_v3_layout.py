import tempfile
import importlib.util
import inspect
from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")
spec = importlib.util.spec_from_file_location("recovery_v3_inspect", source)
v3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v3)

print("=== CREATE_CASE SOURCE ===")
print(inspect.getsource(v3.create_case))

print("\n=== WRITE_JOURNAL SOURCE ===")
print(inspect.getsource(v3.write_journal))

print("\n=== RECOVER SIGNATURE ===")
print(inspect.signature(v3.recover))

print("\n=== REAL CASE DIRECTORY LAYOUT ===")
root = Path(tempfile.mkdtemp(prefix="BLACK_RECOVERY_V5_LAYOUT_"))
case = v3.create_case(root, "layout_probe")

print("CREATE_CASE_RETURN_TYPE:", type(case).__name__)
print("CREATE_CASE_RETURN_VALUE:", repr(case))

case_path = Path(case)
print("CASE_PATH_EXISTS:", case_path.exists())
print("CASE_PATH_IS_DIR:", case_path.is_dir())

if case_path.exists():
    for item in sorted(case_path.rglob("*")):
        if item.is_file():
            print("FILE:", item.relative_to(case_path), "SIZE:", item.stat().st_size)
        elif item.is_dir():
            print("DIR:", item.relative_to(case_path))

print("LAYOUT_ROOT_PRESERVED:", root)
