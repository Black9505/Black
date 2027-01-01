"""Unit tests for DependencyScanner."""
import pytest
from pathlib import Path
from unittest.mock import Mock, patch
from PySide6.QtWidgets import QApplication
from app.ui.pages.dependency_scanner_page import DependencyScanner, ScanWorker


@pytest.fixture
def app():
    if QApplication.instance() is None:
        app = QApplication([])
    return QApplication.instance()


@pytest.fixture
def scanner(app):
    return DependencyScanner()


class TestDependencyScanner:
    def test_initializes(self, scanner):
        assert scanner.project_path_input is not None
        assert scanner.scan_btn is not None
        assert scanner.stop_btn is not None
        assert scanner.progress_bar is not None
        assert scanner.vuln_list is not None
        assert scanner.outdated_list is not None
        assert scanner.all_list is not None
        assert scanner.log_output is not None

    def test_scan_btn_enabled_initially(self, scanner):
        assert scanner.scan_btn.isEnabled() is True

    def test_stop_btn_disabled_initially(self, scanner):
        assert scanner.stop_btn.isEnabled() is False

    def test_get_vulnerable_count_no_scan(self, scanner):
        """Should return 0 when no scan has been performed."""
        assert scanner.get_vulnerable_count() == 0

    def test_get_outdated_count_no_scan(self, scanner):
        """Should return 0 when no scan has been performed."""
        assert scanner.get_outdated_count() == 0

    def test_get_scan_results_no_scan(self, scanner):
        """Should return None when no scan has been performed."""
        assert scanner.get_scan_results() is None


class TestScanWorker:
    def test_worker_initializes(self):
        """Worker should initialize with default project path."""
        worker = ScanWorker()
        assert worker.project_path is not None
        assert worker.use_pip_audit is True

    def test_worker_with_custom_path(self, tmp_path):
        """Worker should use custom project path."""
        worker = ScanWorker(project_path=str(tmp_path))
        assert worker.project_path == str(tmp_path)

    def test_parse_requirements_empty(self):
        """Should return empty list for empty requirements file."""
        worker = ScanWorker()
        req_file = Path(__file__).parent / "test_requirements_empty.txt"
        req_file.write_text("", encoding="utf-8")
        try:
            packages = worker._parse_requirements(req_file)
            assert packages == []
        finally:
            req_file.unlink(missing_ok=True)

    def test_parse_requirements_with_packages(self, tmp_path):
        """Should parse packages from requirements file."""
        worker = ScanWorker()
        req_file = tmp_path / "requirements.txt"
        req_file.write_text("requests==2.28.0\nflask>=2.0.0\nnumpy\n", encoding="utf-8")
        packages = worker._parse_requirements(req_file)
        assert len(packages) == 3
        assert packages[0]["name"] == "requests"
        assert packages[0]["version"] == "2.28.0"
        assert packages[1]["name"] == "flask"
        assert packages[2]["name"] == "numpy"
        assert packages[2]["version"] == "unknown"

    def test_parse_requirements_skips_comments(self, tmp_path):
        """Should skip comment lines."""
        worker = ScanWorker()
        req_file = tmp_path / "requirements.txt"
        req_file.write_text("# This is a comment\nrequests==2.28.0\n# Another comment\n", encoding="utf-8")
        packages = worker._parse_requirements(req_file)
        assert len(packages) == 1
        assert packages[0]["name"] == "requests"

    def test_parse_requirements_skips_options(self, tmp_path):
        """Should skip option lines starting with -."""
        worker = ScanWorker()
        req_file = tmp_path / "requirements.txt"
        req_file.write_text("-r base.txt\nrequests==2.28.0\n--index-url https://pypi.org\n", encoding="utf-8")
        packages = worker._parse_requirements(req_file)
        assert len(packages) == 1
