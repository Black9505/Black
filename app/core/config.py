"""Centralized configuration constants for the BLACK AI DEV TEAM application.

All magic numbers, size limits, timeouts, and domain-specific constants
are defined here to make them easy to find, audit, and adjust.
"""
from __future__ import annotations

# ---------------------------------------------------------------------------
# Sandbox limits
# ---------------------------------------------------------------------------
MAX_PROJECT_FILES: int = 5_000
MAX_PROJECT_SIZE: int = 100_000_000  # 100 MB
SANDBOX_MEMORY_MB: int = 2048
SANDBOX_TIMEOUT_SECONDS: int = 240
SANDBOX_BUILD_TIMEOUT_SECONDS: int = 600
MAX_OUTPUT_SIZE: int = 1_000_000  # 1 MB
MAX_BUILD_OUTPUT_SIZE: int = 1_500_000_000  # 1.5 GB
MAX_WINDOWS_PATH_UNITS: int = 240
FILE_ATTRIBUTE_REPARSE_POINT: int = 0x0400
SANDBOX_TEMP_PREFIX: str = ".sandbox-stage-"

# ---------------------------------------------------------------------------
# Project environment / wheelhouse
# ---------------------------------------------------------------------------
MAX_REQUIREMENTS_SIZE: int = 100_000
MAX_WHEEL_COUNT: int = 1_000
MAX_WHEELHOUSE_SIZE: int = 250_000_000  # 250 MB
MAX_BUILD_WHEELHOUSE_SIZE: int = 750_000_000  # 750 MB
DOWNLOAD_TIMEOUT_SECONDS: int = 300
BUILD_TOOL_REQUIREMENTS: tuple[str, ...] = ("pyinstaller>=6,<7",)

# ---------------------------------------------------------------------------
# Repair patch
# ---------------------------------------------------------------------------
PATCH_MAX_FILES: int = 20
PATCH_MAX_FILE_SIZE: int = 100_000
PATCH_MAX_TOTAL_SIZE: int = 500_000
PATCH_MAX_PATH_LENGTH: int = 240

# ---------------------------------------------------------------------------
# Sandbox manifest (project package)
# ---------------------------------------------------------------------------
MANIFEST_MAX_FILES: int = 40
MANIFEST_MAX_FILE_SIZE: int = 100_000
MANIFEST_MAX_TOTAL_SIZE: int = 1_000_000
MANIFEST_SCHEMA_VERSION: int = 1

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOG_MAX_BYTES: int = 10 * 1024 * 1024  # 10 MB
LOG_BACKUP_COUNT: int = 5
LOG_MAX_RETRIES: int = 3

# ---------------------------------------------------------------------------
# AI / Ollama
# ---------------------------------------------------------------------------
MAX_PROMPT_LENGTH: int = 32_000
CONFIG_FILENAME: str = "ollama.json"

# ---------------------------------------------------------------------------
# Project ignores (used by sandbox staging, project environment, etc.)
# ---------------------------------------------------------------------------
PROJECT_IGNORES: set[str] = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "build",
    "dist",
}
