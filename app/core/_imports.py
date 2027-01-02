"""Centralized lazy imports to avoid circular dependencies and duplication.

All modules that need to import from project_environment, windows_sandbox,
build_history, or other core modules with ImportError protection should
use these functions instead of inline try/except blocks.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Cached module references — populated on first access
# ---------------------------------------------------------------------------

_project_environment = None
_windows_sandbox = None
_build_history = None


def get_project_environment():
    """Return ProjectTestEnvironment class, importing lazily on first call."""
    global _project_environment
    if _project_environment is not None:
        return _project_environment
    try:
        from .project_environment import ProjectTestEnvironment
        _project_environment = ProjectTestEnvironment
    except ImportError:
        try:
            from project_environment import ProjectTestEnvironment
            _project_environment = ProjectTestEnvironment
        except ImportError:
            _project_environment = None
    return _project_environment


def get_windows_sandbox_runner():
    """Return WindowsSandboxRunner class, importing lazily on first call."""
    global _windows_sandbox
    if _windows_sandbox is not None:
        return _windows_sandbox
    try:
        from .windows_sandbox import WindowsSandboxRunner
        _windows_sandbox = WindowsSandboxRunner
    except ImportError:
        try:
            from windows_sandbox import WindowsSandboxRunner
            _windows_sandbox = WindowsSandboxRunner
        except ImportError:
            _windows_sandbox = None
    return _windows_sandbox


def get_build_history():
    """Return BuildRecord and BuildHistoryService, importing lazily."""
    global _build_history
    if _build_history is not None:
        return _build_history
    try:
        from .build_history import BuildRecord, BuildHistoryService
        _build_history = (BuildRecord, BuildHistoryService)
    except ImportError:
        try:
            from build_history import BuildRecord, BuildHistoryService
            _build_history = (BuildRecord, BuildHistoryService)
        except ImportError:
            _build_history = None
    return _build_history


def get_windows_sandbox_build_runner():
    """Return WindowsSandboxBuildRunner class, importing lazily."""
    global _windows_sandbox_build
    if '_windows_sandbox_build' not in globals():
        try:
            from .windows_sandbox import WindowsSandboxBuildRunner
            _windows_sandbox_build = WindowsSandboxBuildRunner
        except ImportError:
            try:
                from windows_sandbox import WindowsSandboxBuildRunner
                _windows_sandbox_build = WindowsSandboxBuildRunner
            except ImportError:
                _windows_sandbox_build = None
    return _windows_sandbox_build
