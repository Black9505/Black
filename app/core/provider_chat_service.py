"""Provider-aware chat service.

Routes chat requests to the correct AI provider (Ollama, OpenAI,
Anthropic, Gemini) based on the model profile configuration.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


class ProviderChatService:
    """Service class that routes chat requests to the correct provider.

    Parameters
    ----------
    model_manager : Any, optional
        A ``ModelManager`` instance for loading model profiles.
    language_manager : Any, optional
        A language manager for i18n support.
    """

    model_manager: Any
    language_manager: Any

    def __init__(
        self,
        model_manager: Any = None,
        language_manager: Any = None,
    ) -> None:
        self.model_manager = model_manager
        self.language_manager = language_manager

    async def chat(
        self,
        profile_name: str,
        messages: list[dict[str, str]],
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Send a chat request using the specified model profile.

        Parameters
        ----------
        profile_name : str
            Name of the model profile to use.
        messages : list[dict[str, str]]
            Chat messages.
        **kwargs
            Additional parameters forwarded to the provider.

        Returns
        -------
        dict
            Dictionary with ``"success"`` (bool), ``"response"`` (str),
            and optional ``"error"`` (str).
        """
        if self.model_manager is None:
            return {
                "success": False,
                "error": self._t("chat.service_not_available"),
            }

        profile = self.model_manager.get_profile(profile_name)
        if profile is None:
            return {
                "success": False,
                "error": self._t("chat.profile_not_found").format(name=profile_name),
            }

        provider = profile.provider.lower()

        try:
            if provider == "ollama":
                return await self._chat_ollama(profile, messages, **kwargs)
            elif provider == "openai":
                return await self._chat_openai(profile, messages, **kwargs)
            elif provider == "anthropic":
                return await self._chat_anthropic(profile, messages, **kwargs)
            elif provider == "gemini":
                return await self._chat_gemini(profile, messages, **kwargs)
            else:
                return {
                    "success": False,
                    "error": self._t("chat.unknown_provider").format(provider=provider),
                }
        except Exception as error:
            logger.error("Provider chat failed for '%s': %s", profile_name, error)
            return {
                "success": False,
                "error": str(error),
            }

    async def _chat_ollama(
        self,
        profile: Any,
        messages: list[dict[str, str]],
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Send chat request to Ollama."""
        from app.core.http_client import OllamaClient
        from app.core.ollama_config import get_api_url, get_options

        base_url = get_api_url() or profile.api_url or "http://localhost:11434"
        options = get_options()
        options.update(kwargs)

        with OllamaClient(base_url=base_url, timeout=120) as client:
            result = client.chat(
                model=profile.model_name,
                messages=messages,
                options=options,
            )

        response = result.get("message", {}).get("content", "")
        return {
            "success": True,
            "response": response,
            "model": profile.model_name,
            "provider": "ollama",
        }

    async def _chat_openai(
        self,
        profile: Any,
        messages: list[dict[str, str]],
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Send chat request to OpenAI."""
        from app.core.api_keyring import get_keyring_manager
        from app.core.ai_providers import OpenAIProvider

        keyring = get_keyring_manager()
        api_key = keyring.get_api_key("openai")

        if not api_key:
            return {
                "success": False,
                "error": self._t("chat.api_key_missing").format(provider="OpenAI"),
            }

        provider = OpenAIProvider(api_key=api_key, api_url=profile.api_url)
        response_text = await provider.chat(
            messages=messages,
            model=profile.model_name,
            temperature=profile.temperature,
            max_tokens=profile.max_tokens,
            num_ctx=profile.num_ctx,
            **kwargs,
        )

        return {
            "success": True,
            "response": response_text,
            "model": profile.model_name,
            "provider": "openai",
        }

    async def _chat_anthropic(
        self,
        profile: Any,
        messages: list[dict[str, str]],
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Send chat request to Anthropic."""
        from app.core.api_keyring import get_keyring_manager
        from app.core.ai_providers import AnthropicProvider

        keyring = get_keyring_manager()
        api_key = keyring.get_api_key("anthropic")

        if not api_key:
            return {
                "success": False,
                "error": self._t("chat.api_key_missing").format(provider="Anthropic"),
            }

        provider = AnthropicProvider(api_key=api_key, api_url=profile.api_url)
        response_text = await provider.chat(
            messages=messages,
            model=profile.model_name,
            temperature=profile.temperature,
            max_tokens=profile.max_tokens,
            num_ctx=profile.num_ctx,
            **kwargs,
        )

        return {
            "success": True,
            "response": response_text,
            "model": profile.model_name,
            "provider": "anthropic",
        }

    async def _chat_gemini(
        self,
        profile: Any,
        messages: list[dict[str, str]],
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Send chat request to Google Gemini."""
        from app.core.api_keyring import get_keyring_manager
        from app.core.ai_providers import GeminiProvider

        keyring = get_keyring_manager()
        api_key = keyring.get_api_key("gemini")

        if not api_key:
            return {
                "success": False,
                "error": self._t("chat.api_key_missing").format(provider="Gemini"),
            }

        provider = GeminiProvider(api_key=api_key, api_url=profile.api_url)
        response_text = await provider.chat(
            messages=messages,
            model=profile.model_name,
            temperature=profile.temperature,
            max_tokens=profile.max_tokens,
            num_ctx=profile.num_ctx,
            **kwargs,
        )

        return {
            "success": True,
            "response": response_text,
            "model": profile.model_name,
            "provider": "gemini",
        }

    def _t(self, key: str, **kwargs: Any) -> str:
        """Translate a key using the language manager."""
        if self.language_manager:
            return self.language_manager.get(key, key).format(**kwargs)
        return key.format(**kwargs) if kwargs else key
