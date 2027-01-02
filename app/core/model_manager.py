"""Multi-model manager for BLACK AI DEV TEAM.

Provides support for multiple AI models with profiles, comparison,
and fallback capabilities. Supports local (Ollama) and cloud providers
(OpenAI, Anthropic, Gemini).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

# Supported cloud providers
SUPPORTED_PROVIDERS = ["ollama", "openai", "anthropic", "gemini"]


class ModelProfile:
    """Represents a configured AI model profile.

    A model profile encapsulates all parameters needed to communicate
    with a specific AI model (e.g. an Ollama model), including the
    API endpoint, inference parameters, and metadata.

    Parameters
    ----------
    name : str
        Unique identifier for this profile.
    model_name : str
        Name of the AI model (e.g. ``"qwen2.5-coder:7b"`` or ``"gpt-4o"``).
    provider : str, optional
        Provider name: ``"ollama"``, ``"openai"``, ``"anthropic"``, ``"gemini"``.
        Defaults to ``"ollama"``.
    api_url : str, optional
        Base URL of the model API. Defaults to ``"http://localhost:11434"`` for
        Ollama or provider default.
    temperature : float, optional
        Sampling temperature for generation. Defaults to ``0.7``.
    max_tokens : int, optional
        Maximum number of tokens to generate. Defaults to ``4096``.
    num_ctx : int, optional
        Context window size in tokens. Defaults to ``8192``.
    enabled : bool, optional
        Whether this profile is active. Defaults to ``True``.
    description : str, optional
        Human-readable description. Defaults to ``""``.
    """

    name: str
    model_name: str
    provider: str
    api_url: str
    temperature: float
    max_tokens: int
    num_ctx: int
    enabled: bool
    description: str

    def __init__(
        self,
        name: str,
        model_name: str,
        provider: str = "ollama",
        api_url: str = "http://localhost:11434",
        temperature: float = 0.7,
        max_tokens: int = 4096,
        num_ctx: int = 8192,
        enabled: bool = True,
        description: str = "",
    ) -> None:
        """Initialize a ModelProfile.

        Parameters
        ----------
        name : str
            Unique identifier for this profile.
        model_name : str
            Name of the AI model.
        provider : str, optional
            Provider name.
        api_url : str, optional
            Base URL of the model API.
        temperature : float, optional
            Sampling temperature.
        max_tokens : int, optional
            Maximum generation tokens.
        num_ctx : int, optional
            Context window size.
        enabled : bool, optional
            Whether this profile is active.
        description : str, optional
            Human-readable description.
        """
        self.name = name
        self.model_name = model_name
        self.provider = provider if provider else "ollama"
        self.api_url = api_url
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.num_ctx = num_ctx
        self.enabled = enabled
        self.description = description

    def to_dict(self) -> dict:
        """Convert profile to a serialisable dictionary.

        Returns
        -------
        dict
            Dictionary representation of this profile.
        """
        return {
            "name": self.name,
            "model_name": self.model_name,
            "provider": self.provider,
            "api_url": self.api_url,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "num_ctx": self.num_ctx,
            "enabled": self.enabled,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ModelProfile":
        """Create a ModelProfile from a dictionary.

        Parameters
        ----------
        data : dict
            Dictionary with profile fields.

        Returns
        -------
        ModelProfile
            A new instance populated from *data*.
        """
        return cls(
            name=data.get("name", "Unknown"),
            model_name=data.get("model_name", ""),
            provider=data.get("provider", "ollama"),
            api_url=data.get("api_url", "http://localhost:11434"),
            temperature=data.get("temperature", 0.7),
            max_tokens=data.get("max_tokens", 4096),
            num_ctx=data.get("num_ctx", 8192),
            enabled=data.get("enabled", True),
            description=data.get("description", ""),
        )


class ModelManager:
    """Manages multiple AI model profiles and comparisons.

    Persists profiles to a JSON file and provides methods for adding,
    removing, listing, and comparing model configurations.

    Parameters
    ----------
    data_root : Path
        Root directory for storing model profile configuration.
    """

    DEFAULT_CONFIG_FILE: str = "model_profiles.json"

    data_root: Path
    config_file: Path
    profiles: dict[str, ModelProfile]

    def __init__(self, data_root: Path) -> None:
        """Initialize the ModelManager.

        Parameters
        ----------
        data_root : Path
            Root directory for storing model profile configuration.
        """
        self.data_root = data_root.resolve()
        self.config_file = self.data_root / self.DEFAULT_CONFIG_FILE
        self.profiles = {}
        self._load_profiles()

    def _load_profiles(self) -> None:
        """Load model profiles from the JSON config file.

        Reads ``<data_root>/model_profiles.json`` and populates ``self.profiles``.
        Errors are logged but do not raise exceptions.
        """
        try:
            if self.config_file.exists():
                data = json.loads(self.config_file.read_text(encoding="utf-8"))
                for profile_data in data.get("profiles", []):
                    profile = ModelProfile.from_dict(profile_data)
                    self.profiles[profile.name] = profile
        except Exception as error:
            logger.error("Failed to load model profiles: %s", error)

    def _save_profiles(self) -> None:
        """Save model profiles to the JSON config file.

        Writes all profiles to ``<data_root>/model_profiles.json``.
        Errors are logged but do not raise exceptions.
        """
        try:
            data = {
                "version": 1,
                "profiles": [p.to_dict() for p in self.profiles.values()],
            }
            self.config_file.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception as error:
            logger.error("Failed to save model profiles: %s", error)

    def add_profile(self, profile: ModelProfile) -> dict[str, Any]:
        """Add a new model profile.

        Parameters
        ----------
        profile : ModelProfile
            The profile to add.

        Returns
        -------
        dict
            Dictionary with ``"success"`` (bool) and optional ``"message"`` or ``"error"``.
        """
        if not isinstance(profile, ModelProfile):
            return {
                "success": False,
                "error": "Invalid profile type",
            }

        self.profiles[profile.name] = profile
        self._save_profiles()

        return {
            "success": True,
            "message": f"Profile '{profile.name}' added",
        }

    def remove_profile(self, name: str) -> dict[str, Any]:
        """Remove a model profile.

        Parameters
        ----------
        name : str
            Profile name to remove.

        Returns
        -------
        dict
            Dictionary with ``"success"`` (bool) and optional ``"message"`` or ``"error"``.
        """
        if name not in self.profiles:
            return {
                "success": False,
                "error": f"Profile not found: {name}",
            }

        del self.profiles[name]
        self._save_profiles()

        return {
            "success": True,
            "message": f"Profile '{name}' removed",
        }

    def get_profile(self, name: str) -> Optional[ModelProfile]:
        """Get a model profile by name.

        Parameters
        ----------
        name : str
            Profile name.

        Returns
        -------
        ModelProfile or None
            The profile if found, ``None`` otherwise.
        """
        return self.profiles.get(name)

    def list_profiles(self, enabled_only: bool = False) -> list[dict[str, Any]]:
        """List all model profiles.

        Parameters
        ----------
        enabled_only : bool, optional
            If ``True``, only return enabled profiles. Defaults to ``False``.

        Returns
        -------
        list[dict[str, Any]]
            List of profile dictionaries.
        """
        profiles = list(self.profiles.values())

        if enabled_only:
            profiles = [p for p in profiles if p.enabled]

        return [p.to_dict() for p in profiles]

    def set_active_profile(self, name: str) -> dict[str, Any]:
        """Set the active model profile.

        Parameters
        ----------
        name : str
            Profile name to activate.

        Returns
        -------
        dict
            Dictionary with ``"success"`` (bool), ``"profile"`` dict, and optional message.
        """
        if name not in self.profiles:
            return {
                "success": False,
                "error": f"Profile not found: {name}",
            }

        profile = self.profiles[name]

        return {
            "success": True,
            "profile": profile.to_dict(),
            "message": f"Active model set to: {profile.model_name}",
        }

    def get_active_profile(self) -> Optional[dict]:
        """Get the currently active profile.

        Returns
        -------
        dict or None
            Dictionary of the first enabled profile, or ``None`` if none are enabled.
        """
        # Return first enabled profile
        for profile in self.profiles.values():
            if profile.enabled:
                return profile.to_dict()
        return None

    def compare_models(
        self,
        task: str,
        profile_names: list[str] | None = None,
    ) -> dict[str, Any]:
        """Compare multiple models on the same task.

        Sends the same task prompt to each specified model and collects
        their responses for side-by-side comparison.

        Parameters
        ----------
        task : str
            Task prompt to test each model with.
        profile_names : list[str] or None, optional
            List of profile names to compare. If ``None``, uses all enabled profiles.

        Returns
        -------
        dict
            Dictionary with comparison results including:
            - ``"success"`` (bool): Whether comparison succeeded.
            - ``"task"`` (str): The task prompt used.
            - ``"profiles_compared"`` (int): Number of profiles compared.
            - ``"results"`` (dict): Per-profile results with responses.
        """
        if profile_names is None:
            profiles = [name for name, p in self.profiles.items() if p.enabled]
        else:
            profiles = profile_names

        if len(profiles) < 2:
            return {
                "success": False,
                "error": "At least 2 profiles required for comparison",
            }

        results = {}

        for profile_name in profiles:
            profile = self.profiles.get(profile_name)
            if profile is None or not profile.enabled:
                continue

            try:
                from urllib.parse import urlparse

                from app.core.http_client import OllamaClient

                parsed = urlparse(profile.api_url)
                if parsed.scheme not in ("http", "https"):
                    logger.warning(
                        "Skipping profile '%s': invalid URL scheme '%s'",
                        profile_name,
                        parsed.scheme,
                    )
                    continue
                base_url = profile.api_url.replace("/api/chat", "")

                with OllamaClient(base_url=base_url, timeout=120) as client:
                    result = client.chat(
                        model=profile.model_name,
                        messages=[
                            {"role": "system", "content": "You are a helpful assistant."},
                            {"role": "user", "content": task[:2000]},
                        ],
                        options={
                            "temperature": profile.temperature,
                            "num_ctx": profile.num_ctx,
                            "num_predict": profile.max_tokens,
                        },
                    )

                    response = result.get("message", {}).get("content", "")

                    results[profile_name] = {
                        "success": True,
                        "model": profile.model_name,
                        "response": response[:5000],  # Limit response size
                        "response_length": len(response),
                    }

            except Exception as error:
                results[profile_name] = {
                    "success": False,
                    "error": str(error),
                }

        return {
            "success": True,
            "task": task[:200],
            "profiles_compared": len(results),
            "results": results,
        }

    def get_model_stats(self) -> dict[str, Any]:
        """Get statistics about configured models.

        Returns
        -------
        dict
            Dictionary with model statistics including:
            - ``"total_profiles"`` (int): Total number of profiles.
            - ``"enabled_profiles"`` (int): Number of enabled profiles.
            - ``"disabled_profiles"`` (int): Number of disabled profiles.
            - ``"profiles"`` (list): List of all profile dictionaries.
        """
        total = len(self.profiles)
        enabled = sum(1 for p in self.profiles.values() if p.enabled)

        return {
            "total_profiles": total,
            "enabled_profiles": enabled,
            "disabled_profiles": total - enabled,
            "profiles": self.list_profiles(),
        }
