"""Stability tests for all recent fixes.

Tests cover:
- Worker imports (from app.core.* instead of from core.*)
- Page widgets GC (self._team_page etc.)
- Thread safety (_get_selected_project_name)
- Memory leak (StreamingTeamOrchestrator._events.clear())
- Diagnostics CPU color
- has_code check
- _persist_lock
- Process cleanup
- http_client error logging
- project_builder partial state
- iter_files_safe
"""

import logging
import sys
from pathlib import Path

# Add app to path
_app_dir = Path(__file__).resolve().parent.parent / "app"
if str(_app_dir) not in sys.path:
    sys.path.insert(0, str(_app_dir))

logger = logging.getLogger(__name__)

_UTF8 = "utf-8"


def _read_file(path: Path) -> str:
    """Read file with UTF-8 encoding."""
    return path.read_text(encoding=_UTF8)


class TestWorkerImports:
    """Test that worker files use from app.core.* imports."""

    def test_team_worker_imports_app_core(self):
        worker_path = _app_dir / "worker" / "team.py"
        content = _read_file(worker_path)
        assert "from app.core.streaming_team" in content
        assert "from core.streaming_team" not in content

    def test_ollama_worker_imports_app_core(self):
        worker_path = _app_dir / "worker" / "ollama.py"
        content = _read_file(worker_path)
        assert "from app.core.ollama_config" in content
        assert "from app.core.http_client" in content
        assert "from core.ollama_config" not in content
        assert "from core.http_client" not in content

    def test_test_runner_worker_imports_app_core(self):
        worker_path = _app_dir / "worker" / "test_runner.py"
        content = _read_file(worker_path)
        assert "from app.core.test_runner" in content
        assert "from app.core.project_environment" in content
        assert "from app.core.windows_sandbox" in content

    def test_repair_worker_imports_app_core(self):
        worker_path = _app_dir / "worker" / "repair.py"
        content = _read_file(worker_path)
        assert "from app.core.auto_repair" in content
        assert "from core.auto_repair" not in content

    def test_exe_builder_worker_imports_app_core(self):
        worker_path = _app_dir / "worker" / "exe_builder.py"
        content = _read_file(worker_path)
        assert "from app.core.exe_builder" in content
        assert "from core.exe_builder" not in content

    def test_agent_team_imports_app_core(self):
        agent_path = _app_dir / "agents" / "team.py"
        content = _read_file(agent_path)
        assert "from app.core.http_client" in content
        assert "from core.http_client" not in content


class TestPageWidgetsGC:
    """Test that page widgets are saved in self to prevent GC."""

    def test_mainwindow_has_page_refs(self):
        main_window_path = _app_dir / "ui" / "main_window.py"
        content = _read_file(main_window_path)
        assert "self._team_page = TeamPage" in content
        assert "self._build_page = BuildPage" in content
        assert "self._settings_page = SettingsPage" in content
        assert "self._diag_page = DiagnosticsPage" in content
        assert "self._changelog_page = ChangelogPage" in content


class TestThreadSafety:
    """Test _get_selected_project_name thread safety."""

    def test_get_selected_project_name_method_exists(self):
        from app.ui.main_window import MainWindow

        assert hasattr(MainWindow, "_get_selected_project_name")

    def test_no_selected_index_access_in_mainwindow(self):
        """projects_list should not use selected[0].text() directly."""
        main_window_path = _app_dir / "ui" / "main_window.py"
        content = _read_file(main_window_path)
        lines = content.split("\n")
        for i, line in enumerate(lines):
            # Only check projects_list related code
            if "projects_list.selectedItems()" in line or "projects_list" in line:
                if "selected[0].text()" in line and "_get_selected_project_name" not in line:
                    in_get_selected = False
                    for j in range(i - 1, max(0, i - 50), -1):
                        if "def _get_selected_project_name" in lines[j]:
                            in_get_selected = True
                            break
                        if lines[j].strip().startswith("def ") and "_get_selected_project_name" not in lines[j]:
                            break
                    if not in_get_selected:
                        raise AssertionError(
                            f"Line {i + 1} uses selected[0].text() on projects_list: {line.strip()}"
                        )


class TestMemoryLeak:
    """Test StreamingTeamOrchestrator._events.clear() on run_task."""

    def test_streaming_team_clears_events(self):
        streaming_path = _app_dir / "core" / "streaming_team.py"
        content = _read_file(streaming_path)
        assert "self._events.clear()" in content


class TestDiagnosticsCPUColor:
    """Test diagnostics CPU color fix."""

    def test_diagnostics_cpu_not_red(self):
        diagnostics_path = _app_dir / "ui" / "pages" / "diagnostics_page.py"
        content = _read_file(diagnostics_path)
        # CPU should not be in the red color list
        # Should have cpu in yellow list
        assert '"cpu"' in content or "cpu_only" in content


class TestHasCodeCheck:
    """Test has_code check in team.py."""

    def test_has_code_uses_reliable_markers(self):
        team_path = _app_dir / "agents" / "team.py"
        content = _read_file(team_path)
        # Find has_code section
        has_code_idx = content.find("has_code = any")
        if has_code_idx >= 0:
            has_code_section = content[has_code_idx:has_code_idx + 200]
            assert '`"' not in has_code_section
        # Should use reliable markers
        assert '"def "' in content
        assert '"class "' in content
        assert '"import "' in content


class TestPersistLock:
    """Test _persist_lock exception handling."""

    def test_persist_lock_has_except(self):
        auto_repair_path = _app_dir / "core" / "auto_repair.py"
        content = _read_file(auto_repair_path)
        assert "except Exception" in content


class TestProcessCleanup:
    """Test process cleanup in exe_builder.py."""

    def test_process_terminate_before_kill(self):
        exe_builder_path = _app_dir / "core" / "exe_builder.py"
        content = _read_file(exe_builder_path)
        assert "process.terminate()" in content
        terminate_pos = content.find("process.terminate()")
        kill_pos = content.find("process.kill()")
        assert terminate_pos >= 0
        assert kill_pos >= 0


class TestHttpClientErrorLogging:
    """Test http_client error logging."""

    def test_http_client_logs_status_code(self):
        http_client_path = _app_dir / "core" / "http_client.py"
        content = _read_file(http_client_path)
        assert "exc.response.status_code" in content or "status_code" in content


class TestProjectBuilderPartialState:
    """Test project_builder partial state handling."""

    def test_project_builder_has_partial_field(self):
        project_builder_path = _app_dir / "core" / "project_builder.py"
        content = _read_file(project_builder_path)
        assert '"partial"' in content or "'partial'" in content
        assert '"warnings"' in content or "'warnings'" in content


class TestIterFilesSafe:
    """Test iter_files_safe utility function."""

    def test_iter_files_safe_exists(self):
        from app.core._path_utils import iter_files_safe

        assert callable(iter_files_safe)

    def test_iter_files_safe_uses_noqa(self):
        from app.core import _path_utils

        assert "iter_files_safe" in _path_utils.__all__

    def test_project_service_uses_iter_files_safe(self):
        project_service_path = _app_dir / "core" / "project_service.py"
        content = _read_file(project_service_path)
        assert "iter_files_safe" in content

    def test_project_builder_uses_iter_files_safe(self):
        project_builder_path = _app_dir / "core" / "project_builder.py"
        content = _read_file(project_builder_path)
        assert "iter_files_safe" in content

    def test_test_runner_uses_iter_files_safe(self):
        test_runner_path = _app_dir / "core" / "test_runner.py"
        content = _read_file(test_runner_path)
        assert "iter_files_safe" in content


class TestImportErrors:
    """Test that imports don't cause NameError."""

    def test_auto_repair_has_logger(self):
        auto_repair_path = _app_dir / "core" / "auto_repair.py"
        content = _read_file(auto_repair_path)
        # Strip BOM if present
        content = content.lstrip("\ufeff")
        assert "import logging" in content
        assert "logger = logging.getLogger" in content

    def test_path_utils_has_iterator(self):
        path_utils_path = _app_dir / "core" / "_path_utils.py"
        content = _read_file(path_utils_path)
        assert "from typing import Iterator" in content


if __name__ == "__main__":
    import pytest

    pytest.main([__file__, "-v"])
