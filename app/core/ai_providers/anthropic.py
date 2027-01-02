"""Anthropic Claude API provider adapter."""

from __future__ import annotations

import logging
from typing import Any

from ..ai_provider_base import (
    AIProviderAuthError,
    AIProviderBase,
    AIProviderConnectionError,
    AIProviderError,
)

logger = logging.getLogger(__name__)


class AnthropicProvider(AIProviderBase):
    """Anthropic Claude API adapter (Claude 3.5 Sonnet, Opus, etc.).

    Uses the ``anthropic`` Python SDK when available, falls back to
    direct HTTP calls via ``aiohttp``.
    """

    PROVIDER_NAME = "Anthropic"
    DEFAULT_API_URL = "https://api.anthropic.com"
    DEFAULT_MODEL = "claude-3-5-sonnet-20241022"

    AVAILABLE_MODELS = [
        "claude-3-5-sonnet-20241022",
        "claude-3-5-haiku-20241022",
        "claude-3-opus-20240229",
        "claude-3-sonnet-20240229",
    ]

    def __init__(self, api_key: str, api_url: str = DEFAULT_API_URL) -> None:
        self.api_key = api_key
        self.api_url = api_url.rstrip("/")

    @property
    def provider_name(self) -> str:
        return self.PROVIDER_NAME

    def format_messages_for_provider(
        self, messages: list[dict[str, str]]
    ) -> list[dict[str, Any]]:
        """Convert standard messages to Anthropic format.

        Anthropic expects separate system message and messages array.
        """
        system = ""
        formatted = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "system":
                system = content
            elif role == "user":
                formatted.append({"role": "user", "content": content})
            elif role == "assistant":
                formatted.append({"role": "assistant", "content": content})
        return {"system": system, "messages": formatted}  # type: ignore[return-value]

    async def chat(
        self,
        messages: list[dict[str, str]],
        model: str = DEFAULT_MODEL,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        num_ctx: int = 8192,
        **kwargs: Any,
    ) -> str:
        try:
            return await self._chat_with_sdk(
                messages, model, temperature, max_tokens, **kwargs
            )
        except ImportError:
            return await self._chat_with_http(
                messages, model, temperature, max_tokens, **kwargs
            )

    async def _chat_with_sdk(
        self,
        messages: list[dict[str, str]],
        model: str,
        temperature: float,
        max_tokens: int,
        **kwargs: Any,
    ) -> str:
        from anthropic import AsyncAnthropic

        formatted = self.format_messages_for_provider(messages)
        client = AsyncAnthropic(api_key=self.api_key, base_url=self.api_url)

        response = await client.messages.create(
            model=model,
            system=formatted.get("system", ""),
            messages=formatted.get("messages", []),
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs,
        )

        return response.content[0].text

    async def _chat_with_http(
        self,
        messages: list[dict[str, str]],
        model: str,
        temperature: float,
        max_tokens: int,
        **kwargs: Any,
    ) -> str:
        import aiohttp

        formatted = self.format_messages_for_provider(messages)
        url = f"{self.api_url}/v1/messages"
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model,
            "system": formatted.get("system", ""),
            "messages": formatted.get("messages", []),
            "temperature": temperature,
            "max_tokens": max_tokens,
            **kwargs,
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=120)) as resp:
                if resp.status == 401 or resp.status == 403:
                    raise AIProviderAuthError("Anthropic API key is invalid")
                if resp.status >= 400:
                    body = await resp.text()
                    raise AIProviderError(f"Anthropic error: {body}")

                data = await resp.json()
                return data["content"][0]["text"]

    async def list_models(self) -> list[str]:
        try:
            return await self._list_with_sdk()
        except ImportError:
            return list(self.AVAILABLE_MODELS)

    async def _list_with_sdk(self) -> list[str]:
        from anthropic import AsyncAnthropic

        client = AsyncAnthropic(api_key=self.api_key, base_url=self.api_url)
        models = await client.models.list()
        return [m.id for m in models.data]  # type: ignore[attr-defined]

    async def validate_key(self, api_key: str) -> bool:
        self.api_key = api_key
        try:
            await self.list_models()
            return True
        except (AIProviderAuthError, Exception):
            return False
