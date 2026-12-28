"""Ollama connection and model configuration."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "api_url": "http://localhost:11434/api/chat",
    "tags_url": "http://localhost:11434/api/tags",
    "model": "qwen2.5-coder:7b",
    "timeout": 900,
    "options": {
        "temperature": 0.2,
        "num_ctx": 16384,
        "num_predict": 4000,
    },
}

CONFIG_FILENAME = "ollama.json"


def _config_path(project_root: Optional[Path] = None) -> Path:
    """Return the path to the Ollama config file."""
    if project_root is None:
        return Path(__file__).resolve().parent.parent / "data" / CONFIG_FILENAME
    return project_root / "data" / CONFIG_FILENAME


def load_config(project_root: Optional[Path] = None) -> dict:
    """Load Ollama configuration from file, falling back to defaults."""
    path = _config_path(project_root)
    if not path.exists():
        return dict(DEFAULT_CONFIG)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            logger.warning("Ollama config is not a JSON object, using defaults.")
            return dict(DEFAULT_CONFIG)
        merged = dict(DEFAULT_CONFIG)
        merged.update(data)
        return merged
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Failed to load Ollama config: %s — using defaults.", exc)
        return dict(DEFAULT_CONFIG)


def save_config(config: dict, project_root: Optional[Path] = None) -> None:
    """Persist Ollama configuration to file."""
    path = _config_path(project_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(config, ensure_ascii=False, indent=4) + "\n",
        encoding="utf-8",
    )


def get_api_url(config: Optional[dict] = None) -> str:
    cfg = config or load_config()
    return cfg.get("api_url", DEFAULT_CONFIG["api_url"])


def get_tags_url(config: Optional[dict] = None) -> str:
    cfg = config or load_config()
    return cfg.get("tags_url", DEFAULT_CONFIG["tags_url"])


def get_model(config: Optional[dict] = None) -> str:
    cfg = config or load_config()
    return cfg.get("model", DEFAULT_CONFIG["model"])


def get_timeout(config: Optional[dict] = None) -> int:
    cfg = config or load_config()
    return int(cfg.get("timeout", DEFAULT_CONFIG["timeout"]))


def get_options(config: Optional[dict] = None) -> dict:
    cfg = config or load_config()
    return dict(cfg.get("options", DEFAULT_CONFIG["options"]))
