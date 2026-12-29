# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to semantic versioning.

## [Unreleased]

### Added
- **Git-интеграция**: автоинициализация репозитория при создании проекта
- **Git-интеграция**: автоматические коммиты после каждой итерации AI (architect/plan, coder/v1, reviewer/review, debugger/fix)
- **Git-интеграция**: визуальный diff между версиями проекта в UI
- **Git-интеграция**: откат к любой версии одним кликом
- **Git-интеграция**: просмотр git log, status, diff прямо в приложении
- Новый модуль `app/core/git_manager.py` для управления Git
- Шаблон `.gitignore` для Python-проектов
- Коммит-хуки для автоформатирования (black, isort, flake8)
- Интеграция GitManager в ProjectBuilder для автоинициализации
- Методы `commit_changes`, `get_project_status`, `get_project_log`, `get_project_diff`, `rollback_project` в ProjectBuilder
- **Git UI**: кнопки GIT COMMIT, GIT STATUS, GIT LOG, GIT DIFF, GIT ROLLBACK в Projects page
- **Git UI**: диалог выбора commit для отката с историей последних 10 коммитов
- **Git UI**: подтверждение перед откатом для предотвращения потери данных
- **Coverage анализ**: новый модуль `app/core/coverage_analyzer.py`
- **Coverage анализ**: запуск coverage.py в проекте с генерацией HTML отчёта
- **Coverage анализ**: визуализация % покрытия по файлам в UI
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

### Fixed
- Removed dead code duplicate in `main_window.py` (lines 1427-1547)
- Fixed `run_code_quality_check` logic moved out of `except` block
- Fixed `QLabel` → `QFrame` in `build_page.py` card widget
- Fixed `Path.is_junction()` compatibility for Python 3.12 (created `_is_junction()` helper)
- Fixed list mutation during iteration in `windows_safe_writer.py`
- Fixed shared retry counter — each validation stage now has independent retry
- Removed dead `if False` block (~350 lines) in `agents/team.py`
- Fixed fallback import for `ollama_config` in `agents/team.py`
- Removed duplicate `if/else` in `architecture_validator.py`
- Added empty content check before `ast.parse()` in `agents/team.py`
- Fixed lost downloaded wheels in `project_environment.py`
- Fixed fragile `parents[2]` path in `exe_builder.py`
- Fixed `manager=None` emission in `worker/repair.py`
- Added error report saving in `worker/test_runner.py`
- Fixed `Session` leak in `http_client.py` (added `__del__`)
- Added log rotation (`RotatingFileHandler`) in `logging_config.py`
- Added missing attribute initialization in `main_window.py`
- Moved dashboard diagnostics to background worker thread
- Made `windows_safe_writer.py` lazy-init ctypes (no crash on non-Windows import)
- Fixed hardcoded paths in 136 test files
- Removed duplicate `test_http_client.py` / `ollama_helpers_test.py`
- Converted `test_http_client.py` from pytest to unittest
- Fixed URL parsing in `worker/ollama.py` (urllib.parse instead of .replace)
- Added `sys.stdlib_module_names` fallback in `code_validator.py`
- Cleaned `sys.path` duplication between `__init__.py` and `main.py`
- Removed duplicate `import json` in `auto_repair.py`
- Fixed README to use `pyproject.toml` instead of `requirements.txt`
- Fixed CI workflow to use `pyproject.toml`
- Added pre-commit hooks configuration
- Added coverage configuration
