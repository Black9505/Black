"""Changelog page widget — shows update history."""

from pathlib import Path

from PySide6.QtWidgets import QLabel, QPushButton, QSizePolicy, QTextEdit, QVBoxLayout, QWidget


class ChangelogPage(QWidget):
    """Changelog page — displays update history."""

    def __init__(self, parent=None, language_manager=None, app_root=None):
        super().__init__(parent)
        self.language_manager = language_manager
        self.app_root = app_root
        self._build_ui()
        self._load_changelog()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # Header row with title and refresh button
        header = QVBoxLayout()
        title = QLabel(self.language_manager.get("changelog.title", "ОБНОВЛЕНИЯ"))
        title.setObjectName("PageTitle")
        header.addWidget(title)

        subtitle = QLabel(self.language_manager.get("changelog.subtitle", "История изменений и обновлений"))
        subtitle.setObjectName("Muted")
        header.addWidget(subtitle)
        layout.addLayout(header)

        # Refresh button
        self.refresh_button = QPushButton(self.language_manager.get("changelog.refresh", "ОБНОВИТЬ"))
        self.refresh_button.setObjectName("Action")
        self.refresh_button.clicked.connect(self._load_changelog)
        layout.addWidget(self.refresh_button)

        # Changelog text
        self.changelog_text = QTextEdit()
        self.changelog_text.setReadOnly(True)
        self.changelog_text.setMinimumHeight(0)
        self.changelog_text.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout.addWidget(self.changelog_text, 1)

    def _load_changelog(self):
        """Load and display the CHANGELOG.md file with Russian translation."""
        changelog_path = None

        # Try multiple possible locations for CHANGELOG.md
        possible_paths = [
            # Direct path from app_root (which is the project root)
        ]

        if self.app_root:
            # app_root IS the project root (APP_ROOT), not app/ directory
            possible_paths.append(Path(self.app_root) / "CHANGELOG.md")

        # Fallback: relative to this file
        possible_paths.append(Path(__file__).resolve().parents[2] / "CHANGELOG.md")
        possible_paths.append(Path(__file__).resolve().parent.parent.parent / "CHANGELOG.md")

        for path in possible_paths:
            if path.exists():
                changelog_path = path
                break

        if changelog_path:
            try:
                original_text = changelog_path.read_text(encoding="utf-8")
                russian_translation = self._get_russian_translation()
                display_text = f"{original_text}\n\n{'='*80}\n\n{russian_translation}"
                self.changelog_text.setMarkdown(display_text)
            except Exception as error:
                self.changelog_text.setText(f"Unable to read changelog: {error}")
        else:
            self.changelog_text.setMarkdown(
                "# CHANGELOG.md\n\n"
                "**File not found.**\n\n"
                "Searched locations:\n"
                f"- `{Path(self.app_root or '/unknown') / 'CHANGELOG.md'}`\n"
                f"- `{Path(__file__).resolve().parents[2] / 'CHANGELOG.md'}`\n"
                f"- `{Path(__file__).resolve().parent.parent.parent / 'CHANGELOG.md'}`"
            )

    def _get_russian_translation(self) -> str:
        """Return Russian translation of changelog."""
        return """# Список изменений

Все значимые изменения этого проекта будут задокументированы в этом файле.

Формат основан на [Keep a Changelog](https://keepachangelog.com/ru/1.1.0/),
и этот проект придерживается семантического версионирования.

## [Не выпущено]

### Добавлено
- **Интеграция Git**: автоинициализация репозитория при создании проекта
- **Интеграция Git**: автокоммиты после каждой итерации AI (архитектор/план,
  кодер/v1, ревьюер/ревью, отладчик/фикс)
- **Интеграция Git**: визуальный diff между версиями проекта в UI
- **Интеграция Git**: откат к любой версии одним кликом
- **Интеграция Git**: просмотр git log, status, diff прямо в приложении
- Новый модуль `app/core/git_manager.py` для управления Git
- Шаблон `.gitignore` для Python-проектов
- Коммит-хуки для автоформатирования (black, isort, flake8)
- Интеграция GitManager в ProjectBuilder для автоинициализации
- Методы `commit_changes`, `get_project_status`, `get_project_log`,
  `get_project_diff`, `rollback_project` в ProjectBuilder
- **Git UI**: кнопки GIT COMMIT, GIT STATUS, GIT LOG, GIT DIFF, GIT ROLLBACK в Projects page
- **Git UI**: диалог выбора commit для отката с историей последних 10 коммитов
- **Git UI**: подтверждение перед откатом для предотвращения потери данных
- **Анализ покрытия**: новый модуль `app/core/coverage_analyzer.py`
- **Анализ покрытия**: запуск coverage.py в проекте с генерацией HTML отчёта
- **Анализ покрытия**: визуализация % покрытия по файлам в UI
- **Статический анализ**: интеграция ruff для проверки кода
- **Статический анализ**: интеграция pylint для комплексной оценки качества
- **Quality Report**: комплексный отчёт по покрытию, ruff и pylint
- **UI Coverage**: кнопки COVERAGE ANALYSIS и QUALITY REPORT в Projects page
- **История чатов**: новый модуль `app/core/chat_session_manager.py`
- **История чатов**: сохранение сессий AI Chat в JSON
- **История чатов**: загрузка сессий с восстановлением истории сообщений
- **История чатов**: удаление сессий из UI
- **История чатов**: список сессий с количеством сообщений и датой
- **UI Sessions**: кнопки SAVE SESSION, LOAD SESSION, DELETE SESSION в AI Chat page
- **Несколько AI-моделей**: новый модуль `app/core/model_manager.py`
- **Несколько AI-моделей**: профили моделей с настройками (temperature, context size, API URL)
- **Несколько AI-моделей**: сравнение результатов разных моделей на одном задании
- **Несколько AI-моделей**: управление профилями в Settings page
- **UI Models**: кнопки ADD MODEL, REMOVE MODEL, COMPARE MODELS в Settings page

### Исправлено
- Удалён дублирующий мёртвый код в `main_window.py` (строки 1427-1547)
- Исправлена логика `run_code_quality_check`, вынесенная из блока `except`
- Исправлен `QLabel` → `QFrame` в виджете карточки `build_page.py`
- Исправлена совместимость `Path.is_junction()` для Python 3.12 (создан помощник `_is_junction()`)
- Исправлено изменение списка во время итерации в `windows_safe_writer.py`
- Исправлен общий счётчик повторов — каждая стадия валидации теперь имеет независимый счётчик
- Удалён мёртвый блок `if False` (~350 строк) в `agents/team.py`
- Исправлен fallback-импорт для `ollama_config` в `agents/team.py`
- Удалён дублирующий `if/else` в `architecture_validator.py`
- Добавлена проверка пустого содержимого перед `ast.parse()` в `agents/team.py`
- Исправлена потеря загруженных wheels в `project_environment.py`
- Исправлен хрупкий путь `parents[2]` в `exe_builder.py`
- Исправлена передача `manager=None` в `worker/repair.py`
- Добавлено сохранение отчёта об ошибке в `worker/test_runner.py`
- Исправлена утечка `Session` в `http_client.py` (добавлен `__del__`)
- Добавлено вращение логов (`RotatingFileHandler`) в `logging_config.py`
- Добавлена инициализация отсутствующих атрибутов в `main_window.py`
- Перенесена диагностика dashboard в фоновый worker-поток
- Сделан `windows_safe_writer.py` lazy-init ctypes (нет краха при импорте не на Windows)
- Исправлены хардкод-пути в 136 тестовых файлах
- **F821**: добавлен `Any` в `typing`-импорты `auto_repair.py` (375+ undefined name)
- **Безопасность**: `_sanitize_python_code` теперь блокирует dangerous patterns
  (`os.system`, `subprocess`, `eval`, `exec`) через `ValueError` вместо `logger.warning`
- **Форматирование**: black + isort применены ко всем файлам `app/` (line-length=120)
- **Unused imports**: удалены неиспользуемые импорты из 25+ файлов:
  `Optional`, `sys`, `Path`, `QFrame`, `QTimer`, `QInputDialog`, `QLineEdit`,
  `hmac`, `QMessageBox`, `QDialog`, `QCheckBox`, `QComboBox`, `QUrl`,
  `QDesktopServices`, `QFont`, `QApplication`, `Qt`, `QFileDialog`, `QTabWidget`
- **Unused variables**: удалены 8 неиспользуемых переменных
  (`is_calculator_task`, `dangerous_calls`, `status`, `_team_page`, `_build_page`,
  `_settings_page`, `_diag_page`, `_changelog_page`)
- **E501**: исправлены строки превышающие 120 символов в `changelog_page.py`
- **W293**: исправлены пустые строки с пробелами (через black)
- **noqa**: добавлены `# noqa: F401` для условных импортов в `try/except` блоках
- Удалён дублирующий `test_http_client.py` / `ollama_helpers_test.py`
- Преобразован `test_http_client.py` из pytest в unittest
- Исправлен парсинг URL в `worker/ollama.py` (urllib.parse вместо .replace)
- Добавлен fallback `sys.stdlib_module_names` в `code_validator.py`
- Очищено дублирование `sys.path` между `__init__.py` и `main.py`
- Удалён дублирующий `import json` в `auto_repair.py`
- Исправлен README для использования `pyproject.toml` вместо `requirements.txt`
- Исправлен CI workflow для использования `pyproject.toml`
- Добавлена конфигурация pre-commit хуков
- Добавлена конфигурация coverage
"""
