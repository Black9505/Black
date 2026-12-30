"""Task presets — predefined templates for common project types.

Provides ready-to-use project templates that users can select from the UI.
Each preset includes a description, required dependencies, and a base
project structure with placeholder files.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

__all__ = [
    "PRESETS",
    "TaskPreset",
]


class TaskPreset:
    """Represents a predefined project template."""

    def __init__(
        self,
        id: str,
        title: str,
        description: str,
        dependencies: list[str],
        required_files: list[str],
        task_template: str,
    ) -> None:
        self.id = id
        self.title = title
        self.description = description
        self.dependencies = dependencies
        self.required_files = required_files
        self.task_template = task_template

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "dependencies": self.dependencies,
            "required_files": self.required_files,
            "task_template": self.task_template,
        }

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "TaskPreset":
        return TaskPreset(
            id=data["id"],
            title=data["title"],
            description=data["description"],
            dependencies=data["dependencies"],
            required_files=data["required_files"],
            task_template=data["task_template"],
        )


# ---------------------------------------------------------------------------
# Presets registry
# ---------------------------------------------------------------------------

PRESETS: list[TaskPreset] = [
    TaskPreset(
        id="crud_app",
        title="CRUD приложение",
        description="Полнофункциональное CRUD-приложение с базой данных SQLite, REST API и UI",
        dependencies=["flask>=3.0", "sqlite3"],
        required_files=["app.py", "models.py", "routes.py", "requirements.txt"],
        task_template=(
            "Создай CRUD-приложение на Flask с SQLite. "
            "Необходимые компоненты:\n"
            "- app.py — точка входа приложения\n"
            "- models.py — модели данных (SQLAlchemy или raw SQLite)\n"
            "- routes.py — REST API endpoints (GET, POST, PUT, DELETE)\n"
            "- requirements.txt — зависимости\n\n"
            "Приложение должно поддерживать полный цикл CRUD для сущности "
            "(например, задачи, пользователи, товары). "
            "Добавь базовую валидацию ввода и обработку ошибок."
        ),
    ),
    TaskPreset(
        id="telegram_bot",
        title="Telegram бот",
        description="Telegram бот с обработкой команд, inline-режимами и хранилищем",
        dependencies=["aiogram>=3.0", "aiohttp>=3.9"],
        required_files=["bot.py", "handlers.py", "keyboard.py", "requirements.txt"],
        task_template=(
            "Создай Telegram бота на aiogram 3.x. "
            "Необходимые компоненты:\n"
            "- bot.py — инициализация бота, dispatcher\n"
            "- handlers.py — обработчики команд (start, help, и кастомные)\n"
            "- keyboard.py — inline и reply клавиатуры\n"
            "- requirements.txt — зависимости\n\n"
            "Бот должен поддерживать минимум 3 команды, "
            "обработку текстовых сообщений и иметь красивую клавиатуру. "
            "Добавь обработку ошибок и логирование."
        ),
    ),
    TaskPreset(
        id="api_server",
        title="API сервер",
        description="REST API сервер с аутентификацией, валидацией и документацией",
        dependencies=["fastapi>=0.100", "uvicorn>=0.23", "pydantic>=2.0"],
        required_files=["main.py", "models.py", "routes.py", "auth.py", "requirements.txt"],
        task_template=(
            "Создай REST API сервер на FastAPI. "
            "Необходимые компоненты:\n"
            "- main.py — точка входа, инициализация FastAPI\n"
            "- models.py — Pydantic модели\n"
            "- routes.py — API endpoints\n"
            "- auth.py — базовая аутентификация (JWT или API key)\n"
            "- requirements.txt — зависимости\n\n"
            "API должно иметь минимум 4 endpoint'а с CRUD операциями. "
            "Добавь валидацию через Pydantic, обработку ошибок и "
            "автоматическую документацию (Swagger/ReDoc)."
        ),
    ),
    TaskPreset(
        id="utility",
        title="Утилита",
        description="Консольная утилита для обработки файлов, конвертации данных или автоматизации",
        dependencies=["click>=8.0", "rich>=13.0"],
        required_files=["cli.py", "processor.py", "utils.py", "requirements.txt"],
        task_template=(
            "Создай консольную утилиту на Python. "
            "Необходимые компоненты:\n"
            "- cli.py — CLI интерфейс через click\n"
            "- processor.py — основная логика обработки\n"
            "- utils.py — вспомогательные функции\n"
            "- requirements.txt — зависимости\n\n"
            "Утилита должна принимать аргументы командной строки, "
            "обрабатывать входные данные и выводить результат. "
            "Добавь прогресс-бар через rich, валидацию ввода "
            "и обработку ошибок."
        ),
    ),
]


def get_preset(preset_id: str) -> TaskPreset | None:
    """Get a preset by ID.

    Parameters
    ----------
    preset_id : str
        The preset identifier (e.g. "crud_app").

    Returns
    -------
    TaskPreset | None
        The matching preset, or ``None`` if not found.
    """
    for preset in PRESETS:
        if preset.id == preset_id:
            return preset
    return None


def list_presets() -> list[dict[str, Any]]:
    """List all available presets.

    Returns
    -------
    list[dict]
        List of preset metadata dicts.
    """
    return [preset.to_dict() for preset in PRESETS]


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------

__all__ = [
    "PRESETS",
    "TaskPreset",
    "get_preset",
    "list_presets",
]
