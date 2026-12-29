"""Ollama connection workers using requests with retry."""
import logging
import sys
from pathlib import Path
from urllib.parse import urlparse, urlunparse
from PySide6.QtCore import QThread, Signal

# Ensure core/ is importable when worker is imported directly
_worker_dir = Path(__file__).resolve().parent
_app_dir = _worker_dir.parent
if str(_app_dir) not in sys.path:
    sys.path.insert(0, str(_app_dir))

try:
    from core.ollama_config import (
        get_api_url,
        get_model,
        get_tags_url,
        load_config,
    )
except ImportError:
    from ollama_config import (
        get_api_url,
        get_model,
        get_tags_url,
        load_config,
    )

logger = logging.getLogger(__name__)


def _extract_base_url(api_url: str) -> str:
    """Extract base URL (scheme + netloc) from an Ollama API endpoint.

    Uses urllib.parse to safely handle URLs that may contain API path
    segments like ``/api/chat`` or ``/api/tags``.
    """
    parsed = urlparse(api_url)
    return urlunparse((parsed.scheme, parsed.netloc, "", "", "", ""))


def _ollama_model_available(payload: dict, model: str) -> bool:
    """Return whether the Ollama /api/tags response contains the model."""
    if not isinstance(payload, dict) or not isinstance(model, str):
        return False
    models = payload.get("models")
    if not isinstance(models, list):
        return False
    return any(
        isinstance(item, dict)
        and isinstance(item.get("name"), str)
        and item["name"].casefold() == model.casefold()
        for item in models
    )


class OllamaWorker(QThread):
    result = Signal(str)

    def __init__(self, message: str):
        super().__init__()
        self.message = message
        self._config = load_config()

    def run(self):
        try:
            from core.http_client import OllamaClient

            model = get_model(self._config)
            messages = [
                {
                    "role": "system",
                    "content": (
                        "Ты — CODER команды BLACK AI DEV TEAM. "
                        "Отвечай на русском, пиши качественный код, "
                        "объясняй решения и проверяй безопасность."
                    ),
                },
                {"role": "user", "content": self.message},
            ]

            with OllamaClient(
                base_url=_extract_base_url(get_api_url(self._config)),
                timeout=240,
            ) as client:
                result = client.chat(model=model, messages=messages)

            message = result.get("message")
            if not isinstance(message, dict):
                raise ValueError("Ollama response has no valid message object.")
            content = message.get("content")
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Ollama response contains no usable content.")

            self.result.emit(content)

        except Exception as error:
            logger.error("OllamaWorker failed: %s", error)
            self.result.emit("Ошибка подключения к Ollama: " + str(error))


class OllamaHealthWorker(QThread):
    result = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._config = load_config()

    def run(self):
        try:
            from core.http_client import OllamaClient

            base_url = _extract_base_url(get_tags_url(self._config))
            with OllamaClient(base_url=base_url, timeout=5) as client:
                payload = client.tags()

            if not isinstance(payload, dict) or not isinstance(
                payload.get("models"), list
            ):
                self.result.emit(
                    "error",
                    "Ollama returned an invalid /api/tags response.",
                )
            elif _ollama_model_available(
                payload, get_model(self._config)
            ):
                self.result.emit("online", get_model(self._config))
            else:
                self.result.emit("missing", get_model(self._config))

        except Exception as error:
            logger.error("OllamaHealthWorker failed: %s", error)
            self.result.emit("offline", str(error))
