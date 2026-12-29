import threading
from pathlib import Path


class WorkspaceRegistry:
    def __init__(self):
        self.guard = threading.Lock()
        self.entries = {}

    def key(self, workspace):
        return str(Path(workspace).resolve()).casefold()

    def begin(self, workspace, owner, operation):
        key = self.key(workspace)
        with self.guard:
            entry = self.entries.setdefault(
                key, {"active": None, "pending": None}
            )
            if entry["active"] is not None:
                return False
            if operation == "prepare" and entry["pending"] is not None:
                return False
            if operation == "apply" and entry["pending"] is not owner:
                return False
            entry["active"] = (operation, owner)
            return True

    def finish_prepare(self, workspace, owner, success):
        key = self.key(workspace)
        with self.guard:
            entry = self.entries.get(key)
            if entry is None or entry["active"] != ("prepare", owner):
                return False
            entry["active"] = None
            if success:
                entry["pending"] = owner
            self.cleanup(key, entry)
            return True

    def finish_apply(self, workspace, owner, pending_remains):
        key = self.key(workspace)
        with self.guard:
            entry = self.entries.get(key)
            if entry is None or entry["active"] != ("apply", owner):
                return False
            entry["active"] = None
            if not pending_remains and entry["pending"] is owner:
                entry["pending"] = None
            self.cleanup(key, entry)
            return True

    def cancel(self, workspace, owner):
        key = self.key(workspace)
        with self.guard:
            entry = self.entries.get(key)
            if entry is None or entry["active"] is not None:
                return False
            if entry["pending"] is not owner:
                return False
            entry["pending"] = None
            self.cleanup(key, entry)
            return True

    def cleanup(self, key, entry):
        if entry["active"] is None and entry["pending"] is None:
            self.entries.pop(key, None)


def check(value, message):
    if not value:
        raise AssertionError(message)
    print("PASS:", message)


def main():
    r = WorkspaceRegistry()
    w = Path.cwd() / "_ownership_workspace"
    a, b = object(), object()

    check(r.begin(w, a, "prepare"), "owner A starts prepare")
    check(
        not r.finish_prepare(w, b, True),
        "wrong owner cannot finish A prepare"
    )
    check(
        not r.begin(w, b, "prepare"),
        "workspace remains reserved during A prepare"
    )
    check(
        r.finish_prepare(w, a, True),
        "owner A finishes prepare successfully"
    )
    check(
        not r.begin(w, b, "apply"),
        "owner B cannot apply A pending patch"
    )

    check(r.begin(w, a, "apply"), "owner A starts apply")
    check(
        not r.finish_apply(w, b, False),
        "wrong owner cannot release A apply"
    )
    check(
        not r.cancel(w, a),
        "cancel refused during apply"
    )
    check(
        r.finish_apply(w, a, True),
        "owner A can finish apply and retain pending after backup failure"
    )
    check(
        not r.begin(w, b, "prepare"),
        "pending retained after backup failure blocks new prepare"
    )

    check(r.cancel(w, a), "owner A cancels pending patch")
    check(r.begin(w, b, "prepare"), "owner B can prepare after cancellation")
    check(
        r.finish_prepare(w, b, False),
        "failed prepare releases reservation without pending"
    )
    check(
        r.begin(w, a, "prepare"),
        "workspace reusable after failed prepare"
    )
    check(
        r.finish_prepare(w, a, False),
        "owner A releases failed prepare"
    )

    print("\nALL OWNERSHIP TESTS PASSED")
    print("PRODUCTION FILES MODIFIED: NO")


if __name__ == "__main__":
    main()
