import tempfile
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

import pytest
from unittest.mock import patch

from app.core.windows_sandbox import (
    SANDBOX_MEMORY_MB,
    WindowsSandboxBuildRunner,
    WindowsSandboxRunner,
    WindowsSandboxError,
    _GUEST_BUILD_LOGON_SCRIPT,
    _GUEST_BUILD_RUNNER,
    _GUEST_LOGON_SCRIPT,
    _GUEST_TEST_RUNNER,
)


# ---------------------------------------------------------------------------
# Pytest-style unit tests
# ---------------------------------------------------------------------------


class TestWindowsSandboxError:
    """Test WindowsSandboxError exception."""

    def test_is_runtime_error(self):
        assert issubclass(WindowsSandboxError, RuntimeError)

    def test_error_message(self):
        err = WindowsSandboxError("test error")
        assert str(err) == "test error"


class TestGuestScripts:
    """Test guest script loading."""

    def test_guest_test_runner_has_sandbox_paths(self):
        assert "C:\\SandboxWheelhouse" in _GUEST_TEST_RUNNER
        assert "C:\\SandboxProject" in _GUEST_TEST_RUNNER

    def test_guest_logon_script_has_timeout(self):
        assert "Sandbox worker exceeded its time limit" in _GUEST_LOGON_SCRIPT

    def test_guest_build_runner_has_pip_offline(self):
        assert "--no-index" in _GUEST_BUILD_RUNNER
        assert "--require-hashes" in _GUEST_BUILD_RUNNER

    def test_guest_build_logon_script_has_timeout(self):
        assert "Sandbox build exceeded its time limit" in _GUEST_BUILD_LOGON_SCRIPT


class TestAssertNotLink:
    """Test _assert_not_link helper."""

    def test_real_path_passes(self, tmp_path):
        from app.core.windows_sandbox import _assert_not_link

        _assert_not_link(tmp_path)

    def test_symlink_raises(self, tmp_path):
        from app.core.windows_sandbox import _assert_not_link

        link = tmp_path / "link"
        try:
            link.symlink_to(tmp_path, target_is_directory=True)
        except OSError:
            pytest.skip("Cannot create symlink (may require admin)")

        with pytest.raises(WindowsSandboxError, match="Symlink"):
            _assert_not_link(link)


class TestAssertRealDir:
    """Test _assert_real_dir helper."""

    def test_real_dir_passes(self, tmp_path):
        from app.core.windows_sandbox import _assert_real_dir

        _assert_real_dir(tmp_path)

    def test_file_raises(self, tmp_path):
        from app.core.windows_sandbox import _assert_real_dir

        file_path = tmp_path / "file.txt"
        file_path.write_text("x")

        with pytest.raises(WindowsSandboxError, match="Expected a real directory"):
            _assert_real_dir(file_path)

    def test_nonexistent_raises(self, tmp_path):
        from app.core.windows_sandbox import _assert_real_dir

        nonexistent = tmp_path / "nonexistent"

        with pytest.raises(WindowsSandboxError, match="Expected a real directory"):
            _assert_real_dir(nonexistent)


class TestWriteConfig:
    """Test WSB config generation."""

    def test_config_disables_networking(self, tmp_path):
        project = tmp_path / "project"
        tools = tmp_path / "tools"
        output = tmp_path / "output"
        python = tmp_path / "python"
        wheels = tmp_path / "wheels"

        for d in (project, tools, output, python, wheels):
            d.mkdir()

        config = tmp_path / "config.wsb"
        WindowsSandboxRunner._write_config(config, project, tools, output, python, wheels)

        tree = ET.parse(config).getroot()
        assert tree.findtext("Networking") == "Disable"
        assert tree.findtext("ProtectedClient") == "Enable"
        assert tree.findtext("MemoryInMB") == str(SANDBOX_MEMORY_MB)

    def test_config_only_output_is_writable(self, tmp_path):
        project = tmp_path / "project"
        tools = tmp_path / "tools"
        output = tmp_path / "output"
        python = tmp_path / "python"
        wheels = tmp_path / "wheels"

        for d in (project, tools, output, python, wheels):
            d.mkdir()

        config = tmp_path / "config.wsb"
        WindowsSandboxRunner._write_config(config, project, tools, output, python, wheels)

        tree = ET.parse(config).getroot()
        mappings = tree.findall("./MappedFolders/MappedFolder")
        writable = [m.findtext("SandboxFolder") for m in mappings if m.findtext("ReadOnly") == "false"]
        assert writable == [r"C:\SandboxOutput"]

    def test_config_with_icon(self, tmp_path):
        project = tmp_path / "project"
        tools = tmp_path / "tools"
        output = tmp_path / "output"
        python = tmp_path / "python"
        wheels = tmp_path / "wheels"
        icon = tmp_path / "icon"

        for d in (project, tools, output, python, wheels, icon):
            d.mkdir()

        config = tmp_path / "config.wsb"
        WindowsSandboxRunner._write_config(
            config, project, tools, output, python, wheels,
            icon_root=icon,
        )

        tree = ET.parse(config).getroot()
        folders = {m.findtext("SandboxFolder") for m in tree.findall("./MappedFolders/MappedFolder")}
        assert r"C:\SandboxIcon" in folders


class TestStageProject:
    """Test project staging."""

    def test_staging_excludes_git_and_venv(self, tmp_path):
        source = tmp_path / "source"
        source.mkdir()
        (source / "main.py").write_text("x")
        (source / ".git").mkdir()
        (source / "venv").mkdir()
        (source / "tests").mkdir()
        (source / "tests" / "test_main.py").write_text("pass")

        staged = tmp_path / "staged"
        WindowsSandboxRunner._stage_project(source, staged)

        assert (staged / "main.py").exists()
        assert not (staged / ".git").exists()
        assert not (staged / "venv").exists()
        assert (staged / "tests" / "test_main.py").exists()

    def test_staging_validates_tree(self, tmp_path):
        source = tmp_path / "source"
        source.mkdir()
        (source / "main.py").write_text("x")

        staged = tmp_path / "staged"
        WindowsSandboxRunner._stage_project(source, staged)

        # Should not raise
        WindowsSandboxRunner._validate_project_tree(staged)


class TestProjectRoot:
    """Test _project_root resolution."""

    def test_project_root_found(self, tmp_path):
        project = tmp_path / "test_project"
        project.mkdir()

        with patch("app.core.windows_sandbox.ProjectTestEnvironment"), \
             patch("app.core.windows_sandbox.TestRunner"):
            runner = WindowsSandboxRunner(
                workspace_root=tmp_path,
                sandbox_executable="/dev/null",
            )

        root = runner._project_root("test_project")
        assert root == project.resolve()

    def test_project_root_not_found(self, tmp_path):
        with patch("app.core.windows_sandbox.ProjectTestEnvironment"), \
             patch("app.core.windows_sandbox.TestRunner"):
            runner = WindowsSandboxRunner(
                workspace_root=tmp_path,
                sandbox_executable="/dev/null",
            )

        with pytest.raises(FileNotFoundError):
            runner._project_root("nonexistent")


class TestBuildPublish:
    """Test build artifact publishing."""

    def test_publish_file(self, tmp_path):
        source = tmp_path / "sandbox.exe"
        target = tmp_path / "dist" / "Sample.exe"
        target.parent.mkdir()
        source.write_bytes(b"new")

        WindowsSandboxBuildRunner._publish_file(source, target)
        assert target.read_bytes() == b"new"

    def test_publish_directory(self, tmp_path):
        source_dir = tmp_path / "sandbox-dir"
        target_dir = tmp_path / "dist" / "Sample"
        source_dir.mkdir()
        target_dir.parent.mkdir(parents=True)
        target_dir.mkdir()
        (source_dir / "new.dll").write_bytes(b"new")
        (target_dir / "old.dll").write_bytes(b"old")

        WindowsSandboxBuildRunner._publish_directory(source_dir, target_dir)

        assert sorted(p.name for p in target_dir.iterdir()) == ["new.dll"]


# ---------------------------------------------------------------------------
# Existing unittest tests
# ---------------------------------------------------------------------------


class WindowsSandboxConfigTests(unittest.TestCase):
    def test_guest_runner_and_logon_script_are_valid_python_and_reference_no_host_paths(self):
        compile(_GUEST_TEST_RUNNER, "run_tests.py", "exec")
        # shutdown.exe command was removed as dangerous — VM shuts down automatically.
        self.assertNotIn("shutdown.exe /s", _GUEST_LOGON_SCRIPT)
        self.assertIn("exit 0", _GUEST_LOGON_SCRIPT)
        self.assertIn("Sandbox worker exceeded its time limit", _GUEST_LOGON_SCRIPT)
        self.assertNotIn("SandboxSitePackages", _GUEST_TEST_RUNNER)
        self.assertIn("C:\\SandboxWheelhouse", _GUEST_TEST_RUNNER)

    def test_guest_build_runner_is_valid_and_installs_offline(self):
        compile(_GUEST_BUILD_RUNNER, "run_build.py", "exec")
        self.assertIn("--no-index", _GUEST_BUILD_RUNNER)
        self.assertIn("PyInstaller", _GUEST_BUILD_RUNNER)
        self.assertIn(
            "Sandbox build exceeded its time limit",
            _GUEST_BUILD_LOGON_SCRIPT,
        )

    def test_wsb_disables_network_and_maps_only_output_as_writable(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            project = root / "project"
            tools = root / "tools"
            output = root / "output"
            python = root / "python"
            wheels = root / "wheels"
            for directory in (project, tools, output, python, wheels):
                directory.mkdir()

            config = root / "run.wsb"
            WindowsSandboxRunner._write_config(
                config,
                project,
                tools,
                output,
                python,
                wheels,
            )
            document = ET.parse(config).getroot()

        self.assertEqual(document.findtext("Networking"), "Disable")
        self.assertEqual(document.findtext("ProtectedClient"), "Enable")
        self.assertEqual(
            document.findtext("MemoryInMB"),
            str(SANDBOX_MEMORY_MB),
        )
        mappings = document.findall("./MappedFolders/MappedFolder")
        writable = [
            mapping.findtext("SandboxFolder")
            for mapping in mappings
            if mapping.findtext("ReadOnly") == "false"
        ]
        self.assertEqual(writable, [r"C:\SandboxOutput"])
        self.assertEqual(
            {mapping.findtext("SandboxFolder") for mapping in mappings},
            {
                r"C:\SandboxProject",
                r"C:\SandboxTools",
                r"C:\SandboxOutput",
                r"C:\SandboxPython",
                r"C:\SandboxWheelhouse",
            },
        )

    def test_project_snapshot_excludes_dependency_and_git_folders(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            (source / "tests").mkdir(parents=True)
            (source / ".git").mkdir()
            (source / "node_modules").mkdir()
            (source / "tests" / "test_app.py").write_text(
                "import unittest\n",
                encoding="utf-8",
            )
            (source / ".git" / "secret").write_text("git", encoding="utf-8")
            (source / "node_modules" / "large").write_text(
                "ignored",
                encoding="utf-8",
            )
            staged = root / "staged"

            WindowsSandboxRunner._stage_project(source, staged)

            self.assertTrue((staged / "tests" / "test_app.py").is_file())
            self.assertFalse((staged / ".git").exists())
            self.assertFalse((staged / "node_modules").exists())

    def test_build_wsb_maps_only_output_as_writable(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            project = root / "project"
            tools = root / "tools"
            output = root / "output"
            python = root / "python"
            wheels = root / "wheels"
            icon = root / "icon"
            for directory in (project, tools, output, python, wheels, icon):
                directory.mkdir()

            config = root / "run_build.wsb"
            WindowsSandboxRunner._write_config(
                config,
                project,
                tools,
                output,
                python,
                wheels,
                command_script="run_build.ps1",
                icon_root=icon,
            )
            document = ET.parse(config).getroot()

        mappings = document.findall("./MappedFolders/MappedFolder")
        writable = [
            mapping.findtext("SandboxFolder")
            for mapping in mappings
            if mapping.findtext("ReadOnly") == "false"
        ]
        self.assertEqual(writable, [r"C:\SandboxOutput"])
        self.assertIn(
            r"C:\SandboxIcon",
            {mapping.findtext("SandboxFolder") for mapping in mappings},
        )
        self.assertIn(
            r"C:\SandboxTools\run_build.ps1",
            document.findtext("./LogonCommand/Command"),
        )

    def test_build_artifacts_are_published_without_retaining_stale_files(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source_file = root / "sandbox.exe"
            target_file = root / "dist" / "Sample.exe"
            target_file.parent.mkdir()
            source_file.write_bytes(b"new")
            target_file.write_bytes(b"old")

            WindowsSandboxBuildRunner._publish_file(
                source_file,
                target_file,
            )

            source_directory = root / "sandbox-dir"
            target_directory = root / "dist" / "Sample"
            source_directory.mkdir()
            target_directory.mkdir()
            (source_directory / "new.dll").write_bytes(b"new")
            (target_directory / "old.dll").write_bytes(b"old")

            WindowsSandboxBuildRunner._publish_directory(
                source_directory,
                target_directory,
            )

            self.assertEqual(target_file.read_bytes(), b"new")
            self.assertEqual(
                sorted(path.name for path in target_directory.iterdir()),
                ["new.dll"],
            )
