"""AI model profiles — presets and custom profiles for Ollama configuration.

Provides predefined profiles (Fast, Quality, Balanced) and support for
custom profiles. Each profile defines temperature, context size, and
prediction limits.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app.core._path_utils import DATA_DIR
from app.core.app_settings import get_setting, set_setting

logger = logging.getLogger(__name__)

__all__ = [
    "AIProfile",
    "AIProfileManager",
    "DEFAULT_PROFILES",
]

PROFILES_FILENAME: str = "ai_profiles.json"

# ---------------------------------------------------------------------------
# Preset profiles
# ---------------------------------------------------------------------------

DEFAULT_PROFILES: dict[str, dict[str, Any]] = {
    "fast": {
        "name": "Быстрый",
        "description": "Низкая температура, малый контекст — для быстрых ответов",
        "temperature": 0.1,
        "num_ctx": 4096,
        "num_predict": 512,
    },
    "balanced": {
        "name": "Сбалансированный",
        "description": "Стандартные настройки — баланс качества и скорости",
        "temperature": 0.2,
        "num_ctx": 16384,
        "num_predict": 4000,
    },
    "quality": {
        "name": "Качественный",
        "description": "Высокая температура, большой контекст — для сложных задач",
        "temperature": 0.5,
        "num_ctx": 32768,
        "num_predict": 8000,
    },
}


class AIProfile:
    """Represents an AI model profile with generation parameters."""

    def __init__(
        self,
        id: str,
        name: str,
        description: str = "",
        temperature: float = 0.2,
        num_ctx: int = 16384,
        num_predict: int = 4000,
        is_preset: bool = False,
    ) -> None:
        self.id = id
        self.name = name
        self.description = description
        self.temperature = temperature
        self.num_ctx = num_ctx
        self.num_predict = num_predict
        self.is_preset = is_preset

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "temperature": self.temperature,
            "num_ctx": self.num_ctx,
            "num_predict": self.num_predict,
            "is_preset": self.is_preset,
        }

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "AIProfile":
        return AIProfile(
            id=data["id"],
            name=data["name"],
            description=data.get("description", ""),
            temperature=data.get("temperature", 0.2),
            num_ctx=data.get("num_ctx", 16384),
            num_predict=data.get("num_predict", 4000),
            is_preset=data.get("is_preset", False),
        )

    def to_ollama_options(self) -> dict[str, Any]:
        """Convert to Ollama API options format."""
        return {
            "temperature": self.temperature,
            "num_ctx": self.num_ctx,
            "num_predict": self.num_predict,
        }


class AIProfileManager:
    """Manages AI model profiles — presets and custom."""

    def __init__(self) -> None:
        self._profiles: dict[str, AIProfile] = {}
        self._load()

    def _load(self) -> None:
        """Load profiles from JSON file, merging with defaults."""
        path = DATA_DIR / PROFILES_FILENAME

        # Start with presets
        for pid, pdata in DEFAULT_PROFILES.items():
            self._profiles[pid] = AIProfile(
                id=pid,
                is_preset=True,
                **pdata,
            )

        if not path.exists():
            return

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                for item in data:
                    if not isinstance(item, dict):
                        continue
                    profile = AIProfile.from_dict(item)
                    if not profile.is_preset:
                        self._profiles[profile.id] = profile
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Failed to load AI profiles: %s", exc)

    def _save(self) -> None:
        """Save custom profiles to JSON file."""
        path = DATA_DIR / PROFILES_FILENAME
        custom = [p.to_dict() for p in self._profiles.values() if not p.is_preset]
        path.write_text(
            json.dumps(custom, ensure_ascii=False, indent=4) + "\n",
            encoding="utf-8",
        )

    def get_profile(self, profile_id: str) -> AIProfile | None:
        """Get a profile by ID."""
        return self._profiles.get(profile_id)

    def list_profiles(self) -> list[dict[str, Any]]:
        """List all profiles."""
        return [p.to_dict() for p in self._profiles.values()]

    def get_active_profile_id(self) -> str:
        """Get the currently active profile ID."""
        return get_setting("ai.active_profile", "balanced")

    def set_active_profile_id(self, profile_id: str) -> None:
        """Set the active profile ID."""
        if profile_id not in self._profiles:
            logger.warning("Unknown profile ID: %s", profile_id)
            return
        set_setting("ai.active_profile", profile_id)

    def get_active_profile(self) -> AIProfile:
        """Get the active profile."""
        profile_id = self.get_active_profile_id()
        return self._profiles.get(profile_id, self._profiles["balanced"])

    def get_active_options(self) -> dict[str, Any]:
        """Get Ollama options for the active profile."""
        return self.get_active_profile().to_ollama_options()

    def add_custom_profile(
        self,
        name: str,
        description: str = "",
        temperature: float = 0.2,
        num_ctx: int = 16384,
        num_predict: int = 4000,
    ) -> AIProfile:
        """Create a new custom profile."""
        import uuid

        profile_id = f"custom_{uuid.uuid4().hex[:8]}"
        profile = AIProfile(
            id=profile_id,
            name=name,
            description=description,
            temperature=temperature,
            num_ctx=num_ctx,
            num_predict=num_predict,
            is_preset=False,
        )
        self._profiles[profile_id] = profile
        self._save()
        return profile

    def delete_custom_profile(self, profile_id: str) -> bool:
        """Delete a custom profile. Presets cannot be deleted."""
        profile = self._profiles.get(profile_id)
        if profile is None or profile.is_preset:
            return False
        del self._profiles[profile_id]
        self._save()
        return True

    def update_profile(
        self,
        profile_id: str,
        name: str | None = None,
        description: str | None = None,
        temperature: float | None = None,
        num_ctx: int | None = None,
        num_predict: int | None = None,
    ) -> bool:
        """Update an existing profile."""
        profile = self._profiles.get(profile_id)
        if profile is None:
            return False

        if name is not None:
            profile.name = name
        if description is not None:
            profile.description = description
        if temperature is not None:
            profile.temperature = temperature
        if num_ctx is not None:
            profile.num_ctx = num_ctx
        if num_predict is not None:
            profile.num_predict = num_predict

        if not profile.is_preset:
            self._save()
        return True


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------

__all__ = [
    "DEFAULT_PROFILES",
    "PROFILES_FILENAME",
    "AIProfile",
    "AIProfileManager",
]
