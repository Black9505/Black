from pathlib import Path
import sys
import json
import os
import tempfile


class LanguageManager:
    SUPPORTED_LANGUAGES = ("ru", "en")
    DEFAULT_LANGUAGE = "ru"

    TRANSLATIONS = {
        "ru": {
            "app.title": "BLACK AI DEV TEAM",
            "nav.dashboard": "Главная",
            "nav.ai_chat": "AI Чат",
            "nav.ai_team": "AI Команда",
            "nav.code_studio": "Студия кода",
            "nav.projects": "Проекты",
            "nav.ui_designer": "Дизайнер интерфейсов",
            "nav.image_lab": "Лаборатория изображений",
            "nav.3d_lab": "3D Лаборатория",
            "nav.build_center": "Центр сборки",
            "nav.file_manager": "Файловый менеджер",
            "nav.diagnostics": "Диагностика",
            "nav.settings": "Настройки",
            "nav.logs": "Журнал событий",

            "page.dashboard.description": "Локальная AI-среда разработки | Windows workstation",
            "page.ai_chat.description": "Рабочее пространство для общения с локальными AI-моделями.",
            "page.ai_team.description": "Управление ролями и задачами AI-агентов.",
            "page.code_studio.description": "Редактор исходного кода и инструменты разработки.",
            "page.projects.description": "Создание и управление проектами.",
            "page.ui_designer.description": "Проектирование интерфейсов приложений.",
            "page.image_lab.description": "Рабочее пространство генерации изображений.",
            "page.3d_lab.description": "Инструменты 3D-моделирования.",
            "page.build_center.description": "Сборка Windows EXE и установщиков.",
            "page.file_manager.description": "Файлы, папки и рабочие пространства.",
            "page.diagnostics.description": "Проверка Python, Ollama, GPU и окружения.",
            "page.settings.description": "Настройки приложения и локальных моделей.",
            "page.logs.description": "Журнал событий и работы AI-агентов.",
            "module.placeholder": "Модуль создан в интерфейсе. Функциональность будет подключаться поэтапно.",
            "settings.title": "Настройки",
            "settings.language": "Язык интерфейса",
            "settings.language_ru": "Русский",
            "settings.language_en": "Английский",
            "settings.language_saved": "Язык успешно сохранён",

            "common.save": "Сохранить",
            "common.cancel": "Отмена",
            "common.close": "Закрыть",
            "common.refresh": "Обновить",
            "common.create": "Создать",
            "common.delete": "Удалить",
            "common.error": "Ошибка",
            "common.success": "Успешно",
            "common.warning": "Предупреждение",
            "chat.history_placeholder": "История диалога появится здесь...",
            "chat.input_placeholder": "Напиши сообщение...",
            "chat.send": "ОТПРАВИТЬ",
            "chat.note": "Интерфейс чата готов. Ответы создаются локальной Ollama-моделью.",
            "build.full_log": "ПОЛНЫЙ ЖУРНАЛ",
            "build.full_log_title": "Полный журнал сборки",
            "build.center_title": "ЦЕНТР СБОРКИ",
            "build.log_copy": "Копировать всё",
            "build.log_save": "Сохранить журнал сборки",
            "build.log_saved_title": "Журнал сохранён",
            "build.log_saved_body": "Файл сохранён:",
            "build.log_save_error": "Ошибка сохранения",
            "app.subtitle": "КОМАНДА РАЗРАБОТКИ",
            "build.center_card": "Сборка исполняемого файла Windows из проекта с помощью PyInstaller.",
            "quality.project": "Проект",
            "quality.files_checked": "Проверено файлов",
            "quality.errors": "Ошибки",
            "quality.warnings": "Предупреждения",
            "quality.info": "Информация",
            "quality.report": "ОТЧЁТ",
            "quality.findings": "НАХОДКИ",
            "quality.no_issues": "Проблем не найдено.",
            "quality.fix": "Исправление",
            "close.tasks_title": "Задачи ещё выполняются",
            "close.tasks_body": "Дождитесь завершения этих задач перед закрытием:",
            "close.ollama_check": "Проверка состояния Ollama",
            "ollama.check": "ПРОВЕРИТЬ OLLAMA",
            "ollama.checking": "OLLAMA: ПРОВЕРКА",
            "ollama.online": "OLLAMA: ДОСТУПНА",
            "ollama.model_missing": "OLLAMA: МОДЕЛЬ НЕ НАЙДЕНА",
            "ollama.offline": "OLLAMA: НЕ ДОСТУПНА",
            "ollama.error": "OLLAMA: ОШИБКА ПРОВЕРКИ",
            "ollama.tip.online": "Локальный API отвечает, модель доступна.",
            "ollama.tip.missing": "Загрузите модель командой: ollama pull qwen2.5-coder:7b",
            "ollama.tip.offline": "Не удалось подключиться к локальному API Ollama.",
            "ollama.tip.error": "Не удалось обработать ответ API Ollama.",
            "tests.project": "Проект",
            "tests.status": "Статус",
            "tests.success": "Успешно",
            "tests.report": "Отчёт",
            "tests.output": "ВЫВОД",
            "tests.output_truncated": "Вывод сокращён",
            "tests.confirm_title": "Подтвердите запуск тестов",
            "tests.confirm_body": (
                "Тесты проекта {name} выполнят его Python-код в Windows "
                "Sandbox с отключённой сетью. Запускайте только проекты, "
                "которым доверяете. Продолжить?"
            ),
            "tests.running_title": "Тесты уже выполняются",
            "tests.running_body": "Дождитесь завершения текущего запуска тестов.",
            "tests.running_status": "Запуск тестов проекта: {name}",
            "tests.passed_title": "Тесты завершились",
            "tests.failed_title": "Тесты обнаружили ошибки",
            "tests.finished_status": "Тесты {name}: {status}",
            "tests.failed_status": "Не удалось выполнить тесты проекта: {name}",
            "tests.error_title": "Ошибка запуска тестов",
            "tests.environment": "Среда выполнения",
            "tests.no_tests_title": "Тесты не найдены",
            "tests.no_tests": "Для проекта {name} не найдены файлы tests/test*.py.",
            "tests.dependencies_confirm_title": "Подготовить зависимости проекта?",
            "tests.dependencies_confirm_body": (
                "Для проекта {name} обнаружен изменённый requirements.txt. "
                "Разрешить скачать только готовые wheel-пакеты? Установка "
                "пакетов будет выполнена офлайн внутри Windows Sandbox. "
                "Исходные архивы и прямые URL блокируются."
            ),
            "tests.dependencies_skipped": (
                "Тесты {name} не запущены: подготовка зависимостей отменена."
            ),
            "tests.skipped_status": "Запуск тестов {name} отменён.",
            "team.create_success_no_tests": (
                "Проект {name} создан и проверен; тесты не найдены."
            ),
            "tests.sandbox_unavailable": (
                "Windows Sandbox недоступен. Тесты не запускались."
            ),

            "build.title": "Центр сборки",
            "build.button": "СОБРАТЬ EXE",
            "build.refresh": "ОБНОВИТЬ ПРОЕКТЫ",
            "build.app_name_placeholder": "Название приложения",
            "build.icon_placeholder": "Необязательный файл .ico",
            "build.select_icon": "ВЫБРАТЬ ИКОНКУ",
            'build.onefile': 'ONEFILE — один EXE-файл',
            'build.windowed': 'WINDOWED — без консоли',
            "build.open_folder": "ОТКРЫТЬ ПАПКУ СБОРКИ",
            'build.ready': 'Готово — выберите проект',
            "build.project": "ПРОЕКТ",
            "build.entry": "ГЛАВНЫЙ ФАЙЛ",
            "build.app_name": "НАЗВАНИЕ ПРИЛОЖЕНИЯ",
            "build.icon": "ИКОНКА ПРИЛОЖЕНИЯ",
            "build.log": "ЖУРНАЛ СБОРКИ",
            "build.success": "Сборка успешно завершена",
            "build.failed": "Ошибка сборки",

            "projects.intro": "\u0421\u043e\u0437\u0434\u0430\u0432\u0430\u0439\u0442\u0435 \u043f\u0440\u043e\u0435\u043a\u0442\u044b, \u0434\u043e\u0431\u0430\u0432\u043b\u044f\u0439\u0442\u0435 \u0444\u0430\u0439\u043b\u044b \u0438 \u043f\u0440\u043e\u0432\u0435\u0440\u044f\u0439\u0442\u0435 \u043a\u043e\u0434.",

            "projects.name": "\u041d\u0410\u0417\u0412\u0410\u041d\u0418\u0415 \u041f\u0420\u041e\u0415\u041a\u0422\u0410",

            "projects.name_placeholder": "\u041d\u0430\u043f\u0440\u0438\u043c\u0435\u0440: MY_NEW_APP",

            "projects.filename": "\u0418\u041c\u042f \u0424\u0410\u0419\u041b\u0410",

            "projects.content": "\u0421\u041e\u0414\u0415\u0420\u0416\u0418\u041c\u041e\u0415 \u0424\u0410\u0419\u041b\u0410",

            "projects.content_placeholder": "\u0412\u0432\u0435\u0434\u0438\u0442\u0435 \u0438\u043b\u0438 \u0432\u0441\u0442\u0430\u0432\u044c\u0442\u0435 \u043a\u043e\u0434...",

            "projects.files_to_create": "\u0424\u0410\u0419\u041b\u042b \u0414\u041b\u042f \u0421\u041e\u0417\u0414\u0410\u041d\u0418\u042f",

            "projects.add_file": "\u0414\u041e\u0411\u0410\u0412\u0418\u0422\u042c \u0424\u0410\u0419\u041b",

            "projects.create_button": "\u0421\u041e\u0417\u0414\u0410\u0422\u042c \u041f\u0420\u041e\u0415\u041a\u0422",

            "projects.existing": "\u0421\u0423\u0429\u0415\u0421\u0422\u0412\u0423\u042e\u0429\u0418\u0415 \u041f\u0420\u041e\u0415\u041a\u0422\u042b",

            "projects.details_placeholder": "\u0412\u044b\u0431\u0435\u0440\u0438\u0442\u0435 \u043f\u0440\u043e\u0435\u043a\u0442, \u0447\u0442\u043e\u0431\u044b \u043f\u0440\u043e\u0441\u043c\u043e\u0442\u0440\u0435\u0442\u044c \u0435\u0433\u043e \u0444\u0430\u0439\u043b\u044b.",

            "projects.refresh": "\u041e\u0411\u041d\u041e\u0412\u0418\u0422\u042c",

            "projects.validate_button": "\u041f\u0420\u041e\u0412\u0415\u0420\u0418\u0422\u042c \u0412\u042b\u0411\u0420\u0410\u041d\u041d\u042b\u0419",

            "projects.quality": "\u041f\u0420\u041e\u0412\u0415\u0420\u041a\u0410 \u041a\u0410\u0427\u0415\u0421\u0422\u0412\u0410 \u041a\u041e\u0414\u0410",

            "projects.ready": "\u0413\u043e\u0442\u043e\u0432\u043e.",

            "team.intro": "\u0427\u0435\u0442\u044b\u0440\u0435 \u043b\u043e\u043a\u0430\u043b\u044c\u043d\u044b\u0445 AI-\u0441\u043f\u0435\u0446\u0438\u0430\u043b\u0438\u0441\u0442\u0430 \u0440\u0430\u0431\u043e\u0442\u0430\u044e\u0442 \u043d\u0430\u0434 \u043e\u0434\u043d\u043e\u0439 \u0437\u0430\u0434\u0430\u0447\u0435\u0439.",
            "team.task_label": "ЗАДАЧА ДЛЯ AI TEAM",
            "team.role.architect": "Архитектор",
            "team.role.coder": "Разработчик",
            "team.role.reviewer": "Ревьюер",
            "team.role.debugger": "Отладчик",

            "team.task_placeholder": "\u041e\u043f\u0438\u0448\u0438\u0442\u0435 \u043f\u0440\u043e\u0433\u0440\u0430\u043c\u043c\u0443 \u0438\u043b\u0438 \u0437\u0430\u0434\u0430\u0447\u0443 \u0434\u043b\u044f AI-\u043a\u043e\u043c\u0430\u043d\u0434\u044b...",

            "team.start": "\u0417\u0410\u041f\u0423\u0421\u0422\u0418\u0422\u042c AI TEAM",
            "team.create_project": "СОЗДАТЬ ПРОЕКТ ИЗ AI TEAM",
            "team.export_no_result": "Сначала запустите AI Team и дождитесь результата.",
            "team.export_starting": "Генерируем структуру и файлы проекта...",
            "team.export_error": "Ошибка генерации проекта: {error}",
            "team.export_invalid_package": "Модель вернула пустой или некорректный пакет.",
            "team.export_cancelled": "Создание проекта отменено.",
            "team.preview_title": "Предварительный просмотр проекта",
            "team.preview_body": "Имя проекта: {name}\nФайлов: {count}\n\nСписок файлов:\n{files}\n\nСоздать проект на диске?",
            "team.create_title": "Проект создан",
            "team.create_success": "Проект создан и проверен: {name}",
            "team.create_success_body": "Проект: {name}\nПапка: {path}\n\nОтчёт проверки: {report}",
            "team.create_validation_title": "Проект создан — найдены ошибки",
            "team.create_validation_body": "Проект: {name}\n\nОшибки проверки:\n{errors}\n\nОтчёт: {report}",
            "team.create_validation_failed": "Проект создан, но проверка обнаружила ошибки: {name}",


            "team.waiting": "\u041e\u0436\u0438\u0434\u0430\u043d\u0438\u0435 \u0437\u0430\u0434\u0430\u0447\u0438",

            "team.output_placeholder": "\u0420\u0435\u0437\u0443\u043b\u044c\u0442\u0430\u0442 \u0441\u043f\u0435\u0446\u0438\u0430\u043b\u0438\u0441\u0442\u0430 \u043f\u043e\u044f\u0432\u0438\u0442\u0441\u044f \u0437\u0434\u0435\u0441\u044c.",

            'build.no_projects': 'Проекты не найдены',
            'build.projects_found': 'Найдено проектов: {count}',
            'build.select_icon_dialog': 'Выберите значок приложения',
            'build.select_project_warning': 'Сначала выберите проект.',
            'build.entry_warning': 'Укажите стартовый файл.',
            'build.confirm_title': 'Подтверждение сборки EXE',
            'build.confirm_body': 'PyInstaller обработает исходный код и файлы проекта.\nСобирайте только проекты, коду которых вы доверяете.\n\nПроект: {project}\nСтартовый файл: {entry}\n\nПродолжить?',
            'build.already_running': 'Сборка уже выполняется.',
            'build.building': 'Выполняется сборка...',
            'build.starting': 'Запуск сборки PyInstaller...',
            'build.success_status': 'СБОРКА УСПЕШНА',
            'build.failed_status': 'ОШИБКА СБОРКИ',
            'build.completed_title': 'Сборка завершена',
            'build.completed_body': 'EXE успешно создан:\n{path}',
            'build.unknown_error': 'Неизвестная ошибка сборки',
            'build.failed_title': 'Сборка не удалась',
            'build.output_missing': 'Папка с результатом сборки не найдена.',
            'projects.missing_filename_title': 'Не указано имя файла',
            'projects.missing_filename_body': 'Введите имя файла.',
            'projects.empty_file_title': 'Пустой файл',
            'projects.empty_file_body': 'Сначала введите содержимое файла.',
            'projects.duplicate_title': 'Повтор файла',
            'projects.duplicate_body': 'Этот файл уже добавлен в список.',
            'projects.missing_name_title': 'Не указано имя',
            'projects.missing_name_body': 'Введите название проекта.',
            'projects.no_files_title': 'Нет файлов',
            'projects.no_files_body': 'Добавьте хотя бы один файл перед созданием проекта.',
            'projects.creation_failed': 'Не удалось создать проект',
            'projects.created_title': 'Проект создан',
            'projects.created_body': 'Проект: {name}\nПуть: {path}',
            'projects.creation_error': 'Ошибка создания',
            'projects.staged_count': 'Подготовлено файлов: {count}',
            'projects.created_status': 'Создано: {name}',
            'projects.found_count': 'Найдено проектов: {count}',
            'projects.no_selection_title': 'Проект не выбран',
            'projects.no_selection_body': 'Сначала выберите проект.',
            'projects.validation_errors': 'Проверка завершена с ошибками',
            'projects.validation_success': 'Проверка успешна',
            'projects.validation_error': 'Ошибка проверки',
            'projects.validation_finished': 'Проверка завершена: {name}',
            'projects.checked_files': 'Проверено файлов: {count}',
            'projects.report': 'Отчёт',
            'projects.no_syntax_errors': 'Ошибок синтаксиса Python не обнаружено.',
            'tests.running_title': 'Тесты уже выполняются',
            'tests.running_body': 'Выполнение тестов уже запущено.',
            'tests.confirm_title': 'Подтверждение запуска тестов',
            'tests.confirm_body': 'Запустить Python-тесты для проекта «{name}»?\n\nЭто запустит код проекта. Продолжайте, только если доверяете проекту и его тестам.',
            'tests.running_status': 'Тесты выполняются в фоновом режиме: {name}...',
            'tests.passed_title': 'Тесты пройдены',
            'tests.failed_title': 'Тесты не пройдены',
            'tests.finished_status': 'Тесты завершены: {name} — {status}',
            'tests.failed_status': 'Ошибка выполнения тестов: {name}',
            'tests.error_title': 'Ошибка Test Runner',
            'quality.title': 'Анализ качества кода',
            'quality.finished': 'Анализ кода завершён: {name}',
            'quality.error': 'Ошибка анализа кода',
            'team.enter_task': '\u0421\u043d\u0430\u0447\u0430\u043b\u0430 \u0432\u0432\u0435\u0434\u0438 \u0437\u0430\u0434\u0430\u0447\u0443.',
            'team.starting': '\u0417\u0430\u043f\u0443\u0441\u043a\u0430\u0435\u043c \u043a\u043e\u043c\u0430\u043d\u0434\u0443...',
            'team.completed': '\u041a\u043e\u043c\u0430\u043d\u0434\u0430 \u0437\u0430\u0432\u0435\u0440\u0448\u0438\u043b\u0430 \u0440\u0430\u0431\u043e\u0442\u0443. \u041e\u0442\u0447\u0451\u0442: {name}',
            'team.save_error': '\u0420\u0430\u0431\u043e\u0442\u0430 \u0437\u0430\u0432\u0435\u0440\u0448\u0435\u043d\u0430, \u043e\u0448\u0438\u0431\u043a\u0430 \u0441\u043e\u0445\u0440\u0430\u043d\u0435\u043d\u0438\u044f: {error}',
            'team.error': '\u041e\u0448\u0438\u0431\u043a\u0430 \u043a\u043e\u043c\u0430\u043d\u0434\u044b: {error}',
            'chat.generating': '\u0413\u0435\u043d\u0435\u0440\u0438\u0440\u0443\u044e \u043e\u0442\u0432\u0435\u0442...',

            "projects.title": "Проекты",
            "projects.create": "Создать проект",
            "projects.validate": "Проверить код",
            "projects.run_tests": "Запустить тесты",
            "repair.prepare_button": "ПОДГОТОВИТЬ РЕМОНТ",
            "repair.cancel_button": "ОТМЕНИТЬ ПАТЧ",
            "repair.apply_button": "ПРИМЕНИТЬ ПАТЧ",
            "repair.prepare_confirm_title": "Подготовка авто-ремонта",
            "repair.prepare_confirm_body": "Запустить тесты и подготовить патч для проекта {name}? Файлы проекта на этом этапе не изменяются.",
            "repair.preparing_status": "Подготавливаем исправление: {name}",
            "repair.preview_title": "Предпросмотр исправления",
            "repair.preview_ready": "Подготовлен патч. Изменяемых файлов: {count}. Изучите diff в подробностях. Применение не начнётся без отдельного подтверждения.",
            "repair.empty_preview": "Предпросмотр пуст.",
            "repair.patch_ready_status": "Патч подготовлен: {name}. Ожидает подтверждения.",
            "repair.apply_confirm_title": "Подтверждение применения",
            "repair.apply_confirm_body": "Применить подготовленный патч к проекту {name} и повторно запустить тесты? При ошибке система попытается выполнить откат.",
            "repair.applying_status": "Применяем патч: {name}",
            "repair.cancelled_status": "Подготовленный патч отменён. Файлы проекта не изменены.",
            "repair.result_title": "Результат авто-ремонта",
            "repair.result_status": "Авто-ремонт завершён: {status}",
            "repair.error_title": "Ошибка авто-ремонта",
            "repair.error_status": "Ошибка подготовки авто-ремонта.",
            "repair.critical_title": "Критическое состояние проекта",
            "repair.critical_status": "Требуется ручная проверка проекта: {name}",
            "repair.blocked_body": "Автоматические операции для этого проекта заблокированы. Проверьте файлы и резервные копии вручную перед дальнейшей работой.",
            "repair.pending_title": "Есть подготовленный патч",
            "repair.pending_body": "Сначала примените или отмените подготовленный патч. Обычные тесты пока заблокированы, чтобы не использовать устаревший результат.",
            "repair.no_pending_body": "Нет подготовленного патча для применения.",
            "repair.active_test_title": "Тесты ещё выполняются",
            "repair.active_test_body": "Дождитесь завершения обычных тестов перед подготовкой авто-ремонта.",

            "team.architect": "Архитектор",
            "team.coder": "Разработчик",
            "team.reviewer": "Ревьюер",
            "team.debugger": "Отладчик",
        },

        "en": {
            "app.title": "BLACK AI DEV TEAM",
            "nav.dashboard": "Dashboard",
            "nav.ai_chat": "AI Chat",
            "nav.ai_team": "AI Team",
            "nav.code_studio": "Code Studio",
            "nav.projects": "Projects",
            "nav.ui_designer": "UI Designer",
            "nav.image_lab": "Image Lab",
            "nav.3d_lab": "3D Lab",
            "nav.build_center": "Build Center",
            "nav.file_manager": "File Manager",
            "nav.diagnostics": "Diagnostics",
            "nav.settings": "Settings",
            "nav.logs": "Logs",

            "page.dashboard.description": "Local AI development environment | Windows workstation",
            "page.ai_chat.description": "Workspace for communicating with local AI models.",
            "page.ai_team.description": "Manage AI agent roles and tasks.",
            "page.code_studio.description": "Source code editor and development tools.",
            "page.projects.description": "Create and manage projects.",
            "page.ui_designer.description": "Design application interfaces.",
            "page.image_lab.description": "Image generation workspace.",
            "page.3d_lab.description": "3D modeling tools.",
            "page.build_center.description": "Build Windows EXE files and installers.",
            "page.file_manager.description": "Files, folders and workspaces.",
            "page.diagnostics.description": "Check Python, Ollama, GPU and environment.",
            "page.settings.description": "Application and local model settings.",
            "page.logs.description": "AI agent and application event log.",
            "module.placeholder": "This module is present in the interface. Its functionality will be added in stages.",
            "settings.title": "Settings",
            "settings.language": "Interface language",
            "settings.language_ru": "Russian",
            "settings.language_en": "English",
            "settings.language_saved": "Language saved successfully",

            "common.save": "Save",
            "common.cancel": "Cancel",
            "common.close": "Close",
            "common.refresh": "Refresh",
            "common.create": "Create",
            "common.delete": "Delete",
            "common.error": "Error",
            "common.success": "Success",
            "common.warning": "Warning",
            "chat.history_placeholder": "Conversation history will appear here...",
            "chat.input_placeholder": "Type a message...",
            "chat.send": "SEND",
            "chat.note": "The chat interface is ready. Responses are generated by the local Ollama model.",
            "build.full_log": "FULL LOG",
            "build.full_log_title": "Full build log",
            "build.center_title": "BUILD CENTER",
            "build.log_copy": "Copy all",
            "build.log_save": "Save build log",
            "build.log_saved_title": "Log saved",
            "build.log_saved_body": "File saved:",
            "build.log_save_error": "Save error",
            "app.subtitle": "DEVELOPMENT TEAM",
            "build.center_card": "Create a Windows executable from a project using PyInstaller.",
            "quality.project": "Project",
            "quality.files_checked": "Files checked",
            "quality.errors": "Errors",
            "quality.warnings": "Warnings",
            "quality.info": "Info",
            "quality.report": "REPORT",
            "quality.findings": "FINDINGS",
            "quality.no_issues": "No issues found.",
            "quality.fix": "Fix",
            "close.tasks_title": "Tasks are still running",
            "close.tasks_body": "Wait for these tasks to finish before closing:",
            "close.ollama_check": "Ollama status check",
            "ollama.check": "CHECK OLLAMA",
            "ollama.checking": "OLLAMA: CHECKING",
            "ollama.online": "OLLAMA: ONLINE",
            "ollama.model_missing": "OLLAMA: MODEL MISSING",
            "ollama.offline": "OLLAMA: OFFLINE",
            "ollama.error": "OLLAMA: CHECK ERROR",
            "ollama.tip.online": "The local API responds and the model is available.",
            "ollama.tip.missing": "Download the model with: ollama pull qwen2.5-coder:7b",
            "ollama.tip.offline": "Could not connect to the local Ollama API.",
            "ollama.tip.error": "Could not process the Ollama API response.",
            "tests.project": "Project",
            "tests.status": "Status",
            "tests.success": "Success",
            "tests.report": "Report",
            "tests.output": "OUTPUT",
            "tests.output_truncated": "Output truncated",
            "tests.confirm_title": "Confirm test execution",
            "tests.confirm_body": (
                "Tests for {name} will execute its Python code inside Windows "
                "Sandbox with networking disabled. Run only projects you "
                "trust. Continue?"
            ),
            "tests.running_title": "Tests are already running",
            "tests.running_body": "Wait for the current test run to finish.",
            "tests.running_status": "Running tests for project: {name}",
            "tests.passed_title": "Tests completed",
            "tests.failed_title": "Tests found errors",
            "tests.finished_status": "Tests for {name}: {status}",
            "tests.failed_status": "Could not run tests for project: {name}",
            "tests.error_title": "Test execution error",
            "tests.environment": "Execution environment",
            "tests.no_tests_title": "No tests found",
            "tests.no_tests": "No tests/test*.py files were found for project {name}.",
            "tests.dependencies_confirm_title": "Prepare project dependencies?",
            "tests.dependencies_confirm_body": (
                "Project {name} has a changed requirements.txt. Allow "
                "downloading binary wheel packages only? Packages will be "
                "installed offline inside Windows Sandbox. Source archives "
                "and direct URLs are blocked."
            ),
            "tests.dependencies_skipped": (
                "Tests for {name} were not run because dependency preparation "
                "was declined."
            ),
            "tests.skipped_status": "Test run for {name} was cancelled.",
            "team.create_success_no_tests": (
                "Project {name} was created and checked; no tests were found."
            ),
            "tests.sandbox_unavailable": (
                "Windows Sandbox is unavailable. Tests were not run."
            ),

            "build.title": "Build Center",
            "build.button": "BUILD EXE",
            "build.refresh": "REFRESH PROJECTS",
            "build.app_name_placeholder": "Application name",
            "build.icon_placeholder": "Optional .ico file",
            "build.select_icon": "SELECT ICON",
            "build.onefile": "ONEFILE ? single EXE",
            "build.windowed": "WINDOWED ? no console",
            "build.open_folder": "OPEN OUTPUT FOLDER",
            "build.ready": "Ready ? select a project",
            "build.project": "PROJECT",
            "build.entry": "ENTRY FILE",
            "build.app_name": "APPLICATION NAME",
            "build.icon": "APPLICATION ICON",
            "build.log": "BUILD LOG",
            "build.success": "Build completed successfully",
            "build.failed": "Build failed",

            "projects.intro": "Create projects, add source files and validate Python syntax.",

            "projects.name": "PROJECT NAME",

            "projects.name_placeholder": "Example: MY_NEW_APP",

            "projects.filename": "FILE NAME",

            "projects.content": "FILE CONTENT",

            "projects.content_placeholder": "Write or paste the source code for this file...",

            "projects.files_to_create": "FILES TO CREATE",

            "projects.add_file": "ADD FILE",

            "projects.create_button": "CREATE PROJECT",

            "projects.existing": "EXISTING PROJECTS",

            "projects.details_placeholder": "Select a project to inspect its files.",

            "projects.refresh": "REFRESH",

            "projects.validate_button": "VALIDATE SELECTED",

            "projects.quality": "CODE QUALITY CHECK",

            "projects.ready": "Ready.",

            "team.intro": "Four local AI specialists work together on one task.",
            "team.task_label": "AI TEAM TASK",
            "team.role.architect": "Architect",
            "team.role.coder": "Developer",
            "team.role.reviewer": "Reviewer",
            "team.role.debugger": "Debugger",

            "team.task_placeholder": "Describe the application or task for the AI team...",

            "team.start": "START AI TEAM",
            "team.create_project": "CREATE PROJECT FROM AI TEAM",
            "team.export_no_result": "Run AI Team and wait for its result first.",
            "team.export_starting": "Generating project structure and files...",
            "team.export_error": "Project generation error: {error}",
            "team.export_invalid_package": "The model returned an empty or invalid package.",
            "team.export_cancelled": "Project creation cancelled.",
            "team.preview_title": "Project preview",
            "team.preview_body": "Project name: {name}\nFiles: {count}\n\nFile list:\n{files}\n\nCreate this project on disk?",
            "team.create_title": "Project created",
            "team.create_success": "Project created and validated: {name}",
            "team.create_success_body": "Project: {name}\nFolder: {path}\n\nValidation report: {report}",
            "team.create_validation_title": "Project created — validation errors",
            "team.create_validation_body": "Project: {name}\n\nValidation errors:\n{errors}\n\nReport: {report}",
            "team.create_validation_failed": "Project created, but validation found errors: {name}",


            "team.waiting": "Waiting for a task",

            "team.output_placeholder": "The specialist's result will appear here.",

            'build.no_projects': 'No projects found',
            'build.projects_found': 'Projects found: {count}',
            'build.select_icon_dialog': 'Select application icon',
            'build.select_project_warning': 'Select a project first.',
            'build.entry_warning': 'Enter the entry file.',
            'build.confirm_title': 'Confirm EXE build',
            'build.confirm_body': "PyInstaller will process this project's source code and build files.\nOnly build projects whose code you trust.\n\nProject: {project}\nEntry file: {entry}\n\nContinue?",
            'build.already_running': 'A build is already running.',
            'build.building': 'Building...',
            'build.starting': 'Starting PyInstaller build...',
            'build.success_status': 'BUILD SUCCESS',
            'build.failed_status': 'BUILD FAILED',
            'build.completed_title': 'Build completed',
            'build.completed_body': 'EXE created successfully:\n{path}',
            'build.unknown_error': 'Unknown build error',
            'build.failed_title': 'Build failed',
            'build.output_missing': 'The output folder does not exist.',
            'projects.missing_filename_title': 'Missing filename',
            'projects.missing_filename_body': 'Enter a file name.',
            'projects.empty_file_title': 'Empty file',
            'projects.empty_file_body': 'Enter file content first.',
            'projects.duplicate_title': 'Duplicate file',
            'projects.duplicate_body': 'This file is already in the list.',
            'projects.missing_name_title': 'Missing name',
            'projects.missing_name_body': 'Enter a project name.',
            'projects.no_files_title': 'No files',
            'projects.no_files_body': 'Add at least one file before creating.',
            'projects.creation_failed': 'Project creation failed',
            'projects.created_title': 'Project created',
            'projects.created_body': 'Project: {name}\nPath: {path}',
            'projects.creation_error': 'Creation error',
            'projects.staged_count': 'Staged files: {count}',
            'projects.created_status': 'Created: {name}',
            'projects.found_count': 'Projects found: {count}',
            'projects.no_selection_title': 'No project selected',
            'projects.no_selection_body': 'Select a project first.',
            'projects.validation_errors': 'Validation completed with errors',
            'projects.validation_success': 'Validation successful',
            'projects.validation_error': 'Validation error',
            'projects.validation_finished': 'Validation finished: {name}',
            'projects.checked_files': 'Checked files: {count}',
            'projects.report': 'Report',
            'projects.no_syntax_errors': 'No Python syntax errors.',
            'tests.running_title': 'Tests running',
            'tests.running_body': 'A test run is already in progress.',
            'tests.confirm_title': 'Confirm test execution',
            'tests.confirm_body': "Run Python tests for project '{name}'?\n\nThis executes project code. Continue only if you trust the project and its tests.",
            'tests.running_status': 'Running tests in background: {name} ...',
            'tests.passed_title': 'Tests passed',
            'tests.failed_title': 'Tests not passed',
            'tests.finished_status': 'Tests finished: {name} - {status}',
            'tests.failed_status': 'Test execution failed: {name}',
            'tests.error_title': 'Test Runner error',
            'quality.title': 'Code quality analysis',
            'quality.finished': 'Code analysis finished: {name}',
            'quality.error': 'Code analysis error',
            'team.enter_task': 'Enter a task first.',
            'team.starting': 'Starting the team...',
            'team.completed': 'The team has finished. Report: {name}',
            'team.save_error': 'Work finished, but saving failed: {error}',
            'team.error': 'Team error: {error}',
            'chat.generating': 'Generating response...',

            "projects.title": "Projects",
            "projects.create": "Create project",
            "projects.validate": "Validate code",
            "projects.run_tests": "Run tests",
            "repair.prepare_button": "PREPARE REPAIR",
            "repair.cancel_button": "CANCEL PATCH",
            "repair.apply_button": "APPLY PATCH",
            "repair.prepare_confirm_title": "Prepare auto-repair",
            "repair.prepare_confirm_body": "Run tests and prepare a patch for project {name}? Project files will not be changed at this stage.",
            "repair.preparing_status": "Preparing repair: {name}",
            "repair.preview_title": "Repair preview",
            "repair.preview_ready": "A patch is ready. Files to change: {count}. Review the diff in details. Nothing will be applied without separate confirmation.",
            "repair.empty_preview": "The preview is empty.",
            "repair.patch_ready_status": "Patch prepared: {name}. Awaiting approval.",
            "repair.apply_confirm_title": "Confirm patch application",
            "repair.apply_confirm_body": "Apply the prepared patch to project {name} and run tests again? The system will attempt rollback if verification fails.",
            "repair.applying_status": "Applying patch: {name}",
            "repair.cancelled_status": "Prepared patch cancelled. Project files were not changed.",
            "repair.result_title": "Auto-repair result",
            "repair.result_status": "Auto-repair finished: {status}",
            "repair.error_title": "Auto-repair error",
            "repair.error_status": "Auto-repair preparation failed.",
            "repair.critical_title": "Critical project state",
            "repair.critical_status": "Manual project inspection required: {name}",
            "repair.blocked_body": "Automatic operations for this project are blocked. Manually inspect project files and backups before continuing.",
            "repair.pending_title": "A patch is pending",
            "repair.pending_body": "Apply or cancel the prepared patch first. Normal tests are temporarily blocked to avoid using stale results.",
            "repair.no_pending_body": "There is no prepared patch to apply.",
            "repair.active_test_title": "Tests are still running",
            "repair.active_test_body": "Wait for normal tests to finish before preparing auto-repair.",

            "team.architect": "Architect",
            "team.coder": "Coder",
            "team.reviewer": "Reviewer",
            "team.debugger": "Debugger",
        },
    }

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
        self.load()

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
                delete=False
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
            raise ValueError(
                f"Unsupported language: {language}"
            )

        previous_language = self.language
        self.language = language

        try:
            self.save()
        except Exception:
            self.language = previous_language
            raise

        return True

    def get(self, key, default=None):
        translations = self.TRANSLATIONS.get(self.language, {})
        return translations.get(key, default if default is not None else key)

    def get_language(self):
        return self.language

    def get_available_languages(self):
        return {
            "ru": self.get_translation_for("ru", "settings.language_ru"),
            "en": self.get_translation_for("en", "settings.language_en"),
        }

    @classmethod
    def get_translation_for(cls, language, key):
        translations = cls.TRANSLATIONS.get(language, {})
        return translations.get(key, key)
