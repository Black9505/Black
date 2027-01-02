# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to semantic versioning.

## [1.5.0] — 2027-01-02

### Added
- **4 GUI Styles with full theme support** — complete rewrite of style system
  - **Glassmorphism** — frosted glass effect with transparency and blur
  - **Monokai** — vibrant code editor colors on dark background
  - **Neon Cyber** — glowing neon cyan effects with shadows
  - **Default** — modern dark theme from user screenshots (colors: #0a0e1a, #111827, #1e293b, #2563eb→#3b82f6)
  - Each style has proper **light theme variant** with dark text (#2d2b55, #2d2d28, #1a1a2e)
  - Style selector in **Settings → Стиль оформления** with 4 options
  - Saved in `app_settings.json` (`ui.style`)
  - THEMES dictionary: `{theme: {style: qss}}` for 8 combos (2 themes × 4 styles)
- **Custom project icon** — blue logo icon added to EXE
  - Icon created from user screenshot (256×256, blue gradient)
  - Embedded in PyInstaller build via `build.spec`
- **Auto-update checker** — Settings page section with check/download buttons
  - Auto-update toggle: "Автопроверка обновлений при запуске"
  - Startup auto-check: silent check with 5s timeout
  - Download progress bar with percentage and MB display
  - Auto-install via batch script on restart

### Fixed
- **EXE crashes on startup** — `if not getattr(sys, "frozen", False)` skipped window creation in frozen build
  - Removed conditional — window now shows in both Python and EXE modes
- **EXE crashes with `ModuleNotFoundError: logging.handlers`** — PyInstaller can't include stdlib `logging.handlers` when imported dynamically inside a function
  - **Completely removed `logging.handlers` dependency** — replaced `RotatingFileHandler` with plain `logging.FileHandler`
  - Removed `logging.handlers` and `logging.config` from `build.spec` hidden imports
  - Logging still works with basic file + console handlers (no rotation)
- **EXE window opens and immediately closes** — translations not included in PyInstaller build
  - Added `app/data/translations` to `datas` in `build.spec`
- **EXE window opens but UI not ready** — update check blocked UI for 5 seconds on startup
  - Moved to async via `QTimer.singleShot(1000, ...)`
- **Theme toggle not applying styles** — THEMES dict only had "default" but saved style was "neon_cyber"
  - Added all 4 styles (default, glassmorphism, monokai, neon_cyber) to THEMES
- **Hardcoded paths in build.spec** — `pathex=['D:\\BLACK_AI_DEV_TEAM_AGENT\\app']` won't work on other machines
  - Changed to empty `pathex=[]` for portability
- **Icon not included in datas** — added `('app/icon.ico', '.')` to datas list

### Translations
- **Added 30+ missing translation keys** across 6 new/updated translation files
  - `projects.json`: search, tag, has_tests, run_tests, prepare_repair, cancel_patch, apply_patch
  - `dashboard.json`: dialog.select_project
  - `quality.json`: report_title, tools_not_available, error_title
  - **New `session.json`**: save/load/delete session translations (ru/en)
  - **New `git.json`**: commit/status/log/diff/rollback translations (ru/en)
  - **New `coverage.json`**: coverage analysis translations (ru/en)
  - `settings.json`: backup_group, backup_create/restore/delete/auto, backup_loaded/not_found/error/select/deleted/auto_failed, style_label

### Packaging
- PyInstaller build: **~50.2 MB** standalone EXE with custom icon
- GitHub Release: https://github.com/Black9505/Black/releases/tag/v1.5.0

## [Unreleased]

## [1.7.1] — 2027-01-02

### Logic fixes
- **`_auto_save` создавал дубликаты сессий** — каждые 30 сек создавалась новая сессия `autosave_20250102_120456`
  - Заменено на единое имя `"autosave"` с перезаписью — одна сессия вместо сотен
  - Удалён `from datetime import datetime` из `_auto_save()`
- **`_parse_chat_history` добавлял пустые строки в контент** — пустые строки между `User:` и `AI:` блоками становились частью сообщения
  - Добавлена проверка `if not line.strip(): continue` — пустые строки теперь игнорируются
- **Дублирующие классы при импорте в `test_runner.py`** — `from .project_environment import ProjectTestEnvironment` внутри `_run_windows_sandbox()` создавал дубликаты при каждом вызове
  - Вынесено в модульный уровень с `_import_sandbox_modules()` и lazy loading
  - Классы кэшируются в `_ProjectTestEnvironment`, `_WindowsSandboxRunner`
- **`_rollback_build` ломался при отсортированном списке** — `current_row` из QListWidget мог не соответствовать индексу в `records`
  - Добавлено хранение `record.sha256` в `item.setData(Qt.UserRole, ...)`
  - Поиск записи теперь по SHA256 hash вместо индекса
  - Добавлен `_on_history_item_clicked()` для future expansion

### Performance optimizations
- **`_filter_projects` — debounce уже реализован** — QTimer с 300ms задержкой уже был в коде
- **`_populate_tags` — кэширование через `_project_tags_cache`** — ProjectProfile.load вызывается один раз при каждом изменении списка проектов
- **`_parse_chat_history` — O(n) вместо O(n²)** — удаление пустых строк до `join()` предотвращает рост списков
- **`os.walk` в auto_repair — лимит глубины 5 уровней** — добавлена проверка `depth = current.relative_to(root).parts.__len__()`
  - При превышении `max_depth=5` — `dirs.clear()` останавливает рекурсию

### Translations
- **settings.json** — добавлено 12 missing keys для QMessageBox вызовов в settings_page.py
  - `settings.error_name_model_required`, `settings.error_api_key_required`, `settings.error_invalid_url`
  - `settings.info_select_model_remove`, `settings.confirm_remove`, `settings.compare_models`
  - `settings.comparison_results`, `settings.not_enough_models`, `settings.not_enough_models_body`, `settings.comparison_failed`

### Packaging
- Версия обновлена с 1.7.0 на **1.7.1**
- PyInstaller build: **~50.2 MB** standalone EXE

## [1.7.0] — 2027-01-02

### Critical fixes
- **`_on_hotkey_save` краш при Ctrl+S** — `ChatService(self.language_manager)` передавал `language_manager` как первый аргумент `session_manager`
  - Заменено на использование `self.chat_service` и `self.chat_session_manager` из MainWindow
  - Теперь корректно сохраняет сессию через `save_session(chat_history, session_name)`
- **`closeEvent` не блокирует закрытие при активных задачах** — `getattr(self, "test_worker")` всегда `None`
  - Атрибут называется `self._test_worker`, исправлено на `("_test_worker")`
  - Теперь корректно проверяет `isRunning()` у всех 7 фоновых workers
- **`cancel_pending` ломался при `locked=True`** — `_ensure_unlocked()` выбрасывал исключение
  - Удалён вызов `_ensure_unlocked()` из `cancel_pending()` — отмена pending patch не требует разблокировки
  - Добавлен docstring с пояснением: cancellation only resets `self.pending`, never touches project files

### Security fixes
- **Command injection в терминале** — whitelist проверял только первый токен, `python -c "import os; os.system(...)"` проходил
  - Добавлена блокировка shell metacharacters: `&&`, `||`, `;`, `|`, `` ` ``, `$(`, `>>`, `>`, `<`
  - Добавлена валидация аргументов: блокировка `-c`, `-C`, `--command`, `exec(`, `eval(`, `import os`, `import subprocess`
  - Разрешены только безопасные паттерны: `python script.py | findstr` и `python script.py > output.txt`
- **Path traversal в `delete_session`** — `Path("../../windows/system32")` мог удалить любой файл
  - Добавлена проверка `filepath.resolve().startswith(sessions_dir.resolve())`
  - Попытки обхода логируются с `logger.warning("Path traversal attempt blocked")`
- **Утечка секретов через LLM** — `_build_debugger_file_context` отправлял сырое содержимое файлов в LLM
  - Добавлен `re.sub()` для 8 regex-паттернов: API keys, secrets, tokens, passwords, private keys, AWS credentials
  - Файлы с именами `.env`, `secret`, `password`, `id_rsa` уже фильтровались по имени — теперь также санитизируется содержимое

### Translations
- **build_page.py** — 6 QMessageBox вызовов с hardcoded Russian переведены на `language_manager.get()`
  - Ключи: `build.rollback_title`, `build.rollback_select`, `build.rollback_error`, `build.rollback_confirm`, `build.rollback_success`, `build.rollback_success_body`, `build.rollback_failed`
- **git_branch_manager_page.py** — все UI строки переведены на `language_manager.get()`
  - Ключи: `git.branches.*`, `git.error_title`, `git.warning`
- **dependency_scanner_page.py** — все UI строки переведены на `language_manager.get()`
  - Ключи: `dep_scanner.scan_complete`, `dep_scanner.scan_failed`, `dep_scanner.export`
- **environment_manager_page.py** — все UI строки переведены на `language_manager.get()`
  - Ключи: `env.warning`, `env.failed_load_packages`, `env.package_list_timed_out`, `env.failed_load_packages`
- **terminal_panel_page.py** — fallback strings переведены на `language_manager.get()`
  - Ключи: `terminal.run`, `terminal.clear`
- **dashboard.json** — добавлено 20 missing keys: `recent_projects`, `open_selected`, `add_project`, `clear`, `project_status`, `tests`, `coverage`, `build`, `not_run`, `failed`, `all_passed`, `in_progress`, `not_built`

### Packaging
- Версия обновлена с 1.5.0 на **1.7.0** (`app/__init__.py`, `app/ui/__init__.py`, `app/core/updater.py`, `app/ui/main_window.py`)
- PyInstaller build: **~50.2 MB** standalone EXE

## [1.6.0] — 2027-01-02

### Critical fixes
- **CloudChatWorker asyncio crash** — `asyncio.run()` заменён на `asyncio.new_event_loop()` + `loop.run_until_complete()`
  - Устранён краш "RuntimeError: This event loop is already running" при использовании облачного AI fallback
  - CloudChatWorker теперь корректно работает в QThread без конфликта с event loop PySide6
- **ChatPage _auto_save parent traversal** — session manager теперь передаётся в конструктор `ChatPage(session_manager=...)`
  - Удалена ненадёжная обходная логика `self.parent().parent()...` для поиска `chat_session_manager`
  - Уменьшена связанность, улучшена тестируемость
- **Ctrl+R / Ctrl+B hotkeys** — теперь вызывают реальные действия вместо простой навигации
  - Ctrl+R: навигация на Projects → вызов `run_project_tests()` для выбранного проекта
  - Ctrl+B: открытие Build Center (без изменений)
  - Кнопки `run_tests`, `validate`, `quality` на Projects page теперь подключены к методам MainWindow
- **KeyError в test_runner.py** — `result['success']` → `result.get('success', False)`
  - `result['status']` → `result.get('status', 'UNKNOWN')`
  - Защита от краша при отсутствии ключей в словаре результата
- **XOR-шифрование API-ключей** → **cryptography.fernet**
  - Заменён слабый XOR с хардкод-ключом на Fernet (AES-CMAC) с SHA-256 derived key
  - Добавлены `cryptography.*` в `build.spec` hidden imports
  - `InvalidToken` обработка для корректного вывода при смене хоста
- **handle_chat_result provider name** — теперь показывает имя провайдера (OpenAI/Anthropic/Gemini) вместо жёстко заданного "QWEN CODER"
  - `Signal(str)` → `Signal(str, str)` — добавлена передача `provider_name`
  - `handle_chat_result(answer, provider_name="QWEN CODER")` — backward compatible default

### Added
- **page_labels для навигации** — заполнен `self.page_labels` с русскими переводами для всех 15 страниц
  - Dashboard, AI Chat, AI Team, Projects, Build Center, File Manager, Terminal, Templates, Environments, Dependency Scanner, Git Branches, Tasks, Diagnostics, Settings, Changelog
- **Timestamp-based autosave** — автосохранение создаёт уникальные сессии `autosave_20250102_120456` вместо перезаписи одной "autosave"
  - Импортируется `datetime` в `_auto_save()`, формат `%Y%m%d_%H%M%S`
- **In-memory кэширование настроек** — `app_settings.py` кэширует `load_settings()` в `_settings_cache`
  - Кэш инвалидируется через mtime check или вызов `save_settings()`
  - Значительное улучшение производительности при частых чтениях настроек
- **In-memory кэширование Ollama config** — `ollama_config.py` кэширует `load_config()` в `_ollama_config_cache`
  - Project-aware кэш: разные кэши для разных `project_root`
  - Инвалидация через `_invalidate_ollama_cache()` при записи
- **Реальная система уведомлений** — замена фейковых "All tests passed (59/59)" на историю уведомлений
  - `_notification_history: list[dict]` — хранит timestamp, icon, message, category
  - `_show_notifications()` — диалог с отсортированной по времени историей и кнопкой Clear
  - `add_notification(message, icon, category)` — добавляет уведомление с визуальным бейджем 🔔
  - Счётчик `notification_count` обновляет стиль и tooltip колокола

### UI/UX
- **Активная кнопка навигации** — улучшены стили `QPushButton#Nav:checked` для всех 5 тем
  - **Glassmorphism**: градиент `rgba(30,58,138,0.8) → rgba(23,47,112,0.7)`, свечение `box-shadow`, жирный шрифт
  - **Monokai**: градиент `#5c5b4e → #49483e`, свечение `#a6e22e`, жирный
  - **Neon Cyber**: усиленное свечение `box-shadow: 0 0 25px`, жирный
  - **Default**: градиент `#1e3a8a → #1e293b`, свечение `#3b82f6`, жирный
  - **Light**: градиент `#dbeafe → #bfdbfe`, свечение `#2563eb`, жирный

### Packaging
- PyInstaller build: **~50.5 MB** standalone EXE (добавлены `cryptography.*` hooks)
- GitHub Release: https://github.com/Black9505/Black/releases/tag/v1.6.0

## [Unreleased]

### Changed
- **GUI redesign** — modern dark theme based on user screenshots
  - Background: `#0a0e1a` (dark blue)
  - Sidebar: `#111827` with subtle border `#1e293b`
  - Cards: `#1e293b` with border `#334155`
  - Buttons: blue gradient `#2563eb → #3b82f6`
  - Rounded corners: 10-12px
  - Clean modern look

## [1.4.0] — 2027-01-02

### Fixed
- **Dashboard crash on Refresh** — fixed `AttributeError: 'MainWindow' object has no attribute 'dashboard_worker'`
  - Initialize `self.dashboard_worker = None` in `MainWindow.__init__`
  - Prevents crash when clicking Refresh button on Dashboard page

### Packaging
- PyInstaller build: ~48 MB standalone EXE
- GitHub Release: https://github.com/Black9505/Black/releases/tag/v1.4.0

## [1.3.0] — 2027-01-02

### Added
- **Auto-update checker** — check for new versions from GitHub
  - New module `app/core/updater.py` with `check_for_updates()`, `download_update()`, `install_update()`
  - Settings page section: "Обновления" with check/download buttons
  - Auto-update toggle: "Автопроверка обновлений при запуске" (enabled by default)
  - Startup auto-check: silent check with 5s timeout, shows dialog if update available
  - Update dialog with changelog display and download button
  - Download progress bar with percentage and MB display
  - Auto-install via batch script on restart
  - Version comparison: `1.2.0` vs `1.3.0` using tuple parsing
  - Setting stored in `app_settings.json` (`app.auto_check_updates`)

### Fixed
- **Changelog refresh crash** — fixed `Path(None)` error when `app_root` is None
  - Always try file-relative paths first
  - Only use `app_root` if not `None`
  - Proper error handling for missing CHANGELOG.md

### Added

## [1.2.0] — 2027-01-02

### Fixed
- **Light theme text invisible** — proper light variants for all 4 styles (Glassmorphism, Monokai, Neon Cyber)
  - `GLASSMORPHISM_LIGHT_STYLE` with dark text `#2d2b55`
  - `MONOKAI_LIGHT_STYLE` with dark text `#2d2d28`
  - `NEON_CYBER_LIGHT_STYLE` with dark text `#1a1a2e`
- **Changelog not found** — fixed path resolution (`app_root` is project root, not `app/`)
- **Quick Actions on all pages** — moved Run Tests/Build EXE/Commit buttons to Dashboard only
- **Sidebar button overlap** — made sidebar scrollable to prevent overlap when window shrinks
  - Wrapped sidebar content in `QScrollArea`
  - Scrollbar appears only when content overflows

### Packaging
- **PyInstaller hidden imports** — added ALL 70+ modules to `build.spec`
  - 50 modules from `app.core/`
  - 15 pages from `app.ui.pages/`
  - 8 workers from `app.worker/`
  - Multiple Python encodings (cp1251, gbk, cp866, koi8_r, etc.)
  - Fixes: `ModuleNotFoundError: No module named 'app.core.language_manager'` on other PCs
- PyInstaller build: ~48 MB standalone EXE
- GitHub Release: https://github.com/Black9505/Black/releases/tag/v1.2.0

## [1.1.0] — 2027-01-02

### Added
- **4 GUI Styles**: классический, Glassmorphism, Monokai, Neon Cyber
  - Новый модуль `app/ui/style.py` с `THEMES` словарём {theme: {style: qss}}
  - 8 комбинаций (2 темы × 4 стиля)
  - Селектор стилей в Settings → Стиль оформления
  - Сохранение выбора в `app_settings.json` (`ui.style`)
- **Style functions**: `get_style()` / `set_style()` в `app/core/app_settings.py`
- **Smart theme apply**: `apply_theme()` комбинирует тему + стиль из настроек

### Fixed
- Fix `QLineEdit` missing import in `chat_page.py`
- Fix `QHBoxLayout` missing import in `settings_page.py`
- Fix `QKeyCombination` import — moved from `QtGui` to `QtCore`
- Fix Qt shortcut operator — `+` changed to `|` (deprecated warning fix)

### Changed
- Theme toggle now uses `get_theme()` instead of raw stylesheet comparison
- Windows theme detection uses `apply_theme()` for consistent style application

### Packaging
- PyInstaller build: ~48 MB standalone EXE
- GitHub Release: https://github.com/Black9505/Black/releases/tag/v1.1.0

## [1.0.0] — 2026-12-28
- **File Explorer**: дерево файлов проекта с поиском, expand/collapse и превью кода с подсветкой синтаксиса Python (10 тестов)
- **Terminal Panel**: панель вывода stdout/stderr с запуском команд, историей Up/Down и фоновым выполнением (8 тестов)
- **Template Library**: библиотека из 5 шаблонов проектов (Python CLI, FastAPI, PySide6, Unit Tests, Flask) с превью и созданием (12 тестов)
- **Environment Manager**: управление виртуальными окружениями — создание/удаление venv, установка/удаление пакетов, список пакетов (9 тестов)
- **Dependency Scanner**: сканирование зависимостей — парсер requirements.txt, проверка уязвимостей, обнаружение устаревших пакетов, экспорт JSON/CSV (12 тестов)
- **Git Branch Manager**: управление ветками Git — создание, checkout, merge, delete, pull, push с визуальным интерфейсом (8 тестов)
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
- **Project Backup Service**: автоматическое бэкапирование проектов в ZIP с политикой удержания (max 5 бэкапов)
  - Новый модуль `app/core/project_backup.py` с `ProjectBackupService`, `BackupInfo`, `BackupError`
  - Авто-бэкап перед repair/build операциями
  - UI в Settings page: список бэкапов, кнопки СОЗДАТЬ/ВОССТАНОВИТЬ/УДАЛИТЬ/АВТО-БЭКАП
- **Auto-save Chat**: автосохранение текущего чата каждые 30 секунд
  - `ChatPage.track_message()` для трекинга сообщений
  - `ChatPage._auto_save()` — QTimer-based autosave в session manager
- **Build History**: история EXE сборок с возможностью отката
  - Новый модуль `app/core/build_history.py` с `BuildHistoryService`, `BuildRecord`
  - Persistent JSON-история в `data/build_history.json`
  - UI в Build Center: список сборок, кнопка ОТКАТИТЬСЯ
- **Full-text Search**: поиск по тексту во всех файлах проекта (Ctrl+Shift+F)
  - Новый модуль `app/core/full_text_search.py` с `FullTextSearchWorker` (QThread)
  - Фоновый поиск с игнором .git, __pycache__, .venv, node_modules
  - Диалог поиска с опцией учёта регистра
- **Git Diff Viewer**: визуальный просмотр изменений перед коммитом
  - Новый модуль `app/core/git_diff_viewer.py` с `GitDiffViewer`
  - Парсинг `git diff --stat` с классификацией файлов (added/modified/deleted)
  - Детальный diff для конкретного файла
- **Terminal Sessions**: сохранение и загрузка сессий терминала
  - `TerminalPanel.save_session()` — сохранение вывода в `data/terminal_sessions/`
  - `TerminalPanel.load_session()` — загрузка из файла
  - `TerminalPanel.list_sessions()` / `delete_sessions()`
- **Code Quality Dashboard**: комплексный анализ метрик кода
  - Новый модуль `app/core/code_quality.py` с `CodeQualityAnalyzer`, `QualityReport`
  - PEP8 score через pycodestyle (0-10)
  - Cyclomatic complexity через radon (avg, max)
  - Coverage через coverage.py + pytest
  - Подсчёт строк (source, tests)
  - Детекция проблем: TODO/FIXME, print(), bare except
  - Letter grade (A-F) на основе combined metrics
- **AI Fallback**: graceful degradation когда Ollama недоступен — авто-промпт облачного ИИ
  - Новый модуль `app/core/ai_fallback.py` с `AIFallbackService`
  - Socket-проверка доступности Ollama (порт 11434, таймаут 3s)
  - Авто-детект облачных провайдеров с API ключами (OpenAI, Anthropic, Gemini)
  - `QInputDialog` предлагает выбрать провайдер когда Ollama офлайн
  - `CloudChatWorker` роутит сообщение через `ProviderChatService` к выбранному провайдеру
  - Graceful сообщение когда ключи не настроены — подсказка добавить в Settings
- **EXE Release**: первый стабильный релиз v1.0.0 на GitHub Releases
  - PyInstaller сборка через `build.spec`
  - Windows 10/11 совместимый standalone EXE (~46 MB)
  - GitHub Release: https://github.com/Black9505/Black/releases/tag/v1.0.0
  - Включает все 15+ страниц GUI, AI Chat, Backup, Build History, и т.д.

### Fixed
- **Импорт GitManager**: вынесен в top-level main_window.py (был 5 раз дублирован inline)
- **Импорт QInputDialog**: удалены 2 дублирующих inline-импорта (были на строках 1680 и 2087)
- **except Exception**: добавлено логирование в exe_builder.py (6 блоков — теперь логируют exc с exc_info)
- **except Exception**: добавлено логирование в diagnostics.py (5 блоков — memory, disk, hostname, ollama, internet)
- **except Exception**: добавлено логирование в http_client.py, test_runner.py, repair_patch.py
- **F821 undefined names**: исправлено 27 ошибок (Any, Optional, Path, logger) в 10 файлах
- **settings_page.py**: восстановлен `preview_file_list` и `scan_button` — код был вставлен в неправильный метод
- **tasks_page.py**: исправлено замыкание lambda — ошибка `e`捕获 через default arg
- **_path_utils.py**: F541 f-string без placeholder → обычная строка
- **build_page.py**: восстановлен импорт QFrame
- **repair.py / test_runner.py (worker)**: восстановлен импорт Path
- **code_validator.py**: восстановлен импорт sys
- **main_window.py**: setShortcutContext защищё try/except для совместимости с PySide6
- **Фильтр проектов**: все строки переведены на русский (ПОИСК ПРОЕКТОВ, ВСЕ ТЕГИ, ЕСТЬ ТЕСТЫ)
- **Фильтр проектов**: UI разделён на 2 строки — поиск и фильтры больше не сжаты

### Critical fixes
- **Worker imports**: все worker-файлы исправлены (`from core.*` → `from app.core.*`): team.py, ollama.py, test_runner.py, repair.py, exe_builder.py
- **Agent imports**: team.py — `from core.http_client` → `from app.core.http_client` (3 места)
- **Page widgets GC**: сохранены ссылки на `_team_page`, `_build_page`, `_settings_page`, `_diag_page`, `_changelog_page` в `self` — больше не собираются garbage collector
- **Thread safety**: добавлен `_get_selected_project_name()` — все `selected[0].text()` заменены, нет риска IndexError
- **Memory leak**: `StreamingTeamOrchestrator._events` очищается (`clear()`) при каждом вызове `run_task`
- **Worker cleanup**: workers правильно очищаются через `project_service.reset_state()` в `finished` слотах
- **Diagnostics CPU color**: `"CPU"` теперь жёлтый (#fbbf24), а не красный (#f87171)
- **has_code check**: заменён ненадёжный маркер `` ` `` на `("def ", "class ", "import ", "return ", "async def ", "async with ")`
- **_persist_lock**: добавлен `except Exception` с логированием — не падает молча при `FileExistsError`
- **Process cleanup**: `_terminate_process_tree` теперь вызывает `process.terminate()` перед `kill()`
- **http_client**: добавлен лог HTTP status code и body при ошибке
- **project_builder**: git и profile теперь non-critical — проект создаётся даже если git/profile не инициализированы, добавлены `result["partial"]` и `result["warnings"]`

### Optimized
- **Кэширование тегов**: `_project_tags_cache` — теги проектов загружаются один раз при refresh, а не при каждом вводе символа
- **Убраны дублирующие импорты**: GitManager (5 мест), QInputDialog (2 места) — теперь один раз в top-level
- **BFS дублирование**: `iter_files_safe()` вынесен в `_path_utils.py` — используется project_service, project_builder, test_runner
- **F821**: added `Any` to `typing` imports in `auto_repair.py` (375+ undefined name errors)
- **Security**: `_sanitize_python_code` now blocks dangerous patterns (`os.system`, `subprocess`, `eval`, `exec`) via `ValueError` instead of just logging
- **Formatting**: applied black + isort to all `app/` files (line-length=120)
- **Unused imports**: removed unused imports from 25+ files (`Optional`, `sys`, `Path`, `QFrame`, `QTimer`, `QInputDialog`, `QLineEdit`, `hmac`, `QMessageBox`, `QDialog`, `QCheckBox`, `QComboBox`, `QUrl`, `QDesktopServices`, `QFont`, `QApplication`, `Qt`, `QFileDialog`, `QTabWidget`)
- **Unused variables**: removed 8 unused variables (`is_calculator_task`, `dangerous_calls`, `status`, `_team_page`, `_build_page`, `_settings_page`, `_diag_page`, `_changelog_page`)
- **E501**: fixed lines exceeding 120 characters in `changelog_page.py`
- **W293**: fixed blank lines with whitespace (via black)
- **noqa**: added `# noqa: F401` for conditional imports in `try/except` blocks
