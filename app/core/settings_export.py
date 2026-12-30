"""Settings export/import — backup and restore application configuration.

Provides functions to export all application settings (Ollama config,
UI preferences, language settings) to a JSON file and import them back
with schema validation.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from app.core._path_utils import DATA_DIR
from app.core.app_settings import load_settings, save_settings
from app.core.ollama_config import load_config, save_config

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Schema validation
# ---------------------------------------------------------------------------

EXPORT_SCHEMA_VERSION: int = 1

_REQUIRED_EXPORT_KEYS: set[str] = {"version", "exported_at", "settings", "ollama_config"}

_SETTINGS_SCHEMA: dict[str, list[str]] = {
    "ui": ["language", "theme", "window_width", "window_height", "sidebar_width"],
    "app": ["last_version", "auto_check_updates", "log_level"],
}

_OLLAMA_SCHEMA: dict[str, Any] = {
    "api_url": str,
    "tags_url": str,
    "model": str,
    "timeout": (int, float),
    "verify_ssl": bool,
    "options": dict,
}


class SettingsExportError(ValueError):
    """Raised when settings export/import fails validation."""


class SettingsImportError(ValueError):
    """Raised when settings import fails validation."""


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


def export_settings(
    destination: Optional[str | Path] = None,
    settings: Optional[dict[str, Any]] = None,
    ollama_config: Optional[dict] = None,
) -> Path:
    """Export all application settings to a JSON backup file.

    Parameters
    ----------
    destination : str | Path, optional
        Target file path. Defaults to ``data/settings_backup_<uuid>.json``.
    settings : dict, optional
        Application settings. Defaults to current ``load_settings()``.
    ollama_config : dict, optional
        Ollama configuration. Defaults to current ``load_config()``.

    Returns
    -------
    Path
        Path to the exported backup file.

    Raises
    ------
    SettingsExportError
        If export fails due to I/O or validation errors.
    """
    if settings is None:
        settings = load_settings()
    if ollama_config is None:
        ollama_config = load_config()

    export_data = {
        "version": EXPORT_SCHEMA_VERSION,
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "settings": settings,
        "ollama_config": ollama_config,
    }

    if destination is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_id = uuid.uuid4().hex[:8]
        destination = DATA_DIR / f"settings_backup_{timestamp}_{backup_id}.json"
    else:
        destination = Path(destination)

    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(
            json.dumps(export_data, ensure_ascii=False, indent=4) + "\n",
            encoding="utf-8",
        )
        logger.info("Settings exported to %s", destination)
        return destination
    except OSError as exc:
        raise SettingsExportError(f"Failed to export settings: {exc}") from exc


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------


def _validate_export_schema(data: dict) -> None:
    """Validate that export data matches the expected schema.

    Parameters
    ----------
    data : dict
        The parsed JSON export data.

    Raises
    ------
    SettingsImportError
        If the schema is invalid.
    """
    if not isinstance(data, dict):
        raise SettingsImportError("Export file must contain a JSON object.")

    for key in _REQUIRED_EXPORT_KEYS:
        if key not in data:
            raise SettingsImportError(f"Missing required key: {key!r}")

    if data["version"] != EXPORT_SCHEMA_VERSION:
        raise SettingsImportError(
            f"Unsupported schema version: {data['version']} "
            f"(expected {EXPORT_SCHEMA_VERSION})"
        )

    if not isinstance(data["settings"], dict):
        raise SettingsImportError("'settings' must be a JSON object.")

    if not isinstance(data["ollama_config"], dict):
        raise SettingsImportError("'ollama_config' must be a JSON object.")

    # Validate nested settings structure
    for section, keys in _SETTINGS_SCHEMA.items():
        section_data = data["settings"].get(section, {})
        if not isinstance(section_data, dict):
            raise SettingsImportError(f"'settings.{section}' must be a JSON object.")
        for key in keys:
            if key not in section_data:
                logger.warning("Missing expected key 'settings.%s', will use default.", key)

    # Validate ollama_config fields
    for key, expected_type in _OLLAMA_SCHEMA.items():
        if key in data["ollama_config"]:
            value = data["ollama_config"][key]
            if isinstance(expected_type, tuple):
                if not isinstance(value, expected_type):
                    raise SettingsImportError(
                        f"'ollama_config.{key}' has invalid type "
                        f"{type(value).__name__} (expected {expected_type})"
                    )
            else:
                if not isinstance(value, expected_type):
                    raise SettingsImportError(
                        f"'ollama_config.{key}' has invalid type "
                        f"{type(value).__name__} (expected {expected_type})"
                    )


def import_settings(
    source: str | Path,
    backup_current: bool = True,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Import settings from a backup JSON file.

    Parameters
    ----------
    source : str | Path
        Path to the exported backup file.
    backup_current : bool
        If ``True``, create a backup of current settings before importing.
    overwrite : bool
        If ``True``, overwrite existing settings. If ``False``, merge with
        current settings (imported values take precedence).

    Returns
    -------
    dict
        The merged settings dictionary after import.

    Raises
    ------
    SettingsImportError
        If the source file is invalid or import fails.
    """
    source_path = Path(source)
    if not source_path.exists():
        raise SettingsImportError(f"Source file not found: {source_path}")

    try:
        data = json.loads(source_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SettingsImportError(f"Failed to read export file: {exc}") from exc

    _validate_export_schema(data)

    # Backup current settings if requested
    if backup_current:
        try:
            export_settings()
            logger.info("Current settings backed up before import.")
        except SettingsExportError as exc:
            logger.warning("Failed to backup current settings: %s", exc)

    if overwrite:
        new_settings = data["settings"]
        new_ollama = data["ollama_config"]
    else:
        current_settings = load_settings()
        current_ollama = load_config()
        new_settings = _merge_settings(current_settings, data["settings"])
        new_ollama = _merge_settings(current_ollama, data["ollama_config"])

    # Save settings
    save_settings(new_settings)
    save_config(new_ollama)

    logger.info("Settings imported successfully from %s", source_path)
    return new_settings


def _merge_settings(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge *override* into *base*, with override taking precedence.

    Parameters
    ----------
    base : dict
        Base dictionary.
    override : dict
        Override dictionary.

    Returns
    -------
    dict
        Merged dictionary.
    """
    merged = dict(base)
    for key, value in override.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = _merge_settings(merged[key], value)
        else:
            merged[key] = value
    return merged


# ---------------------------------------------------------------------------
# List backups
# ---------------------------------------------------------------------------


def list_backups(directory: Optional[str | Path] = None) -> list[dict[str, Any]]:
    """List all settings backup files in the data directory.

    Parameters
    ----------
    directory : str | Path, optional
        Directory to search. Defaults to ``DATA_DIR``.

    Returns
    -------
    list[dict]
        List of backup metadata dicts with keys:
        ``path``, ``filename``, ``exported_at``, ``version``.
    """
    if directory is None:
        directory = DATA_DIR

    backup_dir = Path(directory)
    backups = []

    for file_path in backup_dir.glob("settings_backup_*.json"):
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
            backups.append({
                "path": str(file_path),
                "filename": file_path.name,
                "exported_at": data.get("exported_at", "unknown"),
                "version": data.get("version", "unknown"),
            })
        except (OSError, json.JSONDecodeError):
            continue

    backups.sort(key=lambda b: b["exported_at"], reverse=True)
    return backups


def delete_backup(path: str | Path) -> bool:
    """Delete a settings backup file.

    Parameters
    ----------
    path : str | Path
        Path to the backup file to delete.

    Returns
    -------
    bool
        ``True`` if deleted, ``False`` if file not found.
    """
    backup_path = Path(path)
    if not backup_path.exists():
        return False
    try:
        backup_path.unlink()
        logger.info("Deleted backup: %s", backup_path)
        return True
    except OSError as exc:
        logger.warning("Failed to delete backup %s: %s", backup_path, exc)
        return False


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------

__all__ = [
    "EXPORT_SCHEMA_VERSION",
    "SettingsExportError",
    "SettingsImportError",
    "export_settings",
    "import_settings",
    "list_backups",
    "delete_backup",
]
