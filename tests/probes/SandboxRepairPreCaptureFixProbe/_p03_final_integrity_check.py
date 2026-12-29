import hashlib
import sys
from pathlib import Path

root = Path(sys.argv[1])

checks = [
    (
        "P0.3 HARDENING CANDIDATE",
        root / "durable_journal_v23_recovery_hardening_candidate.py",
        "3f2f63e779dce07486cf7eca90c02aa18dd5010b608481732406fe3596167c9f",
    ),
    (
        "P0.2 BACKUP",
        root / "durable_journal_v23_recovery_hardening_candidate.p02_before_patch.py",
        "8F49BCD41DEBEBE85B866B6C795CB307B092F46BC80C31D3A73EAE491E613C22",
    ),
    (
        "PRODUCTION repair_patch.py",
        Path(r"D:\BLACK_AI_DEV_TEAM\app\core\repair_patch.py"),
        "55BFB9741B838C0427F7BD4246F38A0A3FC4C7FDDEE91BD580CC34E9E8DB5384",
    ),
    (
        "ORIGINAL V23 IMPLEMENTATION",
        root / "durable_journal_v23.py",
        "8AD37762C842C0048D8D7856E7E67E29CA41BDF164CC7677F0D9D34A4F73DE09",
    ),
    (
        "REFERENCE INTEGRATION CANDIDATE",
        root / "durable_journal_v23_native_candidate.py",
        "476BA5643ACE52BBB9C8F7C118C2D10F45017C392E7E0B40045392DFDC1BA474",
    ),
]

failed = []

for label, path, expected in checks:
    if not path.is_file():
        print(label, "MISSING:", path)
        failed.append(label)
        continue

    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    matched = actual.lower() == expected.lower()

    print(label)
    print("  PATH:", path)
    print("  SHA256:", actual)
    print("  EXPECTED:", expected)
    print("  RESULT:", "PASS" if matched else "MISMATCH")

    if not matched:
        failed.append(label)

if failed:
    print("INTEGRITY CHECK: FAILED")
    print("FAILED ITEMS:", failed)
    raise SystemExit(1)

print("ALL FIVE FILE HASHES MATCH: PASS")
print("P0.3 FINAL INTEGRITY CHECK: PASS")
