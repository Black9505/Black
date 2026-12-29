from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import stat
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)

from .config import (
    FILE_ATTRIBUTE_REPARSE_POINT,
    MAX_WINDOWS_PATH_UNITS,
    SANDBOX_TEMP_PREFIX,
)
from .sandbox_manifest import (
    ManifestError,
    build_manifest,
    validate_project_package,
)


_MAX_WINDOWS_PATH_UNITS = MAX_WINDOWS_PATH_UNITS
_FILE_ATTRIBUTE_REPARSE_POINT = FILE_ATTRIBUTE_REPARSE_POINT
_TEMP_PREFIX = SANDBOX_TEMP_PREFIX


class StagingError(RuntimeError):
    """Raised when a project cannot be safely staged."""


def _is_reparse_point(path_stat: os.stat_result) -> bool:
    if stat.S_ISLNK(path_stat.st_mode):
        return True

    attributes = getattr(path_stat, "st_file_attributes", 0)
    return bool(attributes & _FILE_ATTRIBUTE_REPARSE_POINT)


def _assert_no_reparse_components(path: str | Path) -> None:
    absolute = Path(os.path.abspath(os.fspath(path)))
    chain = list(reversed(absolute.parents)) + [absolute]

    for candidate in chain:
        try:
            candidate_stat = candidate.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise StagingError(
                f"Cannot inspect path component: {candidate}"
            ) from exc

        if _is_reparse_point(candidate_stat):
            raise StagingError(
                f"Reparse point is forbidden: {candidate}"
            )


def _assert_directory(path: str | Path) -> None:
    _assert_no_reparse_components(path)

    try:
        path_stat = path.lstat()
    except OSError as exc:
        raise StagingError(
            f"Cannot inspect directory: {path}"
        ) from exc

    if not stat.S_ISDIR(path_stat.st_mode):
        raise StagingError(f"Expected a directory: {path}")


def _ensure_directory(path: str | Path) -> None:
    try:
        path.mkdir()
    except FileExistsError:
        pass

    _assert_directory(path)


def _check_path_length(path: str | Path) -> None:
    try:
        units = len(os.fspath(path).encode("utf-16-le")) // 2
    except UnicodeEncodeError as exc:
        raise StagingError("Invalid Unicode in staging path") from exc

    if units > _MAX_WINDOWS_PATH_UNITS:
        raise StagingError("Staging path exceeds the safe Windows path limit")


def _write_exclusive(path: str | Path, content: bytes) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL

    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY

    try:
        descriptor = os.open(os.fspath(path), flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError as exc:
        raise StagingError(
            f"Cannot create staged file: {path}"
        ) from exc

    _assert_no_reparse_components(path)

    try:
        path_stat = path.lstat()
    except OSError as exc:
        raise StagingError(
            f"Cannot verify staged file: {path}"
        ) from exc

    if not stat.S_ISREG(path_stat.st_mode):
        raise StagingError(f"Staged object is not a regular file: {path}")


def _cleanup_temporary_directory(path: Path | None, runs_root: Path) -> None:
    if path is None:
        return

    try:
        if path.parent != runs_root:
            return

        if not path.name.startswith(_TEMP_PREFIX):
            return

        if not os.path.lexists(os.fspath(path)):
            return

        _assert_directory(path)
        shutil.rmtree(path)
    except Exception:
        # Never delete anything outside this operation's temporary directory.
        logger.debug("Failed to clean up temporary directory %s", path, exc_info=True)


def stage_project_package(package: dict[str, str], run_id: str, transfer_in_root: str | os.PathLike[str]) -> Path:
    """
    Validate and atomically publish a project under:
        transfer_in_root/runs/<run_id>/

    Returns the published run directory as pathlib.Path.
    """

    temporary_directory = None
    published = False

    try:
        try:
            validated = validate_project_package(package)
            manifest = build_manifest(validated, run_id)
        except ManifestError as exc:
            raise StagingError(str(exc)) from exc

        if not isinstance(transfer_in_root, (str, os.PathLike)):
            raise StagingError("transfer_in_root must be a filesystem path")

        root = Path(os.path.abspath(os.fspath(transfer_in_root)))
        _assert_directory(root)

        runs_root = root / "runs"

        _ensure_directory(runs_root)

        final_directory = runs_root / run_id

        if os.path.lexists(os.fspath(final_directory)):
            raise StagingError("run_id already exists; overwrite is forbidden")

        _check_path_length(final_directory)

        temporary_name = tempfile.mkdtemp(
            prefix=_TEMP_PREFIX,
            dir=os.fspath(runs_root),
        )
        temporary_directory = Path(temporary_name)

        _assert_directory(temporary_directory)

        project_directory = temporary_directory / "project"
        _ensure_directory(project_directory)

        manifest_entries = {
            entry["path"]: entry
            for entry in manifest["files"]
        }

        for relative_path in sorted(validated["files"]):
            parts = relative_path.split("/")
            target = project_directory.joinpath(*parts)
            _check_path_length(final_directory / "project" / Path(*parts))

            current_directory = project_directory

            for part in parts[:-1]:
                current_directory = current_directory / part
                _ensure_directory(current_directory)

            content = validated["files"][relative_path].encode("utf-8")
            _write_exclusive(target, content)

            entry = manifest_entries[relative_path]

            if len(content) != entry["size"]:
                raise StagingError(
                    f"Staged file size mismatch: {relative_path}"
                )

            actual_hash = hashlib.sha256(target.read_bytes()).hexdigest()

            if actual_hash != entry["sha256"]:
                raise StagingError(
                    f"Staged file SHA-256 mismatch: {relative_path}"
                )

        manifest_bytes = (
            json.dumps(
                manifest,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ) + "\n"
        ).encode("utf-8")

        manifest_path = temporary_directory / "manifest.json"
        _check_path_length(final_directory / "manifest.json")
        _write_exclusive(manifest_path, manifest_bytes)

        # Recheck the publication parent and destination immediately before
        # the same-volume rename.
        _assert_directory(runs_root)

        if os.path.lexists(os.fspath(final_directory)):
            raise StagingError("run_id appeared during staging; publication refused")

        try:
            os.rename(
                os.fspath(temporary_directory),
                os.fspath(final_directory),
            )
        except OSError as exc:
            raise StagingError(
                "Atomic staging publication failed"
            ) from exc

        published = True
        return final_directory

    except StagingError:
        raise
    except Exception as exc:
        raise StagingError(
            f"Unexpected staging failure: {type(exc).__name__}"
        ) from exc
    finally:
        if not published:
            if temporary_directory is not None:
                _cleanup_temporary_directory(
                    temporary_directory,
                    temporary_directory.parent,
                )