import os
import sys
import tempfile
from pathlib import Path


def main():
    module_path = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(module_path.parent))

    import durable_journal_v23 as journal

    print("=== SOURCE INSPECTION ===")

    source = module_path.read_text(encoding="utf-8")
    lines = source.splitlines()

    needles = (
        "def _exclusive_transaction_lock",
        "_reject_reparse",
        "os.open(",
        "msvcrt.locking",
        "os.fstat",
        "GetFileInformationByHandle",
    )

    for index, line in enumerate(lines):
        if any(token in line for token in needles):
            start = max(0, index - 2)
            end = min(len(lines), index + 5)
            print(f"\n--- source lines {start + 1}-{end} ---")
            for number in range(start, end):
                print(f"{number + 1:04}: {lines[number]}")

    print("\n=== LOCK FILE REPARSE TEST ===")

    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        root = base / "recovery"
        root.mkdir()

        target = base / "outside_target.bin"
        target.write_bytes(b"DO_NOT_MODIFY")

        lock_path = root / ".lock_audit.lock"
        store = journal.JournalStore(root, "lock_audit")

        try:
            os.symlink(target, lock_path)
        except (OSError, NotImplementedError) as exc:
            print("LOCK SYMLINK TEST: SKIPPED")
            print("SYMLINK CREATION UNAVAILABLE:", repr(exc))
        else:
            try:
                with store._exclusive_transaction_lock():
                    raise AssertionError(
                        "Lock accepted a symbolic link unexpectedly"
                    )
            except journal.JournalError as exc:
                print("LOCK SYMLINK: REJECTED")
                print("REASON:", str(exc))
            else:
                raise AssertionError("Lock symlink was not rejected")

            assert target.read_bytes() == b"DO_NOT_MODIFY"
            print("SYMLINK TARGET: UNCHANGED")

    print("\n=== ROOT REPARSE TEST ===")

    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        actual_root = base / "actual_root"
        actual_root.mkdir()

        linked_root = base / "linked_root"

        try:
            os.symlink(
                actual_root,
                linked_root,
                target_is_directory=True,
            )
        except (OSError, NotImplementedError) as exc:
            print("ROOT SYMLINK TEST: SKIPPED")
            print("SYMLINK CREATION UNAVAILABLE:", repr(exc))
        else:
            store = journal.JournalStore(linked_root, "root_audit")

            try:
                with store._exclusive_transaction_lock():
                    raise AssertionError(
                        "Root symlink accepted unexpectedly"
                    )
            except journal.JournalError as exc:
                print("ROOT SYMLINK: REJECTED")
                print("REASON:", str(exc))
            else:
                raise AssertionError("Root symlink was not rejected")

    print("\nLOCK SECURITY DIAGNOSTICS COMPLETED")


if __name__ == "__main__":
    main()
