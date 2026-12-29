from __future__ import annotations

import hashlib
import logging
import os
import re
import stat
import tempfile

from pathlib import Path, PurePosixPath
from typing import Callable

from .config import (
    PATCH_MAX_FILE_SIZE,
    PATCH_MAX_FILES,
    PATCH_MAX_PATH_LENGTH,
    PATCH_MAX_TOTAL_SIZE,
)
from ._path_utils import _is_link

__all__ = [
    "PatchValidationError",
    "PatchApplyError",
    "RepairPatch",
]

logger = logging.getLogger(__name__)


class PatchValidationError(ValueError):
    """Patch rejected before any project files are changed."""


class PatchApplyError(RuntimeError):
    """Patch application failed or rollback was incomplete."""


class RepairPatch:
    """Validate and atomically apply repair patches to project files."""

    VERSION: int = 1
    MAX_FILES: int = PATCH_MAX_FILES
    MAX_FILE_SIZE: int = PATCH_MAX_FILE_SIZE
    MAX_TOTAL_SIZE: int = PATCH_MAX_TOTAL_SIZE
    MAX_PATH_LENGTH: int = PATCH_MAX_PATH_LENGTH

    BLOCKED_PARTS: set[str] = {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        "build",
        "dist",
        "backups",
    }

    BLOCKED_SUFFIXES: set[str] = {
        ".exe", ".dll", ".pyd", ".so", ".bin", ".dat",
        ".db", ".sqlite", ".sqlite3", ".ico",
        ".png", ".jpg", ".jpeg", ".gif", ".webp",
        ".zip", ".7z", ".rar", ".pdf",
        ".docx", ".xlsx", ".pptx",
    }

    RESERVED_NAMES: set[str] = {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }

    HASH_RE: re.Pattern[str] = re.compile(r"^[0-9a-f]{64}$")

    # Patterns that indicate potentially malicious patch content.
    # These are blocked to prevent supply-chain attacks via crafted patches.
    _BLOCKED_CONTENT_PATTERNS: list[re.Pattern[str]] = [
        # Shell/command execution
        re.compile(r"\bos\.system\s*\(", re.IGNORECASE),
        re.compile(r"\bos\.popen\s*\(", re.IGNORECASE),
        re.compile(r"\bsubprocess\.(run|call|Popen|check_output)\s*\(", re.IGNORECASE),
        # Dangerous Python builtins
        re.compile(r"\beval\s*\(", re.IGNORECASE),
        re.compile(r"\bexec\s*\(", re.IGNORECASE),
        re.compile(r"\b__import__\s*\(", re.IGNORECASE),
        # File system destruction
        re.compile(r"os\.remove\s*\(\s*os\.path\.join\s*\(\s*['\"]\s*\)", re.IGNORECASE),
        re.compile(r"shutil\.rmtree\s*\(\s*['\"]\s*\)", re.IGNORECASE),
        # Credential / secret exfiltration
        re.compile(r"requests\.(get|post|put|delete)\s*\([^)]*['\"]https?://", re.IGNORECASE),
        re.compile(r"urllib\.request\.urlopen\s*\([^)]*['\"]https?://", re.IGNORECASE),
        # Web server / reverse shell
        re.compile(r"socket\.(socket|create_connection)\s*\(", re.IGNORECASE),
        re.compile(r"http\.server\.BaseHTTPRequestHandler", re.IGNORECASE),
    ]

    workspace_root: Path

    def __init__(self, workspace_root: str | Path) -> None:
        raw = Path(os.path.abspath(os.fspath(workspace_root)))

        self._assert_no_links(raw)

        if not raw.is_dir():
            raise PatchValidationError(
                "Workspace directory does not exist"
            )

        self.workspace_root = raw.resolve()

    @classmethod
    def _assert_no_links(cls, path: Path) -> None:
        """Check every existing component for symlinks/junctions."""
        path = Path(os.path.abspath(os.fspath(path)))

        current = Path(path.anchor)

        for part in path.parts[1:]:
            current = current / part

            if _is_link(current):
                raise PatchValidationError(
                    f"Symlink or junction is not allowed: {current}"
                )

    def _get_project_root(self, project_root: str | Path) -> Path:
        raw = Path(os.path.abspath(os.fspath(project_root)))

        self._assert_no_links(raw)

        if not raw.is_dir():
            raise PatchValidationError(
                "Selected project directory does not exist"
            )

        root = raw.resolve()

        if root.parent != self.workspace_root:
            raise PatchValidationError(
                "Only direct child projects are allowed"
            )

        self._assert_no_links(root)

        return root

    @classmethod
    def _validate_relative_path(cls, value: str) -> PurePosixPath:
        if not isinstance(value, str) or not value:
            raise PatchValidationError("Empty or invalid file path")

        if len(value) > cls.MAX_PATH_LENGTH:
            raise PatchValidationError("File path is too long")

        if "\x00" in value or "\\" in value or ":" in value:
            raise PatchValidationError("Invalid path characters")

        if any(ord(char) < 32 for char in value):
            raise PatchValidationError("Control characters in path")

        relative = PurePosixPath(value)

        if relative.is_absolute():
            raise PatchValidationError("Absolute paths are forbidden")

        parts = relative.parts

        if not parts or any(part in {"", ".", ".."} for part in parts):
            raise PatchValidationError("Invalid relative path")

        for part in parts:
            if part.rstrip(" .") != part:
                raise PatchValidationError(
                    "Trailing spaces or dots are forbidden"
                )

            if part.casefold() in cls.BLOCKED_PARTS:
                raise PatchValidationError(
                    f"Protected directory is forbidden: {part}"
                )

            if part.split(".")[0].upper() in cls.RESERVED_NAMES:
                raise PatchValidationError(
                    f"Reserved Windows filename: {part}"
                )

        suffix = Path(parts[-1]).suffix.lower()

        if suffix in cls.BLOCKED_SUFFIXES:
            raise PatchValidationError(
                f"Protected file type is forbidden: {suffix}"
            )

        return relative

    def _safe_target(
        self,
        root: Path,
        relative: PurePosixPath,
    ) -> Path:
        """Resolve a safe target path within *root*."""
        current = root

        for index, part in enumerate(relative.parts):
            current = current / part

            if _is_link(current):
                raise PatchValidationError(
                    f"Symlink or junction in target path: {current}"
                )

            exists = current.exists()

            if exists and index < len(relative.parts) - 1:
                if not current.is_dir():
                    raise PatchValidationError(
                        f"Parent component is not a directory: {current}"
                    )

        target = current.resolve(strict=False)

        if not target.is_relative_to(root):
            raise PatchValidationError(
                "Target escapes the selected project"
            )

        return target

    @staticmethod
    def _file_hash(path: Path) -> str:
        digest = hashlib.sha256()

        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)

        return digest.hexdigest()

    @staticmethod
    def _file_identity(path: Path) -> tuple[int, int]:
        info = path.stat()
        return info.st_dev, info.st_ino

    @staticmethod
    def _file_snapshot(path: Path) -> tuple[bytes, tuple[int, int]]:
        """
        Read bytes and identity from the same open file handle.
        Verify that the path still identifies that file after reading.
        """
        with path.open("rb") as stream:
            before = os.fstat(stream.fileno())

            if not stat.S_ISREG(before.st_mode):
                raise PatchValidationError(
                    f"Target is not a regular file: {path}"
                )

            data = stream.read()
            after = os.fstat(stream.fileno())

        identity = (before.st_dev, before.st_ino)
        after_identity = (after.st_dev, after.st_ino)

        try:
            path_identity = RepairPatch._file_identity(path)
        except OSError as exc:
            raise PatchValidationError(
                f"Cannot verify file identity: {path}"
            ) from exc

        if after_identity != identity or path_identity != identity:
            raise PatchValidationError(
                f"File identity changed while reading: {path}"
            )

        return data, identity

    @staticmethod
    def _atomic_replace(target: Path, data: bytes) -> None:
        """Write *data* atomically via temp file + ``os.replace``.

        Uses exclusive file locking on Windows to prevent TOCTOU races
        between snapshot verification and file replacement.
        """
        temporary = None
        lock_handle = None

        try:
            # Acquire exclusive lock on the target file (creates if not exists).
            lock_fd = os.open(str(target), os.O_CREAT | os.O_RDWR)
            try:
                if os.name == "nt":
                    import msvcrt
                    lock_handle = msvcrt.locking(lock_fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(lock_fd)

            with tempfile.NamedTemporaryFile(
                mode="wb",
                prefix=".black_repair_",
                suffix=".tmp",
                dir=str(target.parent),
                delete=False,
            ) as stream:
                temporary = Path(stream.name)

                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())

            os.replace(temporary, target)
            temporary = None

        finally:
            # Release lock.
            if lock_handle is not None:
                try:
                    if os.name == "nt":
                        import msvcrt
                        msvcrt.locking(lock_handle, msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(lock_handle, fcntl.LOCK_UN)
                except Exception:
                    logger.debug("Failed to release file lock on %s", target)
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    logger.debug("Failed to remove temporary file %s", temporary)

    @staticmethod
    def _create_exclusive(
        target: Path, data: bytes, on_created: Callable[[tuple[int, int]], None]
    ) -> tuple[int, int]:
        """
        Create a new file without replacing an existing destination.
        Register ownership immediately after exclusive creation so a
        partial write can also be rolled back.
        """
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY

        if hasattr(os, "O_BINARY"):
            flags |= os.O_BINARY

        fd = os.open(target, flags, 0o600)

        try:
            identity_stat = os.fstat(fd)
            identity = (
                identity_stat.st_dev,
                identity_stat.st_ino,
            )

            on_created(identity)

            with os.fdopen(fd, "wb") as stream:
                fd = -1
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())

            return identity

        finally:
            if fd >= 0:
                os.close(fd)

    @staticmethod
    def _make_parent_directories(
        target: Path, root: Path, created: list[Path]
    ) -> None:
        missing = []
        current = target.parent

        while current != root and not current.exists():
            missing.append(current)
            current = current.parent

        if current != root and not current.is_relative_to(root):
            raise PatchValidationError(
                "Parent directory escapes project"
            )

        for directory in reversed(missing):
            RepairPatch._assert_no_links(directory)

            directory.mkdir()

            created.append(directory)

            RepairPatch._assert_no_links(directory)

    def _validate_patch(self, root: Path, patch: dict[str, Any]) -> list[dict[str, Any]]:
        if not isinstance(patch, dict):
            raise PatchValidationError("Patch must be a JSON object")

        if set(patch) != {"version", "project", "changes"}:
            raise PatchValidationError("Unexpected patch structure")

        if type(patch["version"]) is not int or patch["version"] != self.VERSION:
            raise PatchValidationError("Unsupported patch version")

        if patch["project"] != root.name:
            raise PatchValidationError(
                "Patch project does not match selected project"
            )

        changes = patch["changes"]

        if not isinstance(changes, list) or not changes:
            raise PatchValidationError("Patch contains no changes")

        if len(changes) > self.MAX_FILES:
            raise PatchValidationError("Too many files in patch")

        prepared = []
        seen = set()
        total_size = 0

        for change in changes:
            if not isinstance(change, dict):
                raise PatchValidationError("Invalid change entry")

            if set(change) != {
                "path",
                "action",
                "expected_sha256",
                "content",
            }:
                raise PatchValidationError(
                    "Unexpected change entry structure"
                )

            relative = self._validate_relative_path(change["path"])
            key = str(relative).casefold()

            if key in seen:
                raise PatchValidationError(
                    f"Duplicate target path: {relative}"
                )

            seen.add(key)

            action = change["action"]

            if action not in {"create", "replace"}:
                raise PatchValidationError(
                    "Only create and replace actions are allowed"
                )

            content = change["content"]

            if not isinstance(content, str):
                raise PatchValidationError(
                    "File content must be UTF-8 text"
                )

            if "\x00" in content:
                raise PatchValidationError(
                    "Binary or NUL-containing content is forbidden"
                )

            try:
                data = content.encode("utf-8", errors="strict")
            except UnicodeEncodeError as exc:
                raise PatchValidationError(
                    "Content cannot be encoded as UTF-8"
                ) from exc

            if len(data) > self.MAX_FILE_SIZE:
                raise PatchValidationError(
                    f"File is too large: {relative}"
                )

            total_size += len(data)

            if total_size > self.MAX_TOTAL_SIZE:
                raise PatchValidationError(
                    "Patch total size limit exceeded"
                )

            # Validate content for potentially malicious patterns.
            self._validate_content(content, relative)

            expected = change["expected_sha256"]
            self._validate_action_fields(action, expected)

            target = self._safe_target(root, relative)
            original, original_identity = self._prepare_entry(
                action, target, data, expected, relative
            )

            prepared.append({
                "relative": str(relative),
                "target": target,
                "action": action,
                "data": data,
                "original": original,
                "expected": expected,
                "new_hash": hashlib.sha256(data).hexdigest(),
                "original_identity": original_identity,
                "applied_identity": None,
                "created_identity": None,
            })

        return prepared

    def _validate_action_fields(
        self, action: str, expected: str | None
    ) -> None:
        """Validate SHA-256 expectations based on the patch action."""
        if action == "create":
            if expected is not None:
                raise PatchValidationError(
                    "Create action must have null expected_sha256"
                )
        else:
            if (
                not isinstance(expected, str)
                or not self.HASH_RE.fullmatch(expected)
            ):
                raise PatchValidationError(
                    "Replace action requires a valid SHA-256"
                )

    def _prepare_entry(
        self,
        action: str,
        target: Path,
        data: bytes,
        expected: str | None,
        relative: PurePosixPath,
    ) -> tuple[bytes | None, tuple[int, int] | None]:
        """Prepare original file data for *action*.

        Returns ``(original_bytes, identity)`` or ``(None, None)`` for
        newly created files.
        """
        if action == "create":
            if target.exists():
                raise PatchValidationError(
                    f"Create target already exists: {relative}"
                )
            return None, None

        # Replace action — verify the existing file.
        if not target.exists() or not target.is_file():
            raise PatchValidationError(
                f"Replace target is not a regular file: {relative}"
            )

        original, original_identity = self._file_snapshot(target)

        if len(original) > self.MAX_FILE_SIZE:
            raise PatchValidationError(
                f"Original file is too large: {relative}"
            )

        actual = hashlib.sha256(original).hexdigest()
        if actual != expected:
            raise PatchValidationError(
                f"SHA-256 mismatch: {relative}"
            )

        try:
            original.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise PatchValidationError(
                f"Original file is not valid UTF-8 text: {relative}"
            ) from exc

        return original, original_identity

    def _apply_create(
        self, item: dict[str, Any], target: Path, applied: list[dict[str, Any]]
    ) -> None:
        """Apply a ``create`` patch entry."""
        if target.exists():
            raise PatchApplyError(
                f"Create target appeared: {item['relative']}"
            )

        def register_created(identity: tuple[int, int]) -> None:
            item["created_identity"] = identity
            applied.append(item)

        self._create_exclusive(target, item["data"], register_created)

    def _apply_replace(
        self, item: dict[str, Any], target: Path, applied: list[dict[str, Any]]
    ) -> None:
        """Apply a ``replace`` patch entry."""
        self._assert_no_links(target)

        if (
            not target.is_file()
            or self._file_identity(target) != item["original_identity"]
            or self._file_hash(target) != item["expected"]
        ):
            raise PatchApplyError(
                f"Target changed before replacement: "
                f"{item['relative']}"
            )

        applied.append(item)
        self._atomic_replace(target, item["data"])
        item["applied_identity"] = self._file_identity(target)

    def _rollback_create(
        self, item: dict[str, Any], target: Path
    ) -> None:
        """Roll back a ``create`` entry."""
        if not target.exists():
            return

        current_stat = target.stat()
        current_identity = (current_stat.st_dev, current_stat.st_ino)

        if current_identity != item["created_identity"]:
            raise PatchApplyError(
                "Created file identity changed; "
                "refusing to delete it"
            )

        target.unlink()

    def _rollback_replace(
        self, item: dict[str, Any], target: Path
    ) -> None:
        """Roll back a ``replace`` entry to the original content."""
        if not target.exists():
            raise PatchApplyError("Replacement target disappeared")

        current_identity = self._file_identity(target)
        current_hash = self._file_hash(target)
        original_hash = hashlib.sha256(item["original"]).hexdigest()

        if current_hash == original_hash:
            if current_identity != item["original_identity"]:
                raise PatchApplyError(
                    "Original-content file identity changed; "
                    "refusing unsafe rollback"
                )
            return  # already rolled back

        if (
            current_hash != item["new_hash"]
            or item["applied_identity"] is None
            or current_identity != item["applied_identity"]
        ):
            raise PatchApplyError(
                "File content or identity changed externally; "
                "refusing unsafe rollback"
            )

        self._atomic_replace(target, item["original"])

    @staticmethod
    def _validate_content(content: str, filename: str) -> None:
        """Reject patch content containing potentially malicious patterns.

        This prevents supply-chain attacks via crafted repair patches that
        attempt to execute commands, exfiltrate data, or destroy files.
        """
        for pattern in RepairPatch._BLOCKED_CONTENT_PATTERNS:
            if pattern.search(content):
                raise PatchValidationError(
                    f"Blocked dangerous pattern in {filename}: "
                    "patch content may contain malicious code."
                )

    def apply(
        self,
        project_root: str | Path,
        patch: dict[str, Any],
        backup_callback: Callable[[str, Path, bytes | None], None],
        expected_identities: dict[str, tuple[int, int]] | None = None,
    ) -> dict[str, Any]:
        """
        Apply a validated patch.

        backup_callback(relative_path, target_path, original_bytes)
        is called for every changed file before any write.
        For newly created files, original_bytes is None.
        """
        if not callable(backup_callback):
            raise PatchValidationError(
                "A backup callback is required"
            )

        root = self._get_project_root(project_root)
        prepared = self._validate_patch(root, patch)

        if expected_identities is not None:
            if not isinstance(expected_identities, dict):
                raise PatchValidationError(
                    "Expected identities must be a dictionary"
                )

            replace_paths = {
                item["relative"]
                for item in prepared
                if item["action"] == "replace"
            }

            if set(expected_identities) != replace_paths:
                raise PatchValidationError(
                    "Expected identity paths do not match replace targets"
                )

            for relative, identity in expected_identities.items():
                if (
                    not isinstance(identity, (tuple, list))
                    or len(identity) != 2
                    or any(type(value) is not int for value in identity)
                ):
                    raise PatchValidationError(
                        f"Invalid expected file identity: {relative}"
                    )

                item = next(
                    entry for entry in prepared
                    if entry["relative"] == relative
                )

                if tuple(identity) != item["original_identity"]:
                    raise PatchValidationError(
                        f"Expected file identity mismatch: {relative}"
                    )

        # Recheck all targets before backup.
        for item in prepared:
            target = self._safe_target(
                root,
                PurePosixPath(item["relative"]),
            )

            if item["action"] == "create":
                if target.exists():
                    raise PatchValidationError(
                        f"Create target appeared: {item['relative']}"
                    )
            else:
                if (
                    not target.is_file()
                    or self._file_identity(target) != item["original_identity"]
                    or self._file_hash(target) != item["expected"]
                ):
                    raise PatchValidationError(
                        f"Target changed before backup: {item['relative']}"
                    )

        # All backups must finish before the first project write.
        for item in prepared:
            backup_callback(
                item["relative"],
                item["target"],
                item["original"],
            )

        applied = []
        created_directories = []

        try:
            for item in prepared:
                relative = PurePosixPath(item["relative"])
                target = self._safe_target(root, relative)

                if target != item["target"]:
                    raise PatchApplyError(
                        f"Target path changed: {item['relative']}"
                    )

                self._make_parent_directories(
                    target, root, created_directories
                )
                self._assert_no_links(target.parent)

                if item["action"] == "create":
                    self._apply_create(item, target, applied)
                else:
                    self._apply_replace(item, target, applied)

            return {
                "success": True,
                "project": root.name,
                "files_changed": len(applied),
                "changed_paths": [
                    item["relative"] for item in applied
                ],
            }

        except Exception as original_error:
            rollback_errors = []

            for item in reversed(applied):
                target = item["target"]

                try:
                    self._assert_no_links(target)

                    if item["action"] == "create":
                        self._rollback_create(item, target)
                    else:
                        self._rollback_replace(item, target)

                except Exception as rollback_error:
                    rollback_errors.append(
                        f"{item['relative']}: {rollback_error}"
                    )

            for directory in reversed(created_directories):
                try:
                    directory.rmdir()
                except FileNotFoundError:
                    pass
                except OSError as cleanup_error:
                    rollback_errors.append(
                        f"directory {directory}: "
                        f"{type(cleanup_error).__name__}: {cleanup_error}"
                    )

            if rollback_errors:
                raise PatchApplyError(
                    "CRITICAL: rollback was incomplete. "
                    + " | ".join(rollback_errors)
                ) from original_error

            raise PatchApplyError(
                f"Patch failed; rollback completed: {original_error}"
            ) from original_error
