"""Language manager — loads translations from JSON files."""
import json
import os
import sys
import tempfile
from pathlib import Path


class LanguageManager:
    SUPPORTED_LANGUAGES = ("ru", "en")
    DEFAULT_LANGUAGE = "ru"

    def __init__(self, config_path=None):
        if config_path is None:
            project_root = (
                Path(sys.executable).resolve().parent
                if getattr(sys, "frozen", False)
                else Path(__file__).resolve().parents[2]
            )
            config_path = project_root / "data" / "language.json"

        self.config_path = Path(config_path)
        self.config_path.parent.mkdir(parents=True, exist_ok=True)

        self.language = self.DEFAULT_LANGUAGE
        self._translations = {}
        self._load_all()
        self.load()

    def _load_all(self):
        """Load all translation JSON files."""
        trans_dir = Path(__file__).resolve().parent / ".." / "data" / "translations"
        if not trans_dir.exists():
            return
        for json_file in sorted(trans_dir.glob("*.json")):
            try:
                data = json.loads(json_file.read_text(encoding="utf-8"))
                for lang, keys in data.items():
                    if lang not in self._translations:
                        self._translations[lang] = {}
                    self._translations[lang].update(keys)
            except (OSError, json.JSONDecodeError):
                pass

    def load(self):
        if not self.config_path.exists():
            self.save()
            return

        try:
            data = json.loads(
                self.config_path.read_text(encoding="utf-8")
            )
            language = data.get("language", self.DEFAULT_LANGUAGE)
            if language in self.SUPPORTED_LANGUAGES:
                self.language = language
            else:
                self.language = self.DEFAULT_LANGUAGE
        except (OSError, json.JSONDecodeError, AttributeError):
            self.language = self.DEFAULT_LANGUAGE

    def save(self):
        data = {"language": self.language}
        content = json.dumps(data, ensure_ascii=False, indent=4)
        temporary_path = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="",
                dir=str(self.config_path.parent),
                prefix=f".{self.config_path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                temporary_file.write(content)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())

            os.replace(temporary_path, self.config_path)
            temporary_path = None

        finally:
            if temporary_path is not None:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    pass

    def set_language(self, language):
        language = str(language).lower().strip()
        if language not in self.SUPPORTED_LANGUAGES:
            raise ValueError(f"Unsupported language: {language}")

        previous_language = self.language
        self.language = language

        try:
            self.save()
        except Exception:
            self.language = previous_language
            raise

        return True

    def get(self, key, default=None):
        translations = self._translations.get(self.language, {})
        return translations.get(key, default if default is not None else key)

    def get_language(self):
        return self.language

    def get_available_languages(self):
        return {
            "ru": self._translations.get("ru", {}).get(
                "settings.language_ru", "Русский"
            ),
            "en": self._translations.get("en", {}).get(
                "settings.language_en", "English"
            ),
        }

    def get_dashboard_translations(self):
        """Return dashboard card translations for the current language.

        Returns a dict mapping original_title -> (translated_title, translated_detail).
        """
        lang_translations = self._translations.get(self.language, {})
        dashboard = {}
        for key, value in lang_translations.items():
            if isinstance(value, tuple) and len(value) == 2:
                dashboard[key] = value
        return dashboard
