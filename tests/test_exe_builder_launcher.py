import tempfile
import unittest
from pathlib import Path

from app.core.exe_builder import EXEBuilder


class RuntimeLauncherTests(unittest.TestCase):
    def test_launcher_sets_user_temp_and_starts_the_matching_exe(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_dir = Path(temporary_directory)
            launcher = EXEBuilder._write_runtime_launcher(
                output_dir, "SampleApp"
            )
            content = launcher.read_text(encoding="utf-8")

        self.assertIn(
            r"%~dp0.runtime-temp\SampleApp",
            content,
        )
        self.assertIn('set "TEMP=%APP_RUNTIME_TEMP%"', content)
        self.assertIn('set "TMP=%APP_RUNTIME_TEMP%"', content)
        self.assertIn('"%~dp0SampleApp.exe" %*', content)
