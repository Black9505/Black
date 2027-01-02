"""Project backup service — create, list, restore, and auto-backup projects.

Provides atomic backups with configurable retention (max N backups per project).
"""

from __future__ import annotations

import logging
import os
import shutil
import tarfile
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

__all__ = ["ProjectBackupService", "BackupError", "BackupInfo"]


class BackupError(Exception):
    """Raised when a backup operation fails."""


class BackupInfo:
    """Metadata about a single backup archive."""

    def __init__(self, path: Path, project_name: str, created_at: datetime, size_bytes: int, file_type: str):
        self.path = path
        self.project_name = project_name
        self.created_at = created_at
        self.size_bytes = size_bytes
        self.file_type = file_type  # 'zip' or 'tar.gz'

    @property
    def size_mb(self) -> float:
        return round(self.size_bytes / (1024 * 1024), 2)

    @property
    def name(self) -> str:
        return self.path.name

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "project_name": self.project_name,
            "created_at": self.created_at.isoformat(),
            "size_bytes": self.size_bytes,
            "size_mb": self.size_mb,
            "file_type": self.file_type,
        }


class ProjectBackupService:
    """Manages project backups with retention policy.

    Features:
    - Create ZIP/TAR.GZ backups of any project
    - List all backups with metadata
    - Restore from any backup
    - Auto-backup before repair/build operations
    - Retention policy: keep max N most recent backups per project
    """

    def __init__(self, backups_dir: Path, max_backups_per_project: int = 5) -> None:
        self.backups_dir = backups_dir
        self.max_backups = max_backups_per_project
        self.backups_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ #
    # CREATE BACKUP
    # ------------------------------------------------------------------ #

    def create_backup(self, project_path: Path, project_name: str, file_type: str = "zip") -> BackupInfo:
        """Create a backup archive of a project.

        Parameters
        ----------
        project_path : Path
            Absolute path to the project directory.
        project_name : str
            Human-readable project name.
        file_type : str
            'zip' or 'tar.gz'. Defaults to 'zip'.

        Returns
        -------
        BackupInfo
            Metadata about the created backup.

        Raises
        ------
        BackupError
            If project_path doesn't exist or archive creation fails.
        """
        if not project_path.is_dir():
            raise BackupError(f"Project directory not found: {project_path}")

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{project_name}_backup_{timestamp}.{file_type}"
        archive_path = self.backups_dir / filename

        try:
            if file_type == "zip":
                self._create_zip(project_path, archive_path)
            elif file_type == "tar.gz":
                self._create_tar_gz(project_path, archive_path)
            else:
                raise BackupError(f"Unsupported file type: {file_type}")

            size = archive_path.stat().st_size
            backup_info = BackupInfo(
                path=archive_path,
                project_name=project_name,
                created_at=datetime.now(),
                size_bytes=size,
                file_type=file_type,
            )

            # Apply retention policy
            self._enforce_retention(project_name)

            logger.info("Backup created: %s (%.2f MB)", archive_path.name, size / (1024 * 1024))
            return backup_info

        except Exception as exc:
            if archive_path.exists():
                archive_path.unlink()
            raise BackupError(f"Failed to create backup: {exc}") from exc

    @staticmethod
    def _create_zip(source_dir: Path, archive_path: Path) -> None:
        """Create a ZIP archive excluding .git, __pycache__, .venv."""
        exclude = {".git", "__pycache__", ".venv", "venv", "node_modules"}
        with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(source_dir, topdown=True, followlinks=False):
                dirs[:] = [d for d in dirs if d not in exclude]
                for file in files:
                    file_path = Path(root) / file
                    if file_path.is_file() and not file_path.is_symlink():
                        arcname = file_path.relative_to(source_dir.parent)
                        zf.write(file_path, arcname)

    @staticmethod
    def _create_tar_gz(source_dir: Path, archive_path: Path) -> None:
        """Create a TAR.GZ archive excluding .git, __pycache__, .venv."""
        exclude = {".git", "__pycache__", ".venv", "venv", "node_modules"}
        with tarfile.open(archive_path, "w:gz") as tf:
            for root, dirs, files in os.walk(source_dir, topdown=True, followlinks=False):
                dirs[:] = [d for d in dirs if d not in exclude]
                for file in files:
                    file_path = Path(root) / file
                    if file_path.is_file() and not file_path.is_symlink():
                        arcname = file_path.relative_to(source_dir.parent)
                        tf.add(file_path, arcname)

    # ------------------------------------------------------------------ #
    # LIST BACKUPS
    # ------------------------------------------------------------------ #

    def list_backups(self, project_name: str | None = None) -> list[BackupInfo]:
        """List all backups, optionally filtered by project name.

        Returns backups sorted by creation time (newest first).
        """
        backups: list[BackupInfo] = []
        pattern = f"{project_name}_backup_*" if project_name else "*_backup_*"

        for archive_path in self.backups_dir.glob(pattern):
            try:
                # Parse filename: {name}_backup_{timestamp}.{type}
                name = archive_path.stem
                timestamp_str = name.rsplit("_", 1)[-1]  # last part after _backup_
                created_at = datetime.strptime(timestamp_str, "%Y%m%d_%H%M%S")
                file_type = archive_path.suffix.lstrip(".")
                if file_type == "gz":
                    file_type = "tar.gz"

                backups.append(BackupInfo(
                    path=archive_path,
                    project_name=project_name or name.replace("_backup_" + timestamp_str, ""),
                    created_at=created_at,
                    size_bytes=archive_path.stat().st_size,
                    file_type=file_type,
                ))
            except (ValueError, OSError) as exc:
                logger.warning("Failed to parse backup metadata %s: %s", archive_path.name, exc)
                continue

        return sorted(backups, key=lambda b: b.created_at, reverse=True)

    # ------------------------------------------------------------------ #
    # RESTORE BACKUP
    # ------------------------------------------------------------------ #

    def restore_backup(self, backup_info: BackupInfo, target_dir: Path) -> Path:
        """Restore a backup to target directory.

        Parameters
        ----------
        backup_info : BackupInfo
            The backup to restore.
        target_dir : Path
            Directory where project will be restored.

        Returns
        -------
        Path
            Path to the restored project directory.

        Raises
        ------
        BackupError
            If backup file not found or extraction fails.
        """
        if not backup_info.path.exists():
            raise BackupError(f"Backup file not found: {backup_info.path}")

        target_dir.mkdir(parents=True, exist_ok=True)

        try:
            if backup_info.file_type == "zip":
                with zipfile.ZipFile(backup_info.path, "r") as zf:
                    zf.extractall(target_dir)
            elif backup_info.file_type == "tar.gz":
                with tarfile.open(backup_info.path, "r:gz") as tf:
                    tf.extractall(target_dir)
            else:
                raise BackupError(f"Unsupported archive type: {backup_info.file_type}")

            logger.info("Backup restored: %s -> %s", backup_info.path, target_dir)
            return target_dir

        except Exception as exc:
            # Clean up on failure
            if target_dir.exists():
                shutil.rmtree(target_dir, ignore_errors=True)
            raise BackupError(f"Failed to restore backup: {exc}") from exc

    # ------------------------------------------------------------------ #
    # DELETE BACKUP
    # ------------------------------------------------------------------ #

    def delete_backup(self, backup_info: BackupInfo) -> bool:
        """Delete a backup file. Returns True on success."""
        try:
            if backup_info.path.exists():
                backup_info.path.unlink()
                logger.info("Backup deleted: %s", backup_info.path.name)
                return True
            return False
        except OSError as exc:
            logger.error("Failed to delete backup %s: %s", backup_info.path.name, exc)
            return False

    # ------------------------------------------------------------------ #
    # AUTO-BACKUP (before critical operations)
    # ------------------------------------------------------------------ #

    def auto_backup_before_repair(self, project_path: Path, project_name: str) -> BackupInfo | None:
        """Create an auto-backup before repair operation. Returns None on failure."""
        try:
            return self.create_backup(project_path, f"{project_name}_pre_repair", "zip")
        except Exception as exc:
            logger.warning("Auto-backup before repair failed: %s", exc)
            return None

    def auto_backup_before_build(self, project_path: Path, project_name: str) -> BackupInfo | None:
        """Create an auto-backup before build operation. Returns None on failure."""
        try:
            return self.create_backup(project_path, f"{project_name}_pre_build", "zip")
        except Exception as exc:
            logger.warning("Auto-backup before build failed: %s", exc)
            return None

    # ------------------------------------------------------------------ #
    # RETENTION POLICY
    # ------------------------------------------------------------------ #

    def _enforce_retention(self, project_name: str) -> None:
        """Keep only max_backups most recent archives per project."""
        backups = self.list_backups(project_name)
        if len(backups) > self.max_backups:
            to_delete = backups[self.max_backups:]
            for old_backup in to_delete:
                self.delete_backup(old_backup)
                logger.info("Retention policy: deleted old backup %s", old_backup.name)

    # ------------------------------------------------------------------ #
    # CLEANUP
    # ------------------------------------------------------------------ #

    def cleanup_old_backups(self, older_than_days: int = 30) -> int:
        """Delete backups older than specified days. Returns count of deleted files."""
        cutoff = datetime.now() - timedelta(days=older_than_days)
        deleted = 0

        for backup in self.list_backups():
            if backup.created_at < cutoff:
                if self.delete_backup(backup):
                    deleted += 1

        return deleted

