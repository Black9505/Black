from pathlib import Path
import threading

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\app\core\auto_repair.py")
candidate = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_auto_repair_registry_candidate.py")

text = source.read_text(encoding="utf-8")

assert "import threading" not in text
assert "class _WorkspaceOperationRegistry" not in text

text = text.replace(
    "import tempfile\n",
    "import tempfile\nimport threading\n",
    1,
)

registry = '''

class _WorkspaceOperationRegistry:
    """In-process operation and pending-patch ownership per workspace."""

    def __init__(self):
        self._lock = threading.Lock()
        self._entries = {}

    def _entry(self, key):
        return self._entries.setdefault(
            key,
            {"active": None, "pending_owner": None},
        )

    def begin_prepare(self, key, owner):
        with self._lock:
            entry = self._entry(key)
            if entry["active"] is not None:
                return False
            if entry["pending_owner"] is not None:
                return False
            entry["active"] = ("prepare", owner)
            return True

    def finish_prepare(self, key, owner, has_pending):
        with self._lock:
            entry = self._entry(key)
            if entry["active"] != ("prepare", owner):
                raise RuntimeError("Prepare registry ownership mismatch")
            entry["active"] = None
            entry["pending_owner"] = owner if has_pending else None

    def begin_apply(self, key, owner):
        with self._lock:
            entry = self._entry(key)
            if entry["active"] is not None:
                return False
            if entry["pending_owner"] != owner:
                return False
            entry["active"] = ("apply", owner)
            return True

    def finish_apply(self, key, owner, keep_pending):
        with self._lock:
            entry = self._entry(key)
            if entry["active"] != ("apply", owner):
                raise RuntimeError("Apply registry ownership mismatch")
            entry["active"] = None
            if not keep_pending:
                entry["pending_owner"] = None

    def begin_cancel(self, key, owner):
        with self._lock:
            entry = self._entry(key)
            if entry["active"] is not None:
                return False
            if entry["pending_owner"] != owner:
                return False
            entry["active"] = ("cancel", owner)
            return True

    def finish_cancel(self, key, owner, cancelled):
        with self._lock:
            entry = self._entry(key)
            if entry["active"] != ("cancel", owner):
                raise RuntimeError("Cancel registry ownership mismatch")
            entry["active"] = None
            if cancelled:
                entry["pending_owner"] = None


_WORKSPACE_OPERATION_REGISTRY = _WorkspaceOperationRegistry()


'''

anchor = "class AutoRepairError(RuntimeError):"
assert text.count(anchor) == 1
text = text.replace(anchor, registry + anchor, 1)

anchor = "        self.workspace_root = self.workspace_root.resolve()\n"
assert text.count(anchor) == 1
text = text.replace(
    anchor,
    anchor + '''
        self._registry_key = str(self.workspace_root).casefold()
        self._registry_owner = uuid.uuid4().hex
''',
    1,
)

old_prepare = "    def prepare(self, project_name, timeout=TEST_TIMEOUT):"
assert text.count(old_prepare) == 1
prepare_wrapper = '''    def prepare(self, project_name, timeout=TEST_TIMEOUT):
        self._ensure_unlocked()
        if not _WORKSPACE_OPERATION_REGISTRY.begin_prepare(
            self._registry_key, self._registry_owner
        ):
            raise AutoRepairError(
                "Workspace already has an active operation or pending patch"
            )
        try:
            return self._prepare_impl(project_name, timeout)
        finally:
            _WORKSPACE_OPERATION_REGISTRY.finish_prepare(
                self._registry_key,
                self._registry_owner,
                self.pending is not None,
            )

'''
text = text.replace(
    old_prepare,
    prepare_wrapper + "    def _prepare_impl(self, project_name, timeout=TEST_TIMEOUT):",
    1,
)

old_apply = '''    def apply_approved(
        self,
        project_name,
        approved=False,
        timeout=TEST_TIMEOUT,
    ):'''
assert text.count(old_apply) == 1
apply_wrapper = '''    def apply_approved(
        self,
        project_name,
        approved=False,
        timeout=TEST_TIMEOUT,
    ):
        if approved is not True:
            return self._apply_approved_impl(
                project_name, approved=approved, timeout=timeout
            )

        self._ensure_unlocked()
        if not _WORKSPACE_OPERATION_REGISTRY.begin_apply(
            self._registry_key, self._registry_owner
        ):
            raise AutoRepairError(
                "No owned pending patch is available, or workspace is busy"
            )
        try:
            return self._apply_approved_impl(
                project_name, approved=approved, timeout=timeout
            )
        finally:
            _WORKSPACE_OPERATION_REGISTRY.finish_apply(
                self._registry_key,
                self._registry_owner,
                self.pending is not None,
            )

'''
text = text.replace(
    old_apply,
    apply_wrapper + '''    def _apply_approved_impl(
        self,
        project_name,
        approved=False,
        timeout=TEST_TIMEOUT,
    ):''',
    1,
)

old_cancel = '''    def cancel_pending(self):
        """Discard a prepared patch without changing project files."""

        self._ensure_unlocked()

        if self.pending is None:
            return False

        self.pending = None
        return True
'''
new_cancel = '''    def cancel_pending(self):
        """Discard an owned prepared patch without changing project files."""

        self._ensure_unlocked()

        if not _WORKSPACE_OPERATION_REGISTRY.begin_cancel(
            self._registry_key, self._registry_owner
        ):
            return False

        cancelled = False
        try:
            if self.pending is None:
                return False
            self.pending = None
            cancelled = True
            return True
        finally:
            _WORKSPACE_OPERATION_REGISTRY.finish_cancel(
                self._registry_key,
                self._registry_owner,
                cancelled,
            )
'''
assert text.count(old_cancel) == 1
text = text.replace(old_cancel, new_cancel, 1)

candidate.write_text(text, encoding="utf-8", newline="\n")
print("CANDIDATE_CREATED:", candidate)
print("REGISTRY_PRESENT:", "class _WorkspaceOperationRegistry" in text)
print("PREPARE_WRAPPER_PRESENT:", "def _prepare_impl(" in text)
print("APPLY_WRAPPER_PRESENT:", "def _apply_approved_impl(" in text)
print("CANCEL_WRAPPER_PRESENT:", "def cancel_pending(" in text)
