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

В Build Center можно собрать проект в один EXE-файл. Для таких сборок используйте созданный рядом файл `*_launcher.cmd`: он создаёт `.runtime-temp\<имя-приложения>` рядом с EXE, задаёт `TEMP`/`TMP` и запускает приложение. Папка с приложением должна быть доступна для записи. Это обходит среды Windows, где PyInstaller не может распаковаться в системную временную папку.

## Основные компоненты

- `app/main.py` — PySide6 desktop-интерфейс.
- `app/agents/team.py` — оркестрация AI-роли Architect/Coder/Reviewer/Debugger.
- `app/core/project_builder.py` — безопасное создание проектов.
- `app/core/project_environment.py` — безопасная подготовка wheel-зависимостей.
- `app/core/windows_sandbox.py` — запуск тестов в изолированной Windows Sandbox.
- `app/core/repair_patch.py` — проверка и применение патчей.
- `app/core/auto_repair.py` — контролируемый workflow автоисправления.
- `app/core/exe_builder.py` — поиск Python runtime и сборка PyInstaller EXE.
- `app/core/sandbox_manifest.py` / `sandbox_staging.py` — проверка и staging проектов.

## Безопасность

Проектные и repair-операции проверяют пути, symlink/junction, контрольные суммы и rollback. Тесты запускаются в Windows Sandbox с выключенной сетью, буфером обмена и перенаправлением устройств. Исходники и скачанные wheel-файлы монтируются только для чтения; наружу доступна только отдельная папка с результатом теста. Зависимости устанавливаются внутри временной Sandbox из локального wheel-кэша; прямые URL и исходные архивы заблокированы. Виртуальная машина ограничена памятью и временем, но не является гарантией от всех уязвимостей гипервизора или самой Windows. Не запускайте код, которому не доверяете.
