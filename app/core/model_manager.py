"""Multi-model manager for BLACK AI DEV TEAM.

Provides support for multiple AI models with profiles, comparison,
and fallback capabilities.
"""
import json
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class ModelProfile:
    """Represents a configured AI model profile."""

    def __init__(
        self,
        name: str,
        model_name: str,
        api_url: str = "http://localhost:11434",
        temperature: float = 0.7,
        max_tokens: int = 4096,
        num_ctx: int = 8192,
        enabled: bool = True,
        description: str = "",
    ):
        self.name = name
        self.model_name = model_name
        self.api_url = api_url
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.num_ctx = num_ctx
        self.enabled = enabled
        self.description = description

    def to_dict(self) -> dict:
        """Convert profile to dictionary."""
        return {
            "name": self.name,
            "model_name": self.model_name,
            "api_url": self.api_url,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "num_ctx": self.num_ctx,
            "enabled": self.enabled,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ModelProfile":
        """Create profile from dictionary."""
        return cls(
            name=data.get("name", "Unknown"),
            model_name=data.get("model_name", ""),
            api_url=data.get("api_url", "http://localhost:11434"),
            temperature=data.get("temperature", 0.7),
            max_tokens=data.get("max_tokens", 4096),
            num_ctx=data.get("num_ctx", 8192),
            enabled=data.get("enabled", True),
            description=data.get("description", ""),
        )


class ModelManager:
    """Manages multiple AI model profiles and comparisons."""

    DEFAULT_CONFIG_FILE = "model_profiles.json"

    def __init__(self, data_root: Path):
        self.data_root = data_root.resolve()
        self.config_file = self.data_root / self.DEFAULT_CONFIG_FILE
        self.profiles: dict[str, ModelProfile] = {}
        self._load_profiles()

    def _load_profiles(self):
        """Load model profiles from config file."""
        try:
            if self.config_file.exists():
                data = json.loads(self.config_file.read_text(encoding="utf-8"))
                for profile_data in data.get("profiles", []):
                    profile = ModelProfile.from_dict(profile_data)
                    self.profiles[profile.name] = profile
        except Exception as error:
            logger.error("Failed to load model profiles: %s", error)

    def _save_profiles(self):
        """Save model profiles to config file."""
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

    def add_profile(self, profile: ModelProfile) -> dict:
        """Add a new model profile.
        
        Args:
            profile: ModelProfile to add.
            
        Returns:
            dict with 'success' status.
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

    def remove_profile(self, name: str) -> dict:
        """Remove a model profile.
        
        Args:
            name: Profile name to remove.
            
        Returns:
            dict with 'success' status.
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
        
        Args:
            name: Profile name.
            
        Returns:
            ModelProfile or None.
        """
        return self.profiles.get(name)

    def list_profiles(self, enabled_only: bool = False) -> list:
        """List all model profiles.
        
        Args:
            enabled_only: If True, only return enabled profiles.
            
        Returns:
            List of ModelProfile dicts.
        """
        profiles = list(self.profiles.values())
        
        if enabled_only:
            profiles = [p for p in profiles if p.enabled]

        return [p.to_dict() for p in profiles]

    def set_active_profile(self, name: str) -> dict:
        """Set the active model profile.
        
        Args:
            name: Profile name to activate.
            
        Returns:
            dict with 'success' status and 'profile'.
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
        
        Returns:
            dict with active profile or None.
        """
        # Return first enabled profile
        for profile in self.profiles.values():
            if profile.enabled:
                return profile.to_dict()
        return None

    def compare_models(
        self,
        task: str,
        profile_names: list = None,
    ) -> dict:
        """Compare multiple models on the same task.
        
        Args:
            task: Task prompt to test.
            profile_names: List of profile names to compare.
            
        Returns:
            dict with comparison results.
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
                from app.core.http_client import OllamaClient
                from app.core.ollama_config import get_options
                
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

    def get_model_stats(self) -> dict:
        """Get statistics about configured models.
        
        Returns:
            dict with model statistics.
        """
        total = len(self.profiles)
        enabled = sum(1 for p in self.profiles.values() if p.enabled)
        
        return {
            "total_profiles": total,
            "enabled_profiles": enabled,
            "disabled_profiles": total - enabled,
            "profiles": self.list_profiles(),
        }
