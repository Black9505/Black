"""HTTP client with retry logic for Ollama API calls."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from requests import Session
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)

__all__ = ["OllamaClient", "DEFAULT_RETRY_CONFIG"]

# Default retry config: 3 attempts, backoff 0.5s -> 1s -> 2s
DEFAULT_RETRY_CONFIG = Retry(
    total=3,
    backoff_factor=0.5,
    status_forcelist=(429, 500, 502, 503, 504),
    allowed_methods=["POST", "GET"],
)


class OllamaClient:
    """Thin wrapper around requests with retry and error handling.

    Supports both HTTP and HTTPS connections to local or remote Ollama instances.
    For remote HTTPS servers, SSL verification can be disabled via the
    ``verify_ssl`` parameter (useful for self-signed certificates).
    """

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        timeout: int = 240,
        retry: Optional[Retry] = None,
        verify_ssl: bool = True,
    ):
        # Validate URL scheme to prevent SSRF-like behavior
        from urllib.parse import urlparse

        parsed = urlparse(base_url)
        if parsed.scheme not in ("http", "https"):
            raise ValueError(f"Invalid URL scheme: {parsed.scheme!r}. Only 'http' and 'https' are allowed.")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.verify_ssl = verify_ssl
        self._session: Optional[Session] = None
        self._session = Session()
        self._session.headers.update({"Content-Type": "application/json"})
        if retry is None:
            retry = DEFAULT_RETRY_CONFIG
        adapter = HTTPAdapter(max_retries=retry)
        self._session.mount("http://", adapter)
        self._session.mount("https://", adapter)
        if not verify_ssl:
            import urllib3

            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
            self._session.verify = False

    def chat(
        self,
        model: str,
        messages: list[dict],
        stream: bool = False,
        options: Optional[dict] = None,
    ) -> dict:
        """Send a chat completion request to Ollama."""
        payload: Dict[str, Any] = {
            "model": model,
            "stream": stream,
            "messages": messages,
        }
        if options:
            payload["options"] = options

        try:
            logger.debug("Ollama chat request: model=%s", model)
            response = self._session.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            result = response.json()
            logger.debug("Ollama chat response received")
            return result
        except Exception as exc:
            logger.error("Ollama chat request failed: %s", exc)
            if hasattr(exc, "response") and exc.response is not None:
                logger.error("HTTP status: %s, body: %s", exc.response.status_code, exc.response.text[:500])
            raise

    def tags(self) -> dict:
        """List available Ollama models."""
        try:
            response = self._session.get(
                f"{self.base_url}/api/tags",
                timeout=5,
            )
            response.raise_for_status()
            return response.json()
        except Exception as exc:
            logger.error("Ollama tags request failed: %s", exc)
            raise

    def close(self) -> None:
        if self._session is not None:
            self._session.close()
            self._session = None

    def __enter__(self) -> "OllamaClient":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception as exc:
            logger.debug("Failed to close OllamaClient session during garbage collection: %s", exc)
