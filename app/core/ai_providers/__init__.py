"""AI providers package.

Provides provider adapters for:
- OpenAI (GPT-4o, GPT-4o-mini, etc.)
- Anthropic (Claude 3.5 Sonnet, Opus, etc.)
- Google Gemini (Gemini Pro, Flash, etc.)

Each adapter implements the ``AIProviderBase`` interface so the
application can switch providers transparently.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..ai_provider_base import (
        AIProviderAuthError,
        AIProviderBase,
        AIProviderConnectionError,
        AIProviderError,
    )
else:
    from ..ai_provider_base import (
        AIProviderAuthError,
        AIProviderBase,
        AIProviderConnectionError,
        AIProviderError,
    )

from .anthropic import AnthropicProvider
from .gemini import GeminiProvider
from .openai import OpenAIProvider

__all__ = [
    "AIProviderAuthError",
    "AIProviderBase",
    "AIProviderConnectionError",
    "AIProviderError",
    "AnthropicProvider",
    "GeminiProvider",
    "OpenAIProvider",
    "get_provider",
]

PROVIDER_MAP = {
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
    "gemini": GeminiProvider,
}


def get_provider(
    provider_name: str,
    api_key: str,
    api_url: str | None = None,
) -> "AIProviderBase":
    """Return an ``AIProviderBase`` instance for the given provider.

    Parameters
    ----------
    provider_name : str
        Provider identifier (``"openai"``, ``"anthropic"``, ``"gemini"``).
    api_key : str
        API key for the provider.
    api_url : str, optional
        Override the default API URL.

    Returns
    -------
    AIProviderBase
        A configured provider instance.

    Raises
    ------
    ValueError
        If *provider_name* is not recognised.
    """
    cls = PROVIDER_MAP.get(provider_name.lower())
    if cls is None:
        raise ValueError(
            f"Unknown provider '{provider_name}'. "
            f"Supported: {', '.join(PROVIDER_MAP)}"
        )

    if api_url is None:
        api_url = getattr(cls, "DEFAULT_API_URL", None)

    return cls(api_key=api_key, api_url=api_url)
