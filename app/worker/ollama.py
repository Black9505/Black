"""Ollama connection workers."""
import json
import logging
import sys
import urllib.request
import urllib.error
from pathlib import Path
from PySide6.QtCore import QThread, Signal

_app_dir = Path(__file__).resolve().parent.parent
if str(_app_dir) not in sys.path:
    sys.path.insert(0, str(_app_dir))

from ollama_config import (
    get_api_url,
    get_model,
    get_tags_url,
    load_config,
)

logger = logging.getLogger(__name__)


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
            payload = {
                "model": get_model(self._config),
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Ты — CODER команды BLACK AI DEV TEAM. "
                            "Отвечай на русском, пиши качественный код, "
                            "объясняй решения и проверяй безопасность."
                        ),
                    },
                    {"role": "user", "content": self.message},
                ],
                "stream": False,
            }

            data = json.dumps(payload).encode("utf-8")
            request = urllib.request.Request(
                get_api_url(self._config),
                data=data,
                headers={"Content-Type": "application/json"},
                method="POST",
            )

            with urllib.request.urlopen(request, timeout=240) as response:
                answer = json.loads(response.read().decode("utf-8"))
                if not isinstance(answer, dict):
                    raise ValueError("Ollama returned an invalid JSON object.")
                message = answer.get("message")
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

    def __init__(self):
        super().__init__()
        self._config = load_config()

    def run(self):
        request = urllib.request.Request(
            get_tags_url(self._config), method="GET"
        )
        try:
            with urllib.request.urlopen(request, timeout=4) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            self.result.emit("offline", str(error))
            return
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            self.result.emit("error", str(error))
            return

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
