"""Abstract base class for AI providers."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any

logger = logging.getLogger(__name__)


class AIProviderError(Exception):
    """Base exception for provider errors."""


class AIProviderConnectionError(AIProviderError):
    """Raised when provider API is unreachable."""


class AIProviderAuthError(AIProviderError):
    """Raised when API key is invalid."""


class AIProviderBase(ABC):
    """Abstract base class for all AI providers.

    Each provider (OpenAI, Anthropic, Gemini) must implement
    ``chat()``, ``list_models()``, and ``validate_key()``.
    """

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Return provider display name, e.g. 'OpenAI'."""

    @abstractmethod
    async def chat(
        self,
        messages: list[dict[str, str]],
        model: str,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        num_ctx: int = 8192,
        **kwargs: Any,
    ) -> str:
        """Send a chat request and return the assistant's response text.

        Parameters
        ----------
        messages : list[dict[str, str]]
            Chat messages in ``[{"role": "user"|"assistant"|"system", "content": "..."}]`` format.
        model : str
            Model identifier (e.g. ``"gpt-4o"``).
        temperature : float
            Sampling temperature.
        max_tokens : int
            Maximum tokens to generate.
        num_ctx : int
            Context window size (provider-specific).
        **kwargs
            Additional provider-specific parameters.

        Returns
        -------
        str
            The assistant's response text.

        Raises
        ------
        AIProviderAuthError
            If the API key is invalid.
        AIProviderConnectionError
            If the provider API is unreachable.
        AIProviderError
            For other provider errors.
        """

    @abstractmethod
    async def list_models(self) -> list[str]:
        """Return a list of available model identifiers.

        Returns
        -------
        list[str]
            Model names (e.g. ``["gpt-4o", "gpt-4o-mini"]``).
        """

    @abstractmethod
    async def validate_key(self, api_key: str) -> bool:
        """Validate that an API key is accepted by the provider.

        Parameters
        ----------
        api_key : str
            The API key to validate.

        Returns
        -------
        bool
            ``True`` if the key is valid, ``False`` otherwise.
        """

    def format_messages_for_provider(self, messages: list[dict[str, str]]) -> list[dict[str, Any]]:
        """Convert standard message format to provider-specific format.

        Override in subclasses as needed. Default passes through unchanged.

        Parameters
        ----------
        messages : list[dict[str, str]]
            Standard messages.

        Returns
        -------
        list[dict[str, Any]]
            Provider-formatted messages.
        """
        return messages  # type: ignore[return-value]
