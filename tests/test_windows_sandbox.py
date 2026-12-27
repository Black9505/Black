import tempfile
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from app.core.windows_sandbox import (
    SANDBOX_MEMORY_MB,
    WindowsSandboxRunner,
    _GUEST_LOGON_SCRIPT,
    _GUEST_TEST_RUNNER,
)


class WindowsSandboxConfigTests(unittest.TestCase):
    def test_guest_runner_and_logon_script_are_valid_python_and_reference_no_host_paths(self):
        compile(_GUEST_TEST_RUNNER, "run_tests.py", "exec")
        self.assertIn("shutdown.exe /s /t 0", _GUEST_LOGON_SCRIPT)
        self.assertIn("Sandbox worker exceeded its time limit", _GUEST_LOGON_SCRIPT)
        self.assertNotIn("SandboxSitePackages", _GUEST_TEST_RUNNER)
        self.assertIn("C:\\SandboxWheelhouse", _GUEST_TEST_RUNNER)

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
