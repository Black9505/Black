"""Unified application configuration store.

Provides a single JSON-file-based configuration system replacing:
- QSettings (Windows Registry) for UI preferences
- Ad-hoc config_path in LanguageManager
- Hardcoded paths in various modules

All settings are stored in ``<APP_ROOT>/data/app_settings.json``.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Optional

from app.core._path_utils import DATA_DIR

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# In-memory cache for settings
# ---------------------------------------------------------------------------

_settings_cache: Optional[dict[str, Any]] = None
_cache_mtime: Optional[float] = None


def _invalidate_cache() -> None:
    """Clear the in-memory settings cache."""
    global _settings_cache, _cache_mtime
    _settings_cache = None
    _cache_mtime = None


def _is_cache_valid(path: Path) -> bool:
    """Check if the cache is still valid based on file modification time."""
    global _cache_mtime
    if _cache_mtime is None:
        return False
    try:
        return path.stat().st_mtime == _cache_mtime
    except OSError:
        return False

# ---------------------------------------------------------------------------
# Default settings
# ---------------------------------------------------------------------------

DEFAULT_SETTINGS: dict[str, Any] = {
    # UI preferences
    "ui": {
        "language": "ru",
        "theme": "dark",
        "style": "default",
        "window_width": 1450,
        "window_height": 900,
        "sidebar_width": 235,
    },
    # Ollama defaults (mirrors ollama_config.DEFAULT_CONFIG keys)
    "ollama": {
        "api_url": "http://localhost:11434/api/chat",
        "tags_url": "http://localhost:11434/api/tags",
        "model": "qwen2.5-coder:7b",
        "timeout": 900,
        "options": {
            "temperature": 0.2,
            "num_ctx": 16384,
            "num_predict": 4000,
        },
    },
    # General app settings
    "app": {
        "last_version": "",
        "auto_check_updates": True,
        "log_level": "INFO",
    },
}

# ---------------------------------------------------------------------------
# Settings file path
# ---------------------------------------------------------------------------

SETTINGS_FILENAME: str = "app_settings.json"


def _settings_path() -> Path:
    """Return the path to the unified settings JSON file."""
    return DATA_DIR / SETTINGS_FILENAME


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def load_settings() -> dict[str, Any]:
    """Load settings from JSON file, merging with defaults.

    Uses in-memory caching to avoid repeated disk reads. Cache is invalidated
    when save_settings() is called.

    Returns
    -------
    dict
        A dict with all settings. Missing keys fall back to DEFAULT_SETTINGS.
    """
    global _settings_cache, _cache_mtime
    path = _settings_path()

    if _is_cache_valid(path) and _settings_cache is not None:
        return _deep_copy(_settings_cache)

    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = None

    if not path.exists():
        _settings_cache = _deep_copy(DEFAULT_SETTINGS)
        _cache_mtime = mtime
        return _deep_copy(_settings_cache)

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            logger.warning("Settings file is not a JSON object, using defaults.")
            _settings_cache = _deep_copy(DEFAULT_SETTINGS)
            _cache_mtime = mtime
            return _deep_copy(_settings_cache)
        merged = _merge_defaults(data)
        _settings_cache = merged
        _cache_mtime = mtime
        return merged
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Failed to load settings: %s - using defaults.", exc)
        _settings_cache = _deep_copy(DEFAULT_SETTINGS)
        _cache_mtime = mtime
        return _deep_copy(_settings_cache)


def save_settings(settings: Optional[dict[str, Any]] = None) -> None:
    """Persist settings to JSON file.

    Parameters
    ----------
    settings : dict, optional
        If ``None``, loads current settings, saves them.

    Notes
    -----
    Invalidates the in-memory settings cache after writing.
    """
    global _settings_cache, _cache_mtime
    if settings is None:
        settings = load_settings()

    path = _settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(settings, ensure_ascii=False, indent=4) + "\n",
        encoding="utf-8",
    )
    # Invalidate cache after writing
    _invalidate_cache()


def get_setting(key: str, default: Any = None) -> Any:
    """Get a single setting value by dot-notation key.

    Parameters
    ----------
    key : str
        Dot-separated key, e.g. ``"ui.language"`` or ``"ollama.model"``.
    default : Any
        Value to return if the key is not found.

    Returns
    -------
    Any
        The setting value, or *default* if not found.

    Examples
    --------
    >>> get_setting("ui.language")
    'ru'
    >>> get_setting("ui.theme", "dark")
    'dark'
    """
    settings = load_settings()
    parts = key.split(".")
    current = settings
    for part in parts:
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return default
    return current


def set_setting(key: str, value: Any) -> None:
    """Set a single setting value by dot-notation key.

    Parameters
    ----------
    key : str
        Dot-separated key, e.g. ``"ui.language"``.
    value : Any
        The value to set.
    """
    settings = load_settings()
    parts = key.split(".")
    current = settings
    for part in parts[:-1]:
        if part not in current:
            current[part] = {}
        current = current[part]
    current[parts[-1]] = value
    save_settings(settings)


def delete_setting(key: str) -> bool:
    """Delete a setting by dot-notation key.

    Parameters
    ----------
    key : str
        Dot-separated key, e.g. ``"ui.language"``.

    Returns
    -------
    bool
        ``True`` if the key was found and deleted, ``False`` otherwise.
    """
    settings = load_settings()
    parts = key.split(".")
    current = settings
    for part in parts[:-1]:
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return False
    if isinstance(current, dict) and parts[-1] in current:
        del current[parts[-1]]
        save_settings(settings)
        return True
    return False


def reset_settings() -> dict[str, Any]:
    """Reset all settings to defaults and persist.

    Returns
    -------
    dict
        The new default settings dictionary.
    """
    save_settings(_deep_copy(DEFAULT_SETTINGS))
    return load_settings()


def get_ui_settings() -> dict[str, Any]:
    """Get UI-specific settings.

    Returns
    -------
    dict
        A dictionary containing UI settings (language, theme, window size, etc.).
    """
    return load_settings().get("ui", {})


def set_ui_setting(key: str, value: Any) -> None:
    """Set a UI-specific setting.

    Parameters
    ----------
    key : str
        UI setting key without the ``"ui."`` prefix, e.g. ``"language"`` or ``"theme"``.
    value : Any
        The value to set.
    """
    set_setting(f"ui.{key}", value)


def get_ui_language() -> str:
    """Get the saved UI language code.

    Returns
    -------
    str
        The language code (e.g. ``"ru"``, ``"en"``). Defaults to ``"ru"``.
    """
    return get_setting("ui.language", "ru")


def set_ui_language(language: str) -> None:
    """Save the UI language code.

    Parameters
    ----------
    language : str
        The language code to set (e.g. ``"ru"``, ``"en"``).
    """
    set_setting("ui.language", language)


def get_theme() -> str:
    """Get the saved theme name.

    Returns
    -------
    str
        The theme name (e.g. ``"dark"``, ``"light"``). Defaults to ``"dark"``.
    """
    return get_setting("ui.theme", "dark")


def set_theme(theme: str) -> None:
    """Save the theme name.

    Parameters
    ----------
    theme : str
        The theme name to set (e.g. ``"dark"``, ``"light"``).
    """
    set_setting("ui.theme", theme)


def get_style() -> str:
    """Get the saved style name.

    Returns
    -------
    str
        The style name (e.g. ``"default"``, ``"glassmorphism"``, ``"monokai"``, ``"neon_cyber"``).
        Defaults to ``"default"``.
    """
    return get_setting("ui.style", "default")


def set_style(style: str) -> None:
    """Save the style name.

    Parameters
    ----------
    style : str
        The style name to set (e.g. ``"default"``, ``"glassmorphism"``, ``"monokai"``, ``"neon_cyber"``).
    """
    set_setting("ui.style", style)


# ---------------------------------------------------------------------------
# Backwards compatibility - QSettings replacement
# ---------------------------------------------------------------------------


class QSettingsLike:
    """Thin wrapper providing a QSettings-compatible interface backed by JSON.

    This class emulates the PyQt/PySide ``QSettings`` API so that existing
    callers can be migrated incrementally without rewriting every invocation.
    All data is persisted to ``<APP_ROOT>/data/app_settings.json``.

    Parameters
    ----------
    organization : str
        Organization name used as a namespace prefix. Defaults to ``"BlackAI"``.
    application : str
        Application name used as a namespace prefix. Defaults to ``"BlackDevTeam"``.

    Examples
    --------
    >>> settings = QSettingsLike()
    >>> settings.value("ui.theme")
    'dark'
    >>> settings.setValue("ui.theme", "light")
    """

    def __init__(self, organization: str = "BlackAI", application: str = "BlackDevTeam"):
        """Initialize the QSettings-like wrapper.

        Parameters
        ----------
        organization : str
            Organization name used as a namespace prefix.
        application : str
            Application name used as a namespace prefix.
        """
        self._org = organization
        self._app = application
        self._settings = load_settings()

    def value(self, key: str, default: Any = None) -> Any:
        """Get a setting value by key.

        Parameters
        ----------
        key : str
            Dot-separated setting key.
        default : Any, optional
            Value to return if *key* is not found. Defaults to ``None``.

        Returns
        -------
        Any
            The setting value, or *default* if not found.
        """
        return get_setting(key, default)

    def setValue(self, key: str, value: Any) -> None:
        """Set a setting value by key.

        Parameters
        ----------
        key : str
            Dot-separated setting key.
        value : Any
            The value to store.
        """
        set_setting(key, value)

    def clear(self) -> None:
        """Clear all settings and reset to defaults."""
        reset_settings()
        self._settings = load_settings()

    def remove(self, key: str) -> None:
        """Remove a setting by key.

        Parameters
        ----------
        key : str
            Dot-separated setting key to remove.
        """
        delete_setting(key)

    def allKeys(self) -> list[str]:
        """Return all setting keys as a flat list.

        Returns
        -------
        list[str]
            A list of dot-separated key names (e.g. ``["ui.language", "ui.theme"]``).
        """
        return self._flatten_keys(self._settings)

    @staticmethod
    def _flatten_keys(d: dict, prefix: str = "") -> list[str]:
        keys = []
        for k, v in d.items():
            full_key = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                keys.extend(QSettingsLike._flatten_keys(v, full_key))
            else:
                keys.append(full_key)
        return keys


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _deep_copy(d: dict) -> dict:
    """Deep copy a dictionary via JSON round-trip.

    Parameters
    ----------
    d : dict
        Dictionary to deep-copy.

    Returns
    -------
    dict
        A new dictionary with the same contents.
    """
    return json.loads(json.dumps(d))


def _merge_defaults(data: dict, defaults: Optional[dict] = None) -> dict:
    """Recursively merge *data* with *defaults*, filling missing keys.

    Parameters
    ----------
    data : dict
        The user-provided settings data.
    defaults : dict, optional
        Default settings to fall back on. Defaults to ``DEFAULT_SETTINGS``.

    Returns
    -------
    dict
        A new dictionary with *data* values taking precedence over *defaults*.
    """
    if defaults is None:
        defaults = DEFAULT_SETTINGS

    merged = {}
    all_keys = set(defaults.keys()) | set(data.keys())
    for key in all_keys:
        default_val = defaults.get(key)
        data_val = data.get(key)
        if isinstance(default_val, dict) and isinstance(data_val, dict):
            merged[key] = _merge_defaults(data_val, default_val)
        elif data_val is not None:
            merged[key] = data_val
        elif default_val is not None:
            merged[key] = _deep_copy(default_val)
        else:
            merged[key] = data_val if data_val is not None else default_val
    return merged


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------

__all__ = [
    "DEFAULT_SETTINGS",
    "SETTINGS_FILENAME",
    "load_settings",
    "save_settings",
    "get_setting",
    "set_setting",
    "delete_setting",
    "reset_settings",
    "get_ui_settings",
    "set_ui_setting",
    "get_ui_language",
    "set_ui_language",
    "get_theme",
    "set_theme",
    "get_style",
    "set_style",
    "QSettingsLike",
]
