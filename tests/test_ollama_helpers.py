import unittest

from app.main import ollama_model_available


class OllamaModelHelperTests(unittest.TestCase):
    def test_finds_exact_model_name(self):
        self.assertTrue(
            ollama_model_available(
                {
                    "models": [
                        {"name": "qwen2.5-coder:7b", "size": 123},
                    ]
                }
            )
        )

    def test_rejects_missing_or_invalid_output(self):
        self.assertFalse(
            ollama_model_available({"models": [{"name": "llama3.2:3b"}]})
        )
        self.assertFalse(ollama_model_available({"models": "invalid"}))
        self.assertFalse(ollama_model_available(None))
        self.assertFalse(ollama_model_available("qwen2.5-coder:7b", None))

    def test_requires_exact_tag(self):
        self.assertFalse(
            ollama_model_available(
                {"models": [{"name": "qwen2.5-coder:14b"}]}
            )
        )
