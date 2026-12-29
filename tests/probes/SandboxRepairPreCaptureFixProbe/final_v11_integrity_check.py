import hashlib
from pathlib import Path

files = {
    "PRODUCTION": (
        Path(r"D:\BLACK_AI_DEV_TEAM\app\core\repair_patch.py"),
        "c2560e41a25ea0c1f5725b6cff43d023ecd46ab6cdeb705a1ad362a10a2f36c5",
    ),
    "V10": (
        Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\repair_patch_acl_lazy_v10_experimental.py"),
        "e5f0b95f86f30a8bfe012c00bc3e4b4edf4c29a15b2207495f652f57166fc7bd",
    ),
    "V11": (
        Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\repair_patch_acl_lazy_v11_experimental.py"),
        "3a9403ed2eaedcde253a2efc8524e0677ab992945c1c67186f934aa7b55000c7",
    ),
}

failed = False

for name, (path, expected) in files.items():
    if not path.is_file():
        print(f"{name}: MISSING — {path}")
        failed = True
        continue

    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    ok = actual == expected
    print(f"{name}: {'PASS' if ok else 'FAIL'}")
    print(f"  SHA256: {actual}")
    if not ok:
        print(f"  EXPECTED: {expected}")
        failed = True

v11_path = files["V11"][0]
try:
    source = v11_path.read_text(encoding="utf-8-sig")
    compile(source, str(v11_path), "exec")
    print("V11 SYNTAX: PASS")
except Exception as exc:
    print(f"V11 SYNTAX: FAIL — {type(exc).__name__}: {exc}")
    failed = True

print("FINAL INTEGRITY:", "FAIL" if failed else "ALL CHECKS PASSED")
raise SystemExit(1 if failed else 0)
