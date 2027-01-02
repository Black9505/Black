"""Ollama connection and model configuration."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

__all__ = [
    "DEFAULT_CONFIG",
    "CONFIG_FILENAME",
    "load_config",
    "save_config",
    "get_api_url",
    "get_tags_url",
    "get_model",
    "get_timeout",
    "get_options",
    "get_verify_ssl",
]

# ---------------------------------------------------------------------------
# In-memory cache for Ollama config
# ---------------------------------------------------------------------------

_ollama_config_cache: Optional[dict] = None
_config_cache_project: Optional[str] = None


def _invalidate_ollama_cache(project_root: Optional[Path] = None) -> None:
    """Clear the in-memory Ollama config cache."""
    global _ollama_config_cache, _config_cache_project
    if project_root is None:
        # Global cache invalidation
        _ollama_config_cache = None
        _config_cache_project = None
    else:
        # Invalidate specific project cache
        project_key = str(project_root.resolve())
        if _config_cache_project == project_key:
            _ollama_config_cache = None


DEFAULT_CONFIG: dict = {
    "api_url": "http://localhost:11434/api/chat",
    "tags_url": "http://localhost:11434/api/tags",
    "model": "qwen2.5-coder:7b",
    "timeout": 900,
    "verify_ssl": True,
    "options": {
        "temperature": 0.2,
        "num_ctx": 16384,
        "num_predict": 4000,
    },
}

# Re-export from config for backwards compatibility.
from .config import CONFIG_FILENAME  # noqa: F401

# Required fields and their expected types.
_REQUIRED_FIELDS: dict[str, type] = {
    "api_url": str,
    "tags_url": str,
    "model": str,
    "timeout": (int, float),
    "verify_ssl": bool,
    "options": dict,
}

# Valid URL schemes.
_VALID_SCHEMES = {"http", "https"}


def _validate_config(data: dict) -> dict:
    """Validate and normalise Ollama configuration.

    Returns a clean config dict with only known keys.  Unknown keys are
    silently ignored.  Missing required fields fall back to defaults.
    Invalid types log a warning and also fall back to defaults.
    """
    clean: dict = {}

    for key, expected_type in _REQUIRED_FIELDS.items():
        value = data.get(key)
        if value is None:
            logger.warning("Config missing required field '%s', using default.", key)
            clean[key] = DEFAULT_CONFIG[key]
            continue
        if not isinstance(value, expected_type):
            logger.warning(
                "Config field '%s' has invalid type %s (expected %s), using default.",
                key,
                type(value).__name__,
                expected_type,
            )
            clean[key] = DEFAULT_CONFIG[key]
            continue

        # Extra validation for URL fields.
        if key in ("api_url", "tags_url") and isinstance(value, str):
            from urllib.parse import urlparse

            parsed = urlparse(value)
            if parsed.scheme not in _VALID_SCHEMES:
                logger.warning(
                    "Config field '%s' has invalid scheme '%s', using default.",
                    key,
                    parsed.scheme,
                )
                clean[key] = DEFAULT_CONFIG[key]
                continue

            # Security: Ollama must be local to prevent prompt exfiltration.
            hostname = parsed.hostname or ""
            if hostname not in ("localhost", "127.0.0.1", "::1", ""):
                logger.warning(
                    "Config field '%s' points to remote host '%s'. "
                    "Ollama must run on localhost. Using default.",
                    key,
                    hostname,
                )
                clean[key] = DEFAULT_CONFIG[key]
                continue

        # Extra validation for timeout.
        if key == "timeout" and isinstance(value, (int, float)):
            if value <= 0 or value >= 3600:
                logger.warning("Config field 'timeout' out of range (0, 3600), using default.")
                clean[key] = DEFAULT_CONFIG[key]
                continue

        clean[key] = value

    # Validate nested options.
    options = data.get("options", DEFAULT_CONFIG["options"])
    if not isinstance(options, dict):
        logger.warning("Config 'options' is not a dict, using default.")
        clean["options"] = dict(DEFAULT_CONFIG["options"])
    else:
        clean_options: dict = {}
        for opt_key, opt_default in DEFAULT_CONFIG["options"].items():
            opt_val = options.get(opt_key)
            if opt_val is None:
                clean_options[opt_key] = opt_default
            elif isinstance(opt_val, type(opt_default)):
                clean_options[opt_key] = opt_val
            else:
                logger.warning("Config options '%s' has invalid type, using default.", opt_key)
                clean_options[opt_key] = opt_default
        clean["options"] = clean_options

    return clean


def _config_path(project_root: Optional[Path] = None) -> Path:
    """Return the path to the Ollama config file."""
    if project_root is None:
        return Path(__file__).resolve().parent.parent / "data" / CONFIG_FILENAME
    return project_root / "data" / CONFIG_FILENAME


def load_config(project_root: Optional[Path] = None) -> dict:
    """Load Ollama configuration from file, falling back to defaults.

    Uses in-memory caching to avoid repeated disk reads. Cache is invalidated
    when save_config() is called.

    Parameters
    ----------
    project_root : Path, optional
        Project root directory. If ``None``, uses the global data directory.

    Returns
    -------
    dict
        Validated configuration dictionary.
    """
    global _ollama_config_cache, _config_cache_project
    path = _config_path(project_root)
    project_key = str(path.parent) if project_root is None else str(project_root.resolve())

    # Return cached config if available
    if _ollama_config_cache is not None and _config_cache_project == project_key:
        return dict(_ollama_config_cache)

    if not path.exists():
        _ollama_config_cache = dict(DEFAULT_CONFIG)
        _config_cache_project = project_key
        return _ollama_config_cache

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            logger.warning("Ollama config is not a JSON object, using defaults.")
            _ollama_config_cache = dict(DEFAULT_CONFIG)
            _config_cache_project = project_key
            return _ollama_config_cache
        validated = _validate_config(data)
        _ollama_config_cache = validated
        _config_cache_project = project_key
        return validated
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Failed to load Ollama config: %s — using defaults.", exc)
        _ollama_config_cache = dict(DEFAULT_CONFIG)
        _config_cache_project = project_key
        return _ollama_config_cache


def save_config(config: dict, project_root: Optional[Path] = None) -> None:
    """Persist Ollama configuration to file.

    Parameters
    ----------
    config : dict
        Configuration dictionary to save.
    project_root : Path, optional
        Project root directory. If ``None``, uses the global data directory.

    Notes
    -----
    Invalidates the in-memory Ollama config cache after writing.
    """
    path = _config_path(project_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(config, ensure_ascii=False, indent=4) + "\n",
        encoding="utf-8",
    )
    # Invalidate cache after writing
    _invalidate_ollama_cache(project_root)


def get_api_url(config: Optional[dict] = None) -> str:
    """Get the Ollama API chat endpoint URL.

    Parameters
    ----------
    config : dict, optional
        Configuration dictionary. If ``None``, loads from file.

    Returns
    -------
    str
        The API URL (e.g. ``"http://localhost:11434/api/chat"``).
    """
    cfg = config or load_config()
    return cfg.get("api_url", DEFAULT_CONFIG["api_url"])


def get_tags_url(config: Optional[dict] = None) -> str:
    """Get the Ollama tags listing endpoint URL.

    Parameters
    ----------
    config : dict, optional
        Configuration dictionary. If ``None``, loads from file.

    Returns
    -------
    str
        The tags URL (e.g. ``"http://localhost:11434/api/tags"``).
    """
    cfg = config or load_config()
    return cfg.get("tags_url", DEFAULT_CONFIG["tags_url"])


def get_model(config: Optional[dict] = None) -> str:
    """Get the default model name.

    Parameters
    ----------
    config : dict, optional
        Configuration dictionary. If ``None``, loads from file.

    Returns
    -------
    str
        The model name (e.g. ``"qwen2.5-coder:7b"``).
    """
    cfg = config or load_config()
    return cfg.get("model", DEFAULT_CONFIG["model"])


def get_timeout(config: Optional[dict] = None) -> int:
    """Get the API request timeout in seconds.

    Parameters
    ----------
    config : dict, optional
        Configuration dictionary. If ``None``, loads from file.

    Returns
    -------
    int
        Timeout in seconds (default ``900``).
    """
    cfg = config or load_config()
    return int(cfg.get("timeout", DEFAULT_CONFIG["timeout"]))


def get_options(config: Optional[dict] = None) -> dict:
    """Get the Ollama model options.

    Parameters
    ----------
    config : dict, optional
        Configuration dictionary. If ``None``, loads from file.

    Returns
    -------
    dict
        Model options dict.
    """
    cfg = config or load_config()
    return dict(cfg.get("options", DEFAULT_CONFIG["options"]))


def get_verify_ssl(config: Optional[dict] = None) -> bool:
    """Get SSL verification setting for remote Ollama connections.

    Parameters
    ----------
    config : dict, optional
        Configuration dictionary. If ``None``, loads from file.

    Returns
    -------
    bool
        ``True`` to verify SSL certificates, ``False`` to skip verification.
    """
    cfg = config or load_config()
    return cfg.get("verify_ssl", DEFAULT_CONFIG["verify_ssl"])
