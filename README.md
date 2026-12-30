# Black AI DEV TEAM

Локальное Windows desktop-приложение для генерации, проверки, исправления и сборки Python-проектов с помощью Ollama и PySide6.

## Требования

- Windows 10/11
- Python 3.12
- Ollama
- Модель `qwen2.5-coder:7b`

## Установка

```powershell
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Для продакшен-установки (без dev-зависимостей):

```powershell
python -m pip install -e .
```

Установите модель Ollama:

```powershell
ollama pull qwen2.5-coder:7b
```

## Запуск

```powershell
python app/main.py
```

### Пример: приложение списка задач

```powershell
python examples/task_list/main.py
```

Пример поддерживает добавление задач, отметку выполнения и удаление. Список автоматически сохраняется в пользовательской папке конфигурации.

## Тесты

```powershell
# Запуск всех тестов
python -m pytest tests -v

# Конкретные модули
python -m pytest tests/test_project_builder.py -v
python -m pytest tests/test_auto_repair_manager.py -v
python -m pytest tests/test_code_validator.py -v
python -m pytest tests/test_integration_project_workflow.py -v
```

### Покрытие тестами

| Модуль | Файл тестов | Статус |
|--------|-------------|--------|
| ProjectBuilder | `test_project_builder.py` | 37/38 passed (1 skipped — Windows symlink) |
| AutoRepairManager | `test_auto_repair_manager.py` | 28/28 passed |
| CodeValidator | `test_code_validator.py` | 36/36 passed |
| Integration | `test_integration_project_workflow.py` | 8/8 passed |

## Сборка EXE

Build Center запускает PyInstaller внутри Windows Sandbox с выключенной сетью. Если wheels проекта или PyInstaller ещё не подготовлены, приложение запросит разрешение на их загрузку; установка выполняется офлайн в виртуальной машине. При недоступной Sandbox сборка прекращается без запуска PyInstaller на основной системе. Для one-file сборок используйте созданный рядом `*_launcher.cmd`: он задаёт временную папку рядом с EXE и запускает приложение. Считайте полученный EXE недоверенным, если исходному проекту не доверяете.

## Основные компоненты

### Интерфейс (`app/ui/`)

- `main_window.py` — главное окно приложения (QMainWindow)
- `pages/` — отдельные виджеты страниц:
  - `dashboard_page.py` — Dashboard (системные карточки: Ollama, GPU, Memory)
  - `team_page.py` — AI Team (оркестрация ролей)
  - `build_page.py` — Build Center (сборка EXE)
  - `settings_page.py` — Настройки
  - `diagnostics_page.py` — Диагностика системы
  - `changelog_page.py` — История изменений

### Ядро (`app/core/`)

- `project_builder.py` — безопасное создание проектов (валидация имён, путей, symlink)
- `auto_repair.py` — контролируемый workflow автоисправления (prepare → approve → test → rollback)
- `code_validator.py` — статический анализ Python-кода (синтаксис, импорты, безопасность, секреты)
- `repair_patch.py` — проверка и применение патчей с backup
- `streaming_team.py` — StreamingTeamOrchestrator с real-time событиями (источник истины для AI Team)
- `windows_sandbox.py` — запуск тестов и PyInstaller-сборок в изолированной Windows Sandbox
- `project_environment.py` — безопасная подготовка wheel-зависимостей
- `sandbox_manifest.py` / `sandbox_staging.py` — проверка и staging проектов

### AI Agents (`app/agents/`)

- `team.py` — AITeamOrchestrator (роли: ARCHITECT, CODER, REVIEWER, DEBUGGER)

### Workers (`app/worker/`)

- `team.py` — TeamWorker (QThread для AI Team)
- `exe_builder.py` — EXEBuilderWorker (PyInstaller в Sandbox)
- `test_runner.py` — TestRunnerWorker
- `repair.py` — RepairPrepareWorker / RepairApplyWorker
- `ollama.py` — OllamaHealthWorker / OllamaWorker

## Архитектура AI Team

```
User Task
    │
    ▼
┌─────────────────────────────────────┐
│  StreamingTeamOrchestrator          │
│  (app/core/streaming_team.py)       │
│  ──────────────────────────────     │
│  1. ARCHITECT  → технический план   │
│  2. CODER      → реализация кода    │
│  3. REVIEWER   → техническая проверка│
│  4. DEBUGGER   → исправленный код   │
│                                     │
│  StepEvent callback → real-time UI  │
└─────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────┐
│  AITeamOrchestrator                 │
│  (app/agents/team.py)               │
│  Делегирует в StreamingTeamOrchestrator │
└─────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────┐
│  TeamWorker (QThread)               │
│  (app/worker/team.py)               │
│  Запускает в отдельном потоке       │
│  Эмитирует сигналы → UI             │
└─────────────────────────────────────┘
```

## Безопасность

Проектные и repair-операции проверяют пути, symlink/junction, контрольные суммы и rollback. Тесты и PyInstaller-сборки выполняются в Windows Sandbox с выключенной сетью, буфером обмена и перенаправлением устройств. Исходники, инструменты и скачанные wheel-файлы монтируются только для чтения; в Sandbox доступна отдельная временная папка результата. На основную систему копируются только проверенные по типу и размеру файлы результата. Зависимости устанавливаются внутри временной Sandbox из локального wheel-кэша; прямые URL и исходные архивы заблокированы. Виртуальная машина ограничена памятью и временем, но не является гарантией от всех уязвимостей гипервизора или самой Windows. Не запускайте код, которому не доверяете.

## recently Added

### Рекомендации (2024)

| # | Рекомендация | Статус | Описание |
|---|-------------|--------|----------|
| 1 | Unit тесты для ProjectBuilder | ✅ Завершено | 37/38 passed |
| 2 | Unit тесты для AutoRepairManager | ✅ Завершено | 28/28 passed |
| 3 | Unit тесты для CodeValidator | ✅ Завершено | 36/36 passed |
| 4 | Рефакторинг MainWindow | ✅ Завершено | Dashboard и Pages вынесены в `app/ui/pages/` |
| 5 | Убрать дублирование run_task | ✅ Завершено | `AITeamOrchestrator.run_task()` делегирует `StreamingTeamOrchestrator` |
| 6 | Integration тесты | ✅ Завершено | 8/8 passed |
| 7 | README с инструкцией | ✅ Завершено | Обновлён с полной документацией |
