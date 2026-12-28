"""Tests for app/core/ollama_config.py."""
import json
import pytest
from pathlib import Path
from unittest.mock import patch

from core.ollama_config import (
    load_config,
    save_config,
    get_api_url,
    get_model,
    get_tags_url,
    get_timeout,
    get_options,
    DEFAULT_CONFIG,
    _config_path,
)


class TestOllamaConfig:
    """Tests for Ollama configuration."""

    def test_default_config(self):
        assert DEFAULT_CONFIG["api_url"] == "http://localhost:11434/api/chat"
        assert DEFAULT_CONFIG["tags_url"] == "http://localhost:11434/api/tags"
        assert DEFAULT_CONFIG["model"] == "qwen2.5-coder:7b"
        assert DEFAULT_CONFIG["timeout"] == 900

    def test_get_model_default(self):
        assert get_model() == "qwen2.5-coder:7b"

    def test_get_model_custom(self):
        config = {"model": "llama3.1:8b"}
        assert get_model(config) == "llama3.1:8b"

    def test_get_api_url_default(self):
        assert get_api_url() == "http://localhost:11434/api/chat"

    def test_get_api_url_custom(self):
        config = {"api_url": "http://192.168.1.100:11434/api/chat"}
        assert get_api_url(config) == "http://192.168.1.100:11434/api/chat"

    def test_get_tags_url_default(self):
        assert get_tags_url() == "http://localhost:11434/api/tags"

    def test_get_timeout_default(self):
        assert get_timeout() == 900

    def test_get_timeout_custom(self):
        config = {"timeout": 300}
        assert get_timeout(config) == 300

    def test_get_options_default(self):
        options = get_options()
        assert options["temperature"] == 0.2
        assert options["num_ctx"] == 16384

    def test_get_options_custom(self):
        config = {"options": {"temperature": 0.8}}
        options = get_options(config)
        assert options["temperature"] == 0.8
        assert options["num_ctx"] == 16384  # default preserved

    def test_load_config_no_file(self, tmp_path):
        config = load_config(tmp_path)
        assert config == DEFAULT_CONFIG

    def test_load_config_with_file(self, tmp_path):
        config_file = tmp_path / "ollama.json"
        config_file.write_text(
            json.dumps({"model": "llama3.1:8b"}),
            encoding="utf-8",
        )
        config = load_config(tmp_path)
        assert config["model"] == "llama3.1:8b"
        assert config["timeout"] == 900  # default preserved

    def test_load_config_invalid_json(self, tmp_path):
        config_file = tmp_path / "ollama.json"
        config_file.write_text("not json", encoding="utf-8")
        config = load_config(tmp_path)
        assert config == DEFAULT_CONFIG

    def test_load_config_non_object(self, tmp_path):
        config_file = tmp_path / "ollama.json"
        config_file.write_text('["array"]', encoding="utf-8")
        config = load_config(tmp_path)
        assert config == DEFAULT_CONFIG

    def test_save_config(self, tmp_path):
        config = {"model": "llama3.1:8b", "timeout": 600}
        save_config(config, tmp_path)

        loaded = json.loads(
            (tmp_path / "ollama.json").read_text(encoding="utf-8")
        )
        assert loaded["model"] == "llama3.1:8b"
        assert loaded["timeout"] == 600

    def test_config_path_default(self):
        path = _config_path()
        assert path.name == "ollama.json"

    def test_config_path_custom(self, tmp_path):
        path = _config_path(tmp_path)
        assert str(path).startswith(str(tmp_path))
