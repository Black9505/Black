import sys
import shutil
import tempfile
import subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parent
V6 = BASE / "repair_patch_acl_lazy_v6_experimental.py"

TESTS = [
    "test_apply_rollback_protected_sddl_lazy_v4.py",
    "test_apply_rollback_sddl_acl_lazy_v4.py",
    "test_atomic_localfree_lazy_v4.py",
    "test_create_acl_inheritance_rollback_lazy_v4.py",
    "test_localfree_lazy_v4.py",
    "test_precapture_failure_acl_variant_lazy_v4.py",
    "test_repair_patch_apply_integration_acl_variant_lazy_v4.py",
    "test_repair_patch_external_tamper_acl_variant_lazy_v4.py",
    "test_rollback_identity_acl_variant_lazy_v4.py",
    "test_v6_keyboardinterrupt_acl_rollback.py",
]

if not V6.is_file():
    raise SystemExit(f"V6 MODULE MISSING: {V6}")

stage = Path(tempfile.mkdtemp(prefix="_V6_REGRESSION_ISOLATED_", dir=BASE))
passed = 0
failed = []

try:
    # Legacy test imports resolve to V6 in the isolated staging directory.
    shutil.copy2(V6, stage / "repair_patch_acl_lazy_v4_localfree_experimental.py")
    shutil.copy2(V6, stage / "repair_patch_acl_lazy_v6_experimental.py")

    old_absolute = str(
        BASE / "repair_patch_acl_lazy_v4_localfree_experimental.py"
    )

    for name in TESTS:
        source = BASE / name
        if not source.is_file():
            failed.append((name, f"TEST FILE MISSING: {source}"))
            print(f"\n===== FAIL: {name} — FILE MISSING =====", flush=True)
            continue

        destination = stage / name
        content = source.read_text(encoding="utf-8-sig")
        content = content.replace(old_absolute, str(
            stage / "repair_patch_acl_lazy_v4_localfree_experimental.py"
        ))
        destination.write_text(content, encoding="utf-8")

    print(f"ISOLATED STAGE: {stage}", flush=True)
    print("TEST MODULE: V6 copied under legacy import name", flush=True)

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

    print("\n========== V6 REGRESSION SUMMARY ==========", flush=True)
    print(f"PASSED: {passed}/{len(TESTS)}", flush=True)
    print(f"FAILED: {len(failed)}", flush=True)

    for name, reason in failed:
        print(f"FAIL DETAIL: {name}: {reason}", flush=True)

    if failed:
        raise SystemExit(1)

    print("RESULT: ALL V6 REGRESSION TESTS PASSED", flush=True)

finally:
    shutil.rmtree(stage, ignore_errors=True)
    print("ISOLATED STAGING DIRECTORY CLEANED", flush=True)
