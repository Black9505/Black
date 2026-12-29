from pathlib import Path
import importlib.util
import inspect

root = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests")

v3_path = root / "_repair_recovery_v3.py"
probe_path = root / "_repair_recovery_v5_buffer_probe.py"

print("V5 BUFFER IMPLEMENTATION COMPARISON")

print("\n===== V3 MODULE: FIRST 220 LINES =====")
lines = v3_path.read_text(encoding="utf-8-sig").splitlines()
for i, line in enumerate(lines[:220], 1):
    print(f"{i:04d}: {line}")

print("\n===== BUFFER PROBE: COMPLETE SOURCE =====")
probe_lines = probe_path.read_text(encoding="utf-8-sig").splitlines()
for i, line in enumerate(probe_lines, 1):
    print(f"{i:04d}: {line}")

print("\n===== V3 RENAME FUNCTION =====")
spec = importlib.util.spec_from_file_location("v3_compare", v3_path)
v3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v3)
print(inspect.getsource(v3.rename_by_handle_no_replace))

print("\nCOMPARISON_COMPLETE")
