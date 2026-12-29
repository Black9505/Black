import sys
import shutil
import tempfile
import subprocess
from pathlib import Path

BASE = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe")
V11 = BASE / "repair_patch_acl_lazy_v11_experimental.py"

TESTS = [
    "test_acl_replace_lock_v10.py",
    "test_apply_rollback_protected_sddl_lazy_v4_v10.py",
    "test_apply_rollback_sddl_acl_lazy_v4_v10.py",
    "test_atomic_localfree_lazy_v4_v10.py",
    "test_create_acl_inheritance_rollback_lazy_v4_v10.py",
    "test_localfree_lazy_v4_v10.py",
    "test_multifile_acl_rollback_v10.py",
    "test_precapture_failure_acl_variant_lazy_v4_v10.py",
    "test_repair_patch_apply_integration_acl_variant_lazy_v4_v10.py",
    "test_repair_patch_external_tamper_acl_variant_lazy_v4_v10.py",
    "test_rollback_identity_acl_variant_lazy_v4_v10.py",
    "test_v6_keyboardinterrupt_acl_rollback_v10.py",
]

if not V11.is_file():
    raise SystemExit(f"V11 MODULE MISSING: {V11}")

stage = Path(tempfile.mkdtemp(prefix="_V11_REGRESSION_ISOLATED_", dir=BASE))
passed = 0
failed = []

try:
    shutil.copy2(V11, stage / V11.name)

    for name in TESTS:
        source = BASE / name
        if not source.is_file():
            failed.append((name, "TEST FILE MISSING"))
            print(f"\n===== FAIL: {name} — FILE MISSING =====", flush=True)
            continue

        content = source.read_text(encoding="utf-8-sig")
        content = content.replace(str(BASE), str(stage))
        content = content.replace(
            "repair_patch_acl_lazy_v10_experimental.py",
            "repair_patch_acl_lazy_v11_experimental.py",
        )
        (stage / name).write_text(content, encoding="utf-8")

    print(f"ISOLATED STAGE: {stage}", flush=True)
    print("TEST MODULE: V11", flush=True)

    for name in TESTS:
        test_path = stage / name
        if not test_path.is_file():
            continue

        print(f"\n===== RUN: {name} =====", flush=True)
        result = subprocess.run(
            [sys.executable, str(test_path)],
            cwd=str(stage),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

        if result.stdout:
            print(result.stdout.rstrip(), flush=True)
        if result.stderr:
            print("STDERR:", result.stderr.rstrip(), flush=True)

        if result.returncode == 0:
            passed += 1
            print(f"===== PASS: {name} =====", flush=True)
        else:
            failed.append((name, f"exit code {result.returncode}"))
            print(f"===== FAIL: {name} =====", flush=True)

    print("\n========== V11 REGRESSION SUMMARY ==========", flush=True)
    print(f"PASSED: {passed}/{len(TESTS)}", flush=True)
    print(f"FAILED: {len(failed)}", flush=True)

    for name, reason in failed:
        print(f"FAIL DETAIL: {name}: {reason}", flush=True)

    if failed:
        raise SystemExit(1)

    print("RESULT: ALL V11 REGRESSION TESTS PASSED", flush=True)

finally:
    shutil.rmtree(stage, ignore_errors=True)
    print("ISOLATED STAGING DIRECTORY CLEANED", flush=True)
