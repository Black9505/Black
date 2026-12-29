import ast
from pathlib import Path

path = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23_recovery_hardening_candidate.py"
)
source = path.read_text(encoding="utf-8-sig")
lines = source.splitlines()
tree = ast.parse(source)

def show(title, start, end):
    print(f"\n===== {title}: {start}-{end} =====")
    for n in range(start, min(end, len(lines)) + 1):
        print(f"{n:04d}: {lines[n-1]}")

# Imports and kernel32 initialization.
for i, line in enumerate(lines):
    if "_NATIVE_KERNEL32 =" in line or "WinDLL(" in line:
        show("KERNEL32 INITIALIZATION", max(1, i - 12), min(len(lines), i + 20))

# Complete path-chain helper.
for i, line in enumerate(lines):
    if line.startswith("def _reject_reparse_chain"):
        show("COMPLETE PATH CHAIN HELPER", i + 1, i + 100)
        break

# Native lock helper and native declarations.
for i, line in enumerate(lines):
    if line.startswith("def _open_native_transaction_lock_fd"):
        show("NATIVE LOCK HELPER", i + 1, i + 75)
        break

# Create and discover entry points.
for i, line in enumerate(lines):
    if line.startswith("    def create("):
        show("CREATE", i + 1, i + 58)
        break

for i, line in enumerate(lines):
    if line.startswith("    @classmethod") and i + 1 < len(lines) and "def discover" in lines[i + 1]:
        show("DISCOVER", i + 1, min(len(lines), i + 48))
        break

print("\nWINAPI REVIEW COMPLETE")
