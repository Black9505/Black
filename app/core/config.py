"""Centralized configuration constants for the BLACK AI DEV TEAM application.

All magic numbers, size limits, timeouts, and domain-specific constants
are defined here to make them easy to find, audit, and adjust.

Sections
--------
Sandbox limits
    Maximum project file count, size caps, memory and timeout constraints
    for the sandboxed execution environment.

Project environment / wheelhouse
    Limits for requirements files, wheel counts, wheelhouse sizes, and
    download/build timeouts.

Repair patch
    Constraints on repair patch files: maximum file count, individual and
    total size limits, and path length restrictions.

Sandbox manifest
    Limits for the project package manifest (file count, sizes, schema version).

Logging
    Log rotation parameters: maximum file size, backup count, and retry limits.

AI / Ollama
    Maximum prompt length for AI requests and the default Ollama config filename.

Project ignores
    Set of directory/file patterns excluded from sandbox staging and project
    environment operations.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Sandbox limits
# ---------------------------------------------------------------------------
MAX_PROJECT_FILES: int = 5_000
"""Maximum number of files allowed in a generated project."""
MAX_PROJECT_SIZE: int = 100_000_000  # 100 MB
"""Maximum total size (bytes) of a generated project."""
SANDBOX_MEMORY_MB: int = 2048
"""Maximum memory (MB) allocated to the sandboxed execution environment."""
SANDBOX_TIMEOUT_SECONDS: int = 240
"""Maximum execution time (seconds) for sandboxed operations."""
SANDBOX_BUILD_TIMEOUT_SECONDS: int = 600
"""Maximum build time (seconds) for sandboxed build operations."""
MAX_OUTPUT_SIZE: int = 1_000_000  # 1 MB
"""Maximum stdout/stderr output size (bytes) from sandboxed operations."""
MAX_BUILD_OUTPUT_SIZE: int = 1_500_000_000  # 1.5 GB
"""Maximum build output size (bytes) for large build operations."""
MAX_WINDOWS_PATH_UNITS: int = 240
"""Maximum number of path components allowed on Windows."""
FILE_ATTRIBUTE_REPARSE_POINT: int = 0x0400
"""Windows file attribute flag for reparse points (symlinks, junctions)."""
SANDBOX_TEMP_PREFIX: str = ".sandbox-stage-"
"""Prefix for temporary sandbox staging directories."""

# ---------------------------------------------------------------------------
# Project environment / wheelhouse
# ---------------------------------------------------------------------------
MAX_REQUIREMENTS_SIZE: int = 100_000
"""Maximum size (bytes) of a requirements.txt file."""
MAX_WHEEL_COUNT: int = 1_000
"""Maximum number of wheel files allowed in a wheelhouse."""
MAX_WHEELHOUSE_SIZE: int = 250_000_000  # 250 MB
"""Maximum total size (bytes) of a wheelhouse directory."""
MAX_BUILD_WHEELHOUSE_SIZE: int = 750_000_000  # 750 MB
"""Maximum total size (bytes) for build wheelhouse operations."""
DOWNLOAD_TIMEOUT_SECONDS: int = 300
"""Maximum time (seconds) to wait for package downloads."""
BUILD_TOOL_REQUIREMENTS: tuple[str, ...] = ("pyinstaller>=6,<7",)
"""Build tool version constraints for project packaging."""

# ---------------------------------------------------------------------------
# Repair patch
# ---------------------------------------------------------------------------
PATCH_MAX_FILES: int = 20
"""Maximum number of files allowed in a repair patch."""
PATCH_MAX_FILE_SIZE: int = 100_000
"""Maximum size (bytes) of a single file in a repair patch."""
PATCH_MAX_TOTAL_SIZE: int = 500_000
"""Maximum total size (bytes) of all files in a repair patch."""
PATCH_MAX_PATH_LENGTH: int = 240
"""Maximum file path length (bytes) in a repair patch."""

# ---------------------------------------------------------------------------
# Sandbox manifest (project package)
# ---------------------------------------------------------------------------
MANIFEST_MAX_FILES: int = 40
"""Maximum number of entries in a sandbox manifest."""
MANIFEST_MAX_FILE_SIZE: int = 100_000
"""Maximum size (bytes) of a single file in a manifest."""
MANIFEST_MAX_TOTAL_SIZE: int = 1_000_000
"""Maximum total size (bytes) of a manifest."""
MANIFEST_SCHEMA_VERSION: int = 1
"""Current schema version for sandbox manifests."""

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOG_MAX_BYTES: int = 10 * 1024 * 1024  # 10 MB
"""Maximum size (bytes) of a single log file before rotation."""
LOG_BACKUP_COUNT: int = 5
"""Number of rotated log files to retain."""
LOG_MAX_RETRIES: int = 3
"""Maximum number of retry attempts for log write operations."""

# ---------------------------------------------------------------------------
# AI / Ollama
# ---------------------------------------------------------------------------
MAX_PROMPT_LENGTH: int = 32_000
"""Maximum length of a prompt sent to the AI model."""
CONFIG_FILENAME: str = "ollama.json"
"""Default filename for the Ollama configuration file."""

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
"""Directory and file patterns excluded from sandbox staging and project
environment operations. These prevent unnecessary files from being included
in the sandboxed execution environment."""
