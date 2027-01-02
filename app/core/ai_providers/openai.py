"""OpenAI API provider adapter."""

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


class OpenAIProvider(AIProviderBase):
    """OpenAI API adapter (GPT-4o, GPT-4o-mini, etc.).

    Uses the ``openai`` Python SDK when available, falls back to
    direct HTTP calls via ``aiohttp`` if the SDK is not installed.
    """

    PROVIDER_NAME = "OpenAI"
    DEFAULT_API_URL = "https://api.openai.com/v1"
    DEFAULT_MODEL = "gpt-4o-mini"

    AVAILABLE_MODELS = [
        "gpt-4o",
        "gpt-4o-mini",
        "gpt-4-turbo",
        "gpt-4",
        "gpt-3.5-turbo",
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
        """OpenAI expects 'content' as a string or list. Pass through."""
        return messages  # type: ignore[return-value]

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
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=self.api_key, base_url=self.api_url)
        formatted = self.format_messages_for_provider(messages)

        response = await client.chat.completions.create(
            model=model,
            messages=formatted,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs,
        )

        choice = response.choices[0]
        return choice.message.content  # type: ignore[union-attr]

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
        url = f"{self.api_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model,
            "messages": formatted,
            "temperature": temperature,
            "max_tokens": max_tokens,
            **kwargs,
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=120)) as resp:
                if resp.status == 401:
                    raise AIProviderAuthError("OpenAI API key is invalid")
                if resp.status >= 400:
                    body = await resp.text()
                    raise AIProviderError(f"OpenAI error: {body}")

                data = await resp.json()
                return data["choices"][0]["message"]["content"]

    async def list_models(self) -> list[str]:
        try:
            return await self._list_with_sdk()
        except ImportError:
            return list(self.AVAILABLE_MODELS)

    async def _list_with_sdk(self) -> list[str]:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=self.api_key, base_url=self.api_url)
        models = await client.models.list()
        return [m.id for m in models.data]  # type: ignore[attr-defined]

    async def validate_key(self, api_key: str) -> bool:
        self.api_key = api_key
        try:
            await self.list_models()
            return True
        except (AIProviderAuthError, Exception):
            return False
