"""AI fallback service — graceful degradation when Ollama is unavailable.

Provides automatic fallback to cloud AI providers when local Ollama instance
is not running or unavailable.
"""

from __future__ import annotations

import logging
import os
import socket
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

__all__ = ["AIFallbackService", "FallbackChoice"]


class FallbackChoice:
    """User's choice for fallback."""

    CLOUD = "cloud"
    CANCEL = "cancel"


class AIFallbackService:
    """Manages AI fallback when Ollama is unavailable.

    Features:
    - Check Ollama availability via socket connection
    - List available cloud providers (OpenAI, Anthropic, Gemini)
    - Check API key availability for each provider
    - Provide user-friendly fallback dialog data
    """

    OLLAMA_DEFAULT_PORT = 11434

    def __init__(self) -> None:
        self._ollama_available: Optional[bool] = None
        self._ollama_url: str = os.environ.get("OLLAMA_HOST", "http://localhost:11434")

    def check_ollama_availability(self, url: str | None = None, port: int | None = None) -> bool:
        """Check if Ollama is reachable via HTTP.

        Tries to connect to Ollama API endpoint. Returns True if reachable.
        """
        target_url = url or self._ollama_url
        target_port = port or self.OLLAMA_DEFAULT_PORT

        # Parse URL to get host and port
        try:
            clean_url = target_url.replace("http://", "").replace("https://", "")
            host_part = clean_url.split(":")[0].split("/")[0]
            port_part = clean_url.split(":")[1].split("/")[0] if ":" in clean_url else str(target_port)
            host = host_part
            port = int(port_part)
        except (ValueError, IndexError):
            host = "localhost"
            port = target_port

        try:
            with socket.create_connection((host, port), timeout=3):
                return True
        except (socket.timeout, socket.error, OSError):
            return False

    def get_fallback_options(self) -> list[dict[str, Any]]:
        """Get list of available cloud AI providers for fallback.

        Returns list of dicts with provider info and API key status.
        """
        from app.core.api_keyring import get_keyring_manager

        keyring = get_keyring_manager()
        providers = []

        # OpenAI
        openai_key = keyring.get_api_key("openai")
        providers.append({
            "name": "OpenAI",
            "provider": "openai",
            "has_key": bool(openai_key),
            "models": ["gpt-4o", "gpt-4o-mini", "gpt-3.5-turbo"],
            "free_tier": False,
            "trial_info": "No free tier, paid only",
            "link": "https://platform.openai.com/api-keys",
        })

        # Anthropic
        anthropic_key = keyring.get_api_key("anthropic")
        providers.append({
            "name": "Anthropic",
            "provider": "anthropic",
            "has_key": bool(anthropic_key),
            "models": ["claude-3.5-sonnet", "claude-3-opus", "claude-3-haiku"],
            "free_tier": True,
            "trial_info": "$5 free credit on sign-up",
            "link": "https://console.anthropic.com/settings/keys",
        })

        # Gemini
        gemini_key = keyring.get_api_key("gemini")
        providers.append({
            "name": "Google Gemini",
            "provider": "gemini",
            "has_key": bool(gemini_key),
            "models": ["gemini-2.0-flash", "gemini-1.5-pro"],
            "free_tier": True,
            "trial_info": "Free tier available (60 req/min)",
            "link": "https://aistudio.google.com/apikey",
        })

        return providers

    def show_fallback_dialog(self) -> FallbackChoice:
        """Show fallback dialog to user. Returns user's choice.

        Note: This is a placeholder — actual dialog is shown in UI.
        """
        return FallbackChoice.CANCEL

    def reset_cache(self) -> None:
        """Reset availability cache."""
        self._ollama_available = None
