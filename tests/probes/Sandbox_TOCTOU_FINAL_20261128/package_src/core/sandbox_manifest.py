import ast
import hashlib
import re
import uuid
import unicodedata


MAX_FILES = 40
MAX_FILE_SIZE = 100_000
MAX_TOTAL_SIZE = 1_000_000
MAX_RELATIVE_PATH_UNITS = 240
SCHEMA_VERSION = 1

_PROJECT_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")

_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
    *(f"COM{chr(codepoint)}" for codepoint in (0x00B9, 0x00B2, 0x00B3)),
    *(f"LPT{chr(codepoint)}" for codepoint in (0x00B9, 0x00B2, 0x00B3)),
    "CONIN$", "CONOUT$",
}

_INVALID_PATH_CHARS = set('<>:"|?*\\')


class ManifestError(ValueError):
    """Raised when a project package cannot be safely manifested."""


def _validate_project_name(name):
    if not isinstance(name, str):
        raise ManifestError("project_name must be a string")

    if not _PROJECT_NAME_RE.fullmatch(name):
        raise ManifestError("invalid project_name")

    if name.upper() in _RESERVED_NAMES:
        raise ManifestError("reserved Windows project name")


def _validate_path(path):
    if not isinstance(path, str) or not path:
        raise ManifestError("file path must be a non-empty string")

    if path.startswith("/") or "\\" in path:
        raise ManifestError("absolute or Windows-style paths are forbidden")

    if unicodedata.normalize("NFC", path) != path:
        raise ManifestError("file path must use Unicode NFC normalization")

    try:
        path_units = len(path.encode("utf-16-le")) // 2
    except UnicodeEncodeError as exc:
        raise ManifestError("control characters or Unicode surrogates are forbidden") from exc
    if path_units > MAX_RELATIVE_PATH_UNITS:
        raise ManifestError("relative file path is too long")

    parts = path.split("/")

    if any(part in ("", ".", "..") for part in parts):
        raise ManifestError("empty, dot, or traversal path component")

    for part in parts:
        if any(
            ord(char) < 32
            or 127 <= ord(char) <= 159
            or 0xD800 <= ord(char) <= 0xDFFF
            for char in part
        ):
            raise ManifestError("control characters or Unicode surrogates are forbidden")

        if any(char in _INVALID_PATH_CHARS for char in part):
            raise ManifestError("invalid Windows path character")

        if part.endswith((".", " ")):
            raise ManifestError("trailing dot or space is forbidden")

        device_name = part.split(".", 1)[0].upper()
        if device_name in _RESERVED_NAMES:
            raise ManifestError("reserved Windows device name")

        component_units = len(part.encode("utf-16-le")) // 2
        if component_units > 255:
            raise ManifestError("path component is too long")


def validate_project_package(package):
    if not isinstance(package, dict):
        raise ManifestError("package must be a dictionary")

    if set(package.keys()) != {"project_name", "files"}:
        raise ManifestError("package must contain exactly project_name and files")

    project_name = package["project_name"]
    _validate_project_name(project_name)

    files = package["files"]

    if not isinstance(files, dict) or not files:
        raise ManifestError("files must be a non-empty dictionary")

    if len(files) > MAX_FILES:
        raise ManifestError("file count limit exceeded")

    validated_files = {}
    normalized_paths = {}
    total_size = 0
    has_python_file = False

    for path, content in files.items():
        _validate_path(path)

        if not isinstance(content, str):
            raise ManifestError("file content must be a string")

        folded_path = path.casefold()
        if folded_path in normalized_paths:
            raise ManifestError("case-insensitive duplicate file path")

        normalized_paths[folded_path] = path

        try:
            encoded = content.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise ManifestError("file content is not valid UTF-8 text") from exc

        size = len(encoded)

        if size > MAX_FILE_SIZE:
            raise ManifestError("single file size limit exceeded")

        total_size += size
        if total_size > MAX_TOTAL_SIZE:
            raise ManifestError("total project size limit exceeded")

        if path.lower().endswith(".py"):
            has_python_file = True
            try:
                ast.parse(content, filename=path)
            except SyntaxError as exc:
                raise ManifestError(
                    f"Python syntax error in {path}: {exc}"
                ) from exc

        validated_files[path] = content

    if not has_python_file:
        raise ManifestError("at least one Python file is required")

    folded_paths = set(normalized_paths)

    for folded_path in folded_paths:
        parts = folded_path.split("/")
        for index in range(1, len(parts)):
            parent = "/".join(parts[:index])
            if parent in folded_paths:
                raise ManifestError("file and directory path collision")

    return {
        "project_name": project_name,
        "files": validated_files,
    }


def build_manifest(package, run_id):
    validated = validate_project_package(package)

    if not isinstance(run_id, str):
        raise ManifestError("run_id must be a canonical UUID string")

    try:
        parsed_id = uuid.UUID(run_id)
    except (ValueError, AttributeError, TypeError) as exc:
        raise ManifestError("invalid run_id") from exc

    if str(parsed_id) != run_id:
        raise ManifestError("run_id must use canonical lowercase UUID format")

    entries = []

    for path in sorted(validated["files"]):
        encoded = validated["files"][path].encode("utf-8")

        entries.append({
            "path": path,
            "size": len(encoded),
            "sha256": hashlib.sha256(encoded).hexdigest(),
        })

    return {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "project_name": validated["project_name"],
        "files": entries,
    }