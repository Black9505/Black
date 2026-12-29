import threading
import time
from pathlib import Path


class WorkspaceRegistry:
    """Prototype: shared in-process operation and pending-patch registry."""

    def __init__(self):
        self.guard = threading.Lock()
        self.entries = {}

    def _entry(self, workspace):
        key = str(Path(workspace).resolve()).casefold()
        return key

    def begin_prepare(self, workspace, owner):
        key = self._entry(workspace)
        with self.guard:
            entry = self.entries.setdefault(
                key, {"active": None, "pending_owner": None}
            )
            if entry["active"] is not None:
                return False
            if entry["pending_owner"] is not None:
                return False
            entry["active"] = ("prepare", owner)
            return True

    def finish_prepare(self, workspace, owner, success):
        key = self._entry(workspace)
        with self.guard:
            entry = self.entries[key]
            entry["active"] = None
            if success:
                entry["pending_owner"] = owner
            self._cleanup(key, entry)

    def begin_apply(self, workspace, owner):
        key = self._entry(workspace)
        with self.guard:
            entry = self.entries.get(key)
            if entry is None or entry["pending_owner"] is not owner:
                return False
            if entry["active"] is not None:
                return False
            entry["active"] = ("apply", owner)
            return True

    def finish_apply(self, workspace, owner, pending_remains):
        key = self._entry(workspace)
        with self.guard:
            entry = self.entries[key]
            entry["active"] = None
            if not pending_remains and entry["pending_owner"] is owner:
                entry["pending_owner"] = None
            self._cleanup(key, entry)

    def cancel(self, workspace, owner):
        key = self._entry(workspace)
        with self.guard:
            entry = self.entries.get(key)
            if entry is None:
                return False
            if entry["active"] is not None:
                return False
            if entry["pending_owner"] is not owner:
                return False
            entry["pending_owner"] = None
            self._cleanup(key, entry)
            return True

    def _cleanup(self, key, entry):
        if entry["active"] is None and entry["pending_owner"] is None:
            self.entries.pop(key, None)


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("PASS:", message)


def main():
    registry = WorkspaceRegistry()
    workspace_a = Path.cwd() / "_workspace_A"
    workspace_b = Path.cwd() / "_workspace_B"
    manager_1 = object()
    manager_2 = object()
    manager_3 = object()

    # Same workspace: only one manager can prepare.
    check(
        registry.begin_prepare(workspace_a, manager_1),
        "first manager reserves prepare"
    )
    check(
        not registry.begin_prepare(workspace_a, manager_2),
        "second manager cannot prepare concurrently"
    )
    registry.finish_prepare(workspace_a, manager_1, True)

    # Pending patch belongs to its creator.
    check(
        not registry.begin_prepare(workspace_a, manager_2),
        "second manager cannot overwrite pending patch"
    )
    check(
        not registry.begin_apply(workspace_a, manager_2),
        "second manager cannot apply another manager's patch"
    )
    check(
        registry.begin_apply(workspace_a, manager_1),
        "owner can apply its pending patch"
    )

    # Cancellation during apply must be nonblocking and refused.
    started = time.perf_counter()
    check(
        not registry.cancel(workspace_a, manager_1),
        "cancel is refused while apply is active"
    )
    elapsed = time.perf_counter() - started
    check(elapsed < 0.1, "cancel refusal is nonblocking")

    registry.finish_apply(workspace_a, manager_1, False)
    check(
        registry.begin_prepare(workspace_a, manager_2),
        "second manager can prepare after pending patch is cleared"
    )
    registry.finish_prepare(workspace_a, manager_2, True)

    check(
        registry.cancel(workspace_a, manager_2),
        "pending owner can cancel its patch"
    )
    check(
        registry.begin_prepare(workspace_a, manager_3),
        "new prepare allowed after cancellation"
    )
    registry.finish_prepare(workspace_a, manager_3, False)

    # Different workspaces must not block each other.
    check(
        registry.begin_prepare(workspace_a, manager_1),
        "workspace A can prepare"
    )
    check(
        registry.begin_prepare(workspace_b, manager_2),
        "workspace B can prepare independently"
    )
    registry.finish_prepare(workspace_a, manager_1, False)
    registry.finish_prepare(workspace_b, manager_2, False)

    print("\nALL WORKSPACE REGISTRY PROTOTYPE TESTS PASSED")
    print("PRODUCTION FILES MODIFIED: NO")


if __name__ == "__main__":
    main()
