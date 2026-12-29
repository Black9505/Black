from pathlib import Path
import sys

path = Path(sys.argv[1])
source = path.read_text(encoding="utf-8-sig")

old = '''        if document["version"] != cls.VERSION:
            raise JournalError("Unsupported manifest version")
        if document["transaction_id"] != expected_id:
            raise JournalError("Transaction ID mismatch")
        if document["state"] not in cls.STATES:
            raise JournalError("Invalid transaction state")
        if not isinstance(document["entries"], list):
            raise JournalError("entries must be a list")
        if not all(isinstance(item, dict) for item in document["entries"]):
            raise JournalError("Every entry must be an object")
        if not isinstance(document["metadata"], dict):
            raise JournalError("metadata must be an object")
        if not isinstance(document["created_ns"], int):
            raise JournalError("Invalid created_ns")
        if not isinstance(document["updated_ns"], int):
            raise JournalError("Invalid updated_ns")

        supplied = document["checksum"]
'''

new = '''        if type(document["version"]) is not int:
            raise JournalError("Invalid manifest version type")
        if document["version"] != cls.VERSION:
            raise JournalError("Unsupported manifest version")

        if not isinstance(document["transaction_id"], str):
            raise JournalError("Invalid transaction ID type")
        if document["transaction_id"] != expected_id:
            raise JournalError("Transaction ID mismatch")

        if not isinstance(document["state"], str):
            raise JournalError("Invalid transaction state type")
        if document["state"] not in cls.STATES:
            raise JournalError("Invalid transaction state")

        if not isinstance(document["entries"], list):
            raise JournalError("entries must be a list")
        if not all(isinstance(item, dict) for item in document["entries"]):
            raise JournalError("Every entry must be an object")
        if not isinstance(document["metadata"], dict):
            raise JournalError("metadata must be an object")

        if type(document["created_ns"]) is not int:
            raise JournalError("Invalid created_ns")
        if type(document["updated_ns"]) is not int:
            raise JournalError("Invalid updated_ns")
        if not isinstance(document["checksum"], str):
            raise JournalError("Invalid checksum type")

        supplied = document["checksum"]
'''

if source.count(old) != 1:
    raise SystemExit("PATCH ABORTED: expected code block not found exactly once")

updated = source.replace(old, new, 1)
path.write_text(updated, encoding="utf-8")
print("TYPE VALIDATION PATCH APPLIED")
