import re


class SchemaError(ValueError):
    """Invalid entries_v2 document."""


_HASH_RE = re.compile(r"^[0-9a-f]{64}$")
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")

_FILE_OPERATIONS = {"create", "modify", "delete"}
_DIRECTORY_OPERATIONS = {"mkdir", "rmdir"}

_FILE_STATE_KEYS = {"exists", "kind", "size", "sha256", "blob"}
_DIRECTORY_STATE_KEYS = {
    "exists",
    "kind",
    "tree_sha256",
    "tree_blob",
}

_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def _require_exact_keys(value, expected, label):
    if not isinstance(value, dict):
        raise SchemaError(f"{label} must be an object")

    actual = set(value)
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        raise SchemaError(
            f"{label} has invalid keys; missing={missing}, extra={extra}"
        )


def _validate_path(value):
    if not isinstance(value, str) or not value:
        raise SchemaError("path must be a non-empty string")

    if len(value) > 32767:
        raise SchemaError("path is too long")

    if "\\" in value:
        raise SchemaError("path must use forward slashes")

    if value.startswith("/") or value.endswith("/"):
        raise SchemaError("absolute or trailing-separator path is forbidden")

    if ":" in value:
        raise SchemaError("drive prefixes and alternate data streams are forbidden")

    parts = value.split("/")

    for part in parts:
        if part in {"", ".", ".."}:
            raise SchemaError("empty, dot and parent path components are forbidden")

        if part.endswith((".", " ")):
            raise SchemaError("Windows path component ends with dot or space")

        if any(ord(char) < 32 for char in part):
            raise SchemaError("control characters are forbidden in paths")

        if any(char in '<>"|?*' for char in part):
            raise SchemaError("invalid Windows filename character")

        device_base = part.split(".", 1)[0].upper()
        if device_base in _RESERVED_NAMES:
            raise SchemaError("reserved Windows device name")

    return value.casefold()


def _validate_absent_state(state, label):
    _require_exact_keys(state, {"exists"}, label)

    if state["exists"] is not False:
        raise SchemaError(f"{label}.exists must be false")


def _validate_file_state(state, label):
    _require_exact_keys(state, _FILE_STATE_KEYS, label)

    if state["exists"] is not True:
        raise SchemaError(f"{label}.exists must be true")

    if state["kind"] != "file":
        raise SchemaError(f"{label}.kind must be 'file'")

    size = state["size"]
    if type(size) is not int or size < 0:
        raise SchemaError(f"{label}.size must be a non-negative integer")

    digest = state["sha256"]
    if not isinstance(digest, str) or not _HASH_RE.fullmatch(digest):
        raise SchemaError(f"{label}.sha256 must be lowercase SHA-256 hex")

    expected_blob = f"blobs/{digest}"
    if state["blob"] != expected_blob:
        raise SchemaError(f"{label}.blob must equal {expected_blob!r}")


def _validate_directory_state(state, label):
    _require_exact_keys(state, _DIRECTORY_STATE_KEYS, label)

    if state["exists"] is not True:
        raise SchemaError(f"{label}.exists must be true")

    if state["kind"] != "directory":
        raise SchemaError(f"{label}.kind must be 'directory'")

    digest = state["tree_sha256"]
    if not isinstance(digest, str) or not _HASH_RE.fullmatch(digest):
        raise SchemaError(
            f"{label}.tree_sha256 must be lowercase SHA-256 hex"
        )

    expected_blob = f"trees/{digest}.json"
    if state["tree_blob"] != expected_blob:
        raise SchemaError(
            f"{label}.tree_blob must equal {expected_blob!r}"
        )


def _validate_entry(entry, index):
    label = f"entries[{index}]"

    _require_exact_keys(
        entry,
        {"id", "path", "object_type", "operation", "before", "after"},
        label,
    )

    entry_id = entry["id"]
    if not isinstance(entry_id, str) or not _ID_RE.fullmatch(entry_id):
        raise SchemaError(f"{label}.id has invalid format")

    path_key = _validate_path(entry["path"])

    object_type = entry["object_type"]
    operation = entry["operation"]

    if not isinstance(object_type, str):
        raise SchemaError(f"{label}.object_type must be a string")

    if not isinstance(operation, str):
        raise SchemaError(f"{label}.operation must be a string")

    if object_type == "file":
        if operation not in _FILE_OPERATIONS:
            raise SchemaError(f"{label}: invalid file operation")

        if operation == "create":
            _validate_absent_state(entry["before"], f"{label}.before")
            _validate_file_state(entry["after"], f"{label}.after")

        elif operation == "modify":
            _validate_file_state(entry["before"], f"{label}.before")
            _validate_file_state(entry["after"], f"{label}.after")

            if entry["before"]["sha256"] == entry["after"]["sha256"]:
                raise SchemaError(
                    f"{label}: modify must change file content"
                )

        elif operation == "delete":
            _validate_file_state(entry["before"], f"{label}.before")
            _validate_absent_state(entry["after"], f"{label}.after")

    elif object_type == "directory":
        if operation not in _DIRECTORY_OPERATIONS:
            raise SchemaError(f"{label}: invalid directory operation")

        if operation == "mkdir":
            _validate_absent_state(entry["before"], f"{label}.before")
            _validate_directory_state(entry["after"], f"{label}.after")

        elif operation == "rmdir":
            _validate_directory_state(entry["before"], f"{label}.before")
            _validate_absent_state(entry["after"], f"{label}.after")

    else:
        raise SchemaError(f"{label}.object_type is invalid")

    return entry_id, path_key


def validate_entries_v2(document):
    """Validate the structural contract of an entries_v2 document.

    This function does not access the filesystem, verify blob contents,
    establish path containment, or prove that a directory is safe to remove.
    """
    _require_exact_keys(
        document,
        {"schema", "version", "entries"},
        "document",
    )

    if document["schema"] != "entries_v2":
        raise SchemaError("document.schema must be 'entries_v2'")

    if type(document["version"]) is not int or document["version"] != 2:
        raise SchemaError("document.version must be integer 2")

    entries = document["entries"]
    if not isinstance(entries, list):
        raise SchemaError("document.entries must be a list")

    seen_ids = set()
    seen_paths = set()

    for index, entry in enumerate(entries):
        entry_id, path_key = _validate_entry(entry, index)

        if entry_id in seen_ids:
            raise SchemaError(f"duplicate entry id: {entry_id}")

        if path_key in seen_paths:
            raise SchemaError(
                f"duplicate path ignoring case: {entry['path']}"
            )

        seen_ids.add(entry_id)
        seen_paths.add(path_key)

    return True
