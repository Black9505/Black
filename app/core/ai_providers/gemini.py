"""Google Gemini API provider adapter."""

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


class GeminiProvider(AIProviderBase):
    """Google Gemini API adapter (Gemini Pro, Pro Vision, etc.).

    Uses the ``google-generativeai`` SDK when available, falls back to
    direct HTTP calls via ``aiohttp``.
    """

    PROVIDER_NAME = "Gemini"
    DEFAULT_API_URL = "https://generativelanguage.googleapis.com/v1beta"
    DEFAULT_MODEL = "gemini-1.5-pro"

    AVAILABLE_MODELS = [
        "gemini-1.5-pro",
        "gemini-1.5-flash",
        "gemini-1.0-pro",
        "gemini-pro-vision",
    ]

    def __init__(self, api_key: str, api_url: str = DEFAULT_API_URL) -> None:
        self.api_key = api_key
        self.api_url = api_url.rstrip("/")

    @property
    def provider_name(self) -> str:
        return self.PROVIDER_NAME

    def format_messages_for_provider(
        self, messages: list[dict[str, str]]
    ) -> tuple[str | None, list[dict[str, Any]]]:
        """Convert standard messages to Gemini format.

        Gemini expects a system instruction (prompt) and a list of
        user/assistant messages with ``"user"`` and ``"model"`` roles.
        """
        system = ""
        formatted = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "system":
                system = content
            elif role == "user":
                formatted.append({"role": "user", "parts": [content]})
            elif role == "assistant":
                formatted.append({"role": "model", "parts": [content]})
        return system, formatted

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
        import google.generativeai as genai

        system, formatted = self.format_messages_for_provider(messages)

        genai.configure(api_key=self.api_key)
        gen_model = genai.GenerativeModel(model_name=model, system_instruction=system)

        # Convert user/model roles back to chat format
        chat = gen_model.start_chat()
        for msg in formatted[:-1]:
            role = msg["role"]
            content = msg["parts"][0]
            if role == "user":
                chat.send_message(content)
            else:
                # model role - send as user to continue context
                chat.send_message(content)

        last_msg = formatted[-1]
        response = chat.send_message(last_msg["parts"][0], generation_config={
            "temperature": temperature,
            "max_output_tokens": max_tokens,
            **kwargs,
        })
        return response.text

    async def _chat_with_http(
        self,
        messages: list[dict[str, str]],
        model: str,
        temperature: float,
        max_tokens: int,
        **kwargs: Any,
    ) -> str:
        import aiohttp

        system, formatted = self.format_messages_for_provider(messages)
        url = f"{self.api_url}/{model}:generateContent"

        payload = {
            "contents": formatted,
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
                **kwargs,
            },
        }
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}

        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{url}?key={self.api_key}",
                json=payload,
                timeout=aiohttp.ClientTimeout(total=120),
            ) as resp:
                if resp.status == 400 or resp.status == 404:
                    body = await resp.text()
                    if "API key not valid" in body:
                        raise AIProviderAuthError("Gemini API key is invalid")
                    raise AIProviderError(f"Gemini error: {body}")
                if resp.status >= 400:
                    body = await resp.text()
                    raise AIProviderError(f"Gemini error: {body}")

                data = await resp.json()
                return data["candidates"][0]["content"]["parts"][0]["text"]

    async def list_models(self) -> list[str]:
        try:
            return await self._list_with_sdk()
        except ImportError:
            return list(self.AVAILABLE_MODELS)

    async def _list_with_sdk(self) -> list[str]:
        import google.generativeai as genai

        genai.configure(api_key=self.api_key)
        models = genai.list_models()
        return [m.name for m in models]  # type: ignore[attr-defined]

    async def validate_key(self, api_key: str) -> bool:
        self.api_key = api_key
        try:
            await self.list_models()
            return True
        except (AIProviderAuthError, Exception):
            return False
