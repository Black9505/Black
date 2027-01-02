"""Unit test for auto-repair double-apply prevention."""
import sys
import threading
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

from core.auto_repair import AutoRepairManager, AutoRepairError


class FakeRepairPatch:
    """Fake patch for testing."""

    def __init__(self):
        self.apply_count = 0

    def apply(self, root, patch, backup_callback):
        self.apply_count += 1
        return {"status": "APPLIED", "patch_id": patch["id"]}


class TestManager(AutoRepairManager):
    """Test manager that bypasses real operations."""

    def __init__(self, *args, **kwargs):
        # Skip parent __init__ to avoid file system operations
        self.pending = None
        self.attempts = 0
        self.max_attempts = 3
        self.locked = False
        self.repair_patch = FakeRepairPatch()

    def _ensure_unlocked(self):
        pass

    def _create_backup_session(self, project_name, prepared):
        return (
            Path(tempfile.gettempdir()) / "isolated_fake_backup",
            lambda *args: None,
        )

    def _capture_applied_state(self, root, prepared):
        return {"isolated": True}

    def _run_tests(self, project_name, timeout):
        return {
            "status": "PASSED",
            "success": True,
            "return_code": 0,
        }


class TestDoubleApplyPrevention(unittest.TestCase):
    """Test that concurrent apply calls are handled safely."""

    def _create_manager(self):
        """Helper to create a test manager with pending patch."""
        manager = TestManager.__new__(TestManager)
        manager.pending = {
            "project_name": "PROJECT_TEST",
            "root": Path(tempfile.gettempdir()),
            "patch": {"id": "SAME_PATCH"},
            "prepared": {"id": "SAME_PATCH"},
        }
        manager.attempts = 0
        manager.max_attempts = 3
        manager.locked = False
        manager.repair_patch = FakeRepairPatch()
        return manager

    def test_single_apply_succeeds(self):
        """Verify a single apply call succeeds."""
        manager = self._create_manager()
        result = manager.apply_approved("PROJECT_TEST", approved=True)
        self.assertIn(result.get("status"), ("APPLIED", "REPAIRED"))
        self.assertEqual(manager.repair_patch.apply_count, 1)

    def test_pending_cleared_after_apply(self):
        """Verify pending is cleared after apply."""
        manager = self._create_manager()
        manager.apply_approved("PROJECT_TEST", approved=True)
        self.assertIsNone(manager.pending)

    def test_double_apply_prevented(self):
        """Verify second apply is prevented after first completes."""
        manager = self._create_manager()
        
        # First apply succeeds
        result1 = manager.apply_approved("PROJECT_TEST", approved=True)
        self.assertIn(result1.get("status"), ("APPLIED", "REPAIRED"))
        
        # Second apply should fail because pending is cleared
        with self.assertRaises(AutoRepairError):
            manager.apply_approved("PROJECT_TEST", approved=True)

    def test_concurrent_apply_threads_complete(self):
        """Verify concurrent apply threads complete without hanging."""
        manager = self._create_manager()
        results = []
        errors = []
        count_lock = threading.Lock()

        def worker():
            try:
                result = manager.apply_approved("PROJECT_TEST", approved=True)
                with count_lock:
                    results.append(result)
            except Exception as exc:
                with count_lock:
                    errors.append(str(exc))

        threads = [
            threading.Thread(target=worker),
            threading.Thread(target=worker),
        ]

        for thread in threads:
            thread.start()

        for thread in threads:
            thread.join(timeout=10)

        # All threads should finish
        self.assertTrue(
            all(not t.is_alive() for t in threads),
            "Not all threads finished within timeout",
        )

    def test_concurrent_apply_at_most_one_success(self):
        """Verify at most one concurrent apply succeeds."""
        manager = self._create_manager()
        results = []
        errors = []
        count_lock = threading.Lock()

        def worker():
            try:
                result = manager.apply_approved("PROJECT_TEST", approved=True)
                with count_lock:
                    results.append(result)
            except Exception as exc:
                with count_lock:
                    errors.append(str(exc))

        threads = [
            threading.Thread(target=worker),
            threading.Thread(target=worker),
        ]

        for thread in threads:
            thread.start()

        for thread in threads:
            thread.join(timeout=10)

        # At most one should succeed (the other gets AutoRepairError)
        success_count = sum(
            1 for r in results
            if r.get("status") in ("APPLIED", "REPAIRED")
        )
        self.assertLessEqual(success_count, 1)


if __name__ == "__main__":
    unittest.main()
