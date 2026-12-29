import sys
import os
import time
import tempfile
import subprocess
import importlib.util
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
CORE = ROOT / "app" / "core"
CANDIDATE = ROOT / "tests" / "_auto_repair_registry_candidate.py"

sys.path.insert(0, str(CORE))

spec = importlib.util.spec_from_file_location(
    "auto_repair_registry_lifecycle_candidate", CANDIDATE
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

AutoRepairManager = module.AutoRepairManager
REGISTRY = module._WORKSPACE_OPERATION_REGISTRY


class ExplodingPendingManager(AutoRepairManager):
    def __init__(self, *args, **kwargs):
        self._pending_value = None
        self._explode_pending_read = False
        super().__init__(*args, **kwargs)

    @property
    def pending(self):
        if self._explode_pending_read:
            self._explode_pending_read = False
            raise RuntimeError("CONTROLLED_PENDING_READ_EXCEPTION")
        return self._pending_value

    @pending.setter
    def pending(self, value):
        self._pending_value = value


def make_manager(workspace, manager_class=AutoRepairManager):
    return manager_class(
        workspace_root=workspace,
        debugger=lambda role, prompt: "{}",
        backup_root=workspace.parent / "backups",
    )


def reserve_pending(manager):
    assert REGISTRY.begin_prepare(
        manager._registry_key, manager._registry_owner
    )
    REGISTRY.finish_prepare(
        manager._registry_key, manager._registry_owner, True
    )
    manager.pending = object()


def test_prepare_exception(workspace):
    first = make_manager(workspace)
    second = make_manager(workspace)

    def fail_prepare(*args, **kwargs):
        raise RuntimeError("CONTROLLED_PREPARE_EXCEPTION")

    first._prepare_impl = fail_prepare

    try:
        first.prepare("PROJECT_A")
        raise AssertionError("Prepare exception was not raised")
    except RuntimeError as exc:
        assert str(exc) == "CONTROLLED_PREPARE_EXCEPTION"

    second._prepare_impl = lambda *a, **k: {"status": "RETRY_OK"}
    result = second.prepare("PROJECT_A")
    assert result["status"] == "RETRY_OK"

    print("PREPARE_EXCEPTION_SLOT_RELEASE: PASS")


def test_cancel_exception(workspace):
    first = make_manager(workspace, ExplodingPendingManager)
    second = make_manager(workspace)

    reserve_pending(first)
    first._explode_pending_read = True

    try:
        first.cancel_pending()
        raise AssertionError("Cancel exception was not raised")
    except RuntimeError as exc:
        assert str(exc) == "CONTROLLED_PENDING_READ_EXCEPTION"

    # A different manager must not take ownership of the pending patch.
    assert not REGISTRY.begin_prepare(
        second._registry_key, second._registry_owner
    )

    # Original owner can retry cancellation.
    assert first.cancel_pending() is True

    assert REGISTRY.begin_prepare(
        second._registry_key, second._registry_owner
    )
    REGISTRY.finish_prepare(
        second._registry_key, second._registry_owner, False
    )

    print("CANCEL_EXCEPTION_SLOT_AND_OWNERSHIP: PASS")


def test_apply_exception(workspace):
    first = make_manager(workspace)
    second = make_manager(workspace)

    reserve_pending(first)
    calls = {"count": 0}

    def controlled_apply(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("CONTROLLED_APPLY_EXCEPTION")
        first.pending = None
        return {"status": "RETRY_OK"}

    first._apply_approved_impl = controlled_apply

    try:
        first.apply_approved("PROJECT_A", approved=True)
        raise AssertionError("Apply exception was not raised")
    except RuntimeError as exc:
        assert str(exc) == "CONTROLLED_APPLY_EXCEPTION"

    # Pending ownership must remain with the first manager.
    assert not REGISTRY.begin_apply(
        second._registry_key, second._registry_owner
    )

    result = first.apply_approved("PROJECT_A", approved=True)
    assert result["status"] == "RETRY_OK"

    # Once pending is cleared, another manager can prepare.
    second._prepare_impl = lambda *a, **k: {"status": "RETRY_OK"}
    assert second.prepare("PROJECT_A")["status"] == "RETRY_OK"

    print("APPLY_EXCEPTION_SLOT_AND_RETRY: PASS")


def test_process_termination(workspace):
    ready = workspace.parent / "worker_ready.txt"

    worker_code = r'''
import sys
import time
import importlib.util
from pathlib import Path

core, candidate, workspace, ready = sys.argv[1:5]
sys.path.insert(0, core)

spec = importlib.util.spec_from_file_location("crash_worker_candidate", candidate)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

registry = module._WORKSPACE_OPERATION_REGISTRY
key = str(Path(workspace).resolve()).casefold()

if not registry.begin_prepare(key, "crashed-process-owner"):
    raise SystemExit(21)

Path(ready).write_text("RESERVED", encoding="utf-8")

while True:
    time.sleep(1)
'''

    worker = subprocess.Popen(
        [
            sys.executable,
            "-c",
            worker_code,
            str(CORE),
            str(CANDIDATE),
            str(workspace),
            str(ready),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        deadline = time.time() + 15
        while time.time() < deadline and not ready.exists():
            if worker.poll() is not None:
                out, err = worker.communicate()
                raise AssertionError(
                    f"Worker exited before reserving slot: {out} {err}"
                )
            time.sleep(0.1)

        assert ready.exists(), "Worker did not reserve registry slot"

        worker.terminate()
        worker.wait(timeout=10)

        # A new interpreter has a fresh, process-local registry.
        new_process_code = r'''
import sys
import importlib.util
from pathlib import Path

core, candidate, workspace = sys.argv[1:4]
sys.path.insert(0, core)

spec = importlib.util.spec_from_file_location("fresh_process_candidate", candidate)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

registry = module._WORKSPACE_OPERATION_REGISTRY
key = str(Path(workspace).resolve()).casefold()

assert registry.begin_prepare(key, "fresh-process-owner")
registry.finish_prepare(key, "fresh-process-owner", False)
print("FRESH_PROCESS_CAN_RESERVE: PASS")
'''

        result = subprocess.run(
            [
                sys.executable,
                "-c",
                new_process_code,
                str(CORE),
                str(CANDIDATE),
                str(workspace),
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )

        assert result.returncode == 0, (
            f"Fresh process failed: {result.stdout}\n{result.stderr}"
        )
        assert "FRESH_PROCESS_CAN_RESERVE: PASS" in result.stdout

        print("PROCESS_TERMINATION_REGISTRY_RESET: PASS")

    finally:
        if worker.poll() is None:
            worker.kill()
            worker.wait(timeout=10)


def main():
    assert CANDIDATE.is_file(), f"Candidate not found: {CANDIDATE}"

    with tempfile.TemporaryDirectory(
        prefix="black_registry_lifecycle_"
    ) as temp:
        base = Path(temp)
        workspace = base / "workspace"
        workspace.mkdir()
        (base / "backups").mkdir()

        (workspace / "PROJECT_A").mkdir()

        test_prepare_exception(workspace)
        test_cancel_exception(workspace)
        test_apply_exception(workspace)
        test_process_termination(workspace)

    print("\nREGISTRY_LIFECYCLE_TEST: PASS")


if __name__ == "__main__":
    main()
