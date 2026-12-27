# BLACK AI DEV TEAM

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
python -m pip install -r requirements.txt
```

Установите модель Ollama:

```powershell
ollama pull qwen2.5-coder:7b
```

## Запуск

```powershell
python app/main.py
```

## Тесты

```powershell
python -m unittest discover -s tests -p "test*.py" -v
python -m compileall -q app tests
```

## Основные компоненты

- `app/main.py` — PySide6 desktop-интерфейс.
- `app/agents/team.py` — оркестрация AI-роли Architect/Coder/Reviewer/Debugger.
- `app/core/project_builder.py` — безопасное создание проектов.
- `app/core/repair_patch.py` — проверка и применение патчей.
- `app/core/auto_repair.py` — контролируемый workflow автоисправления.
- `app/core/exe_builder.py` — поиск Python runtime и сборка PyInstaller EXE.
- `app/core/sandbox_manifest.py` / `sandbox_staging.py` — проверка и staging проектов.

## Безопасность

Проектные и repair-операции выполняют проверки путей, symlink/junction, контрольные суммы и rollback. Сгенерированный проект и тесты могут выполнять произвольный Python-код: запускайте только код и тесты, которым доверяете.
