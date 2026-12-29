# Black

## BLACK AI DEV TEAM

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
python -m unittest discover -s tests -p "test*.py" -v
python -m compileall -q app tests
```

Если AI Team создала `tests/test*.py`, приложение предложит запустить их после создания проекта. Запуск тестов доступен только в Windows Sandbox; включи компонент **Windows Sandbox** в «Включение или отключение компонентов Windows» и перезагрузи компьютер, если Windows этого потребует. Если функция выключена или недоступна, выполнение на основной системе не производится. При необходимости приложение отдельно спросит разрешение скачать только binary wheels; установка пакетов выполняется офлайн внутри Sandbox.

## Сборка EXE

Build Center запускает PyInstaller внутри Windows Sandbox с выключенной сетью. Если wheels проекта или PyInstaller ещё не подготовлены, приложение запросит разрешение на их загрузку; установка выполняется офлайн в виртуальной машине. При недоступной Sandbox сборка прекращается без запуска PyInstaller на основной системе. Для one-file сборок используйте созданный рядом `*_launcher.cmd`: он задаёт временную папку рядом с EXE и запускает приложение. Считайте полученный EXE недоверенным, если исходному проекту не доверяете.

## Основные компоненты

- `app/main.py` — PySide6 desktop-интерфейс.
- `app/agents/team.py` — оркестрация AI-роли Architect/Coder/Reviewer/Debugger.
- `app/core/project_builder.py` — безопасное создание проектов.
- `app/core/project_environment.py` — безопасная подготовка wheel-зависимостей.
- `app/core/windows_sandbox.py` — запуск тестов и PyInstaller-сборок в изолированной Windows Sandbox.
- `app/core/repair_patch.py` — проверка и применение патчей.
- `app/core/auto_repair.py` — контролируемый workflow автоисправления.
- `app/core/exe_builder.py` — подготовка и публикация EXE, собранного внутри Windows Sandbox.
- `app/core/sandbox_manifest.py` / `sandbox_staging.py` — проверка и staging проектов.

## Безопасность

Проектные и repair-операции проверяют пути, symlink/junction, контрольные суммы и rollback. Тесты и PyInstaller-сборки выполняются в Windows Sandbox с выключенной сетью, буфером обмена и перенаправлением устройств. Исходники, инструменты и скачанные wheel-файлы монтируются только для чтения; в Sandbox доступна отдельная временная папка результата. На основную систему копируются только проверенные по типу и размеру файлы результата. Зависимости устанавливаются внутри временной Sandbox из локального wheel-кэша; прямые URL и исходные архивы заблокированы. Виртуальная машина ограничена памятью и временем, но не является гарантией от всех уязвимостей гипервизора или самой Windows. Не запускайте код, которому не доверяете.
