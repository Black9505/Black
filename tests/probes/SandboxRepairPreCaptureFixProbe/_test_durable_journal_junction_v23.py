import os
import subprocess
import sys
import tempfile
from pathlib import Path


def make_junction(link, target):
    result = subprocess.run(
        ["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(target)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    print("MKLINK EXIT:", result.returncode)
    if result.stdout:
        print("MKLINK OUT:", result.stdout.strip())
    if result.stderr:
        print("MKLINK ERR:", result.stderr.strip())
    return result.returncode == 0 and link.exists()


def inspect_reparse(path):
    info = path.lstat()
    attrs = getattr(info, "st_file_attributes", 0)
    flag = getattr(
        __import__("stat"),
        "FILE_ATTRIBUTE_REPARSE_POINT",
        0x400,
    )
    print("PATH:", path)
    print("IS SYMLINK:", path.is_symlink())
    print("FILE ATTRIBUTES:", hex(attrs))
    print("REPARSE FLAG:", bool(attrs & flag))
    return bool(attrs & flag)


def main():
    module_path = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(module_path.parent))
    import durable_journal_v23 as journal

    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        target = base / "target"
        target.mkdir()
        linked = base / "linked"

        print("=== ROOT JUNCTION ===")
        if not make_junction(linked, target):
            print("ROOT JUNCTION TEST: SKIPPED")
        else:
            assert inspect_reparse(linked)

            store = journal.JournalStore(linked, "junction_root")
            try:
                with store._exclusive_transaction_lock():
                    raise AssertionError("Root junction was accepted")
            except journal.JournalError as exc:
                print("ROOT JUNCTION: REJECTED")
                print("REASON:", str(exc))
            else:
                raise AssertionError("Root junction was not rejected")

        print("\n=== LOCK PATH JUNCTION ===")
        root = base / "normal_root"
        root.mkdir()
        lock_target = base / "lock_target"
        lock_target.mkdir()
        lock_link = root / ".junction_lock.lock"

        if not make_junction(lock_link, lock_target):
            print("LOCK JUNCTION TEST: SKIPPED")
        else:
            assert inspect_reparse(lock_link)

            store = journal.JournalStore(root, "junction_lock")
            try:
                with store._exclusive_transaction_lock():
                    raise AssertionError("Lock junction was accepted")
            except journal.JournalError as exc:
                print("LOCK JUNCTION: REJECTED")
                print("REASON:", str(exc))
            else:
                raise AssertionError("Lock junction was not rejected")

    print("\nJUNCTION DIAGNOSTICS COMPLETED")


if __name__ == "__main__":
    main()
