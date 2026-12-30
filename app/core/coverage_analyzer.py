"""Coverage analyzer for BLACK AI DEV TEAM projects.

Provides code coverage analysis, static code analysis with ruff/pylint,
and visualization of code quality metrics.
"""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class CoverageAnalyzer:
    """Analyzes code coverage and code quality for projects."""

    workspace_root: Path

    def __init__(self, workspace_root: Path) -> None:
        self.workspace_root = workspace_root.resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)

    def _run_command(self, cwd: Path, *args: str, timeout: int = 120) -> subprocess.CompletedProcess[str]:
        """Run a command and return the result."""
        result = subprocess.run(
            list(args),
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return result

    def run_coverage(self, project_name: str) -> dict[str, Any]:
        """Run coverage analysis on a project.

        Args:
            project_name: Name of the project.

        Returns:
            dict with coverage results.
        """
        project_path = self.workspace_root / project_name

        if not project_path.exists():
            return {
                "success": False,
                "error": f"Project not found: {project_name}",
                "status": "project_not_found",
            }

        try:
            # Run coverage
            python_exe = "python"
            cmd = [
                python_exe,
                "-m",
                "coverage",
                "run",
                "-m",
                "unittest",
                "discover",
                "-s",
                str(project_path / "tests"),
                "-p",
                "test*.py",
            ]

            result = self._run_command(project_path, *cmd, timeout=120)

            if result.returncode != 0:
                # Try without coverage if coverage module not installed
                cmd_no_cov = [
                    python_exe,
                    "-m",
                    "unittest",
                    "discover",
                    "-s",
                    str(project_path / "tests"),
                    "-p",
                    "test*.py",
                    "-v",
                ]
                result = self._run_command(project_path, *cmd_no_cov, timeout=120)

                return {
                    "success": result.returncode == 0,
                    "status": "PASSED" if result.returncode == 0 else "FAILED",
                    "return_code": result.returncode,
                    "output": result.stdout + result.stderr,
                    "coverage_available": False,
                    "message": "Coverage module not installed. Tests ran without coverage.",
                }

            # Generate coverage report
            report_cmd = [
                python_exe,
                "-m",
                "coverage",
                "report",
                "-m",
                "--show-missing",
            ]
            report_result = self._run_command(project_path, *report_cmd, timeout=60)

            # Generate HTML coverage report
            html_cmd = [
                python_exe,
                "-m",
                "coverage",
                "html",
                "-d",
                str(project_path / "coverage_html"),
            ]
            self._run_command(project_path, *html_cmd, timeout=60)

            # Parse coverage data
            coverage_data = self._parse_coverage_report(report_result.stdout)

            return {
                "success": True,
                "status": "COMPLETED",
                "return_code": result.returncode,
                "output": result.stdout,
                "coverage_available": True,
                "coverage_data": coverage_data,
                "html_report_path": str(project_path / "coverage_html" / "index.html"),
            }

        except subprocess.TimeoutExpired:
            return {
                "success": False,
                "error": "Coverage analysis timed out",
                "status": "timeout",
            }
        except FileNotFoundError:
            return {
                "success": False,
                "error": "Python not found or coverage module not installed",
                "status": "coverage_not_available",
                "message": "Install coverage with: pip install coverage",
            }
        except Exception as error:
            return {
                "success": False,
                "error": str(error),
                "status": "error",
            }

    def _parse_coverage_report(self, report_text: str) -> dict[str, Any]:
        """Parse coverage report text into structured data.

        Args:
            report_text: Output from coverage report command.

        Returns:
            dict with coverage statistics.
        """
        lines = report_text.strip().split("\n")

        total_lines = 0
        covered_lines = 0
        missing_lines = 0
        file_stats = []

        for line in lines:
            parts = line.split()
            if len(parts) >= 4 and parts[0].upper().startswith("NAME"):
                continue  # Skip header
            if len(parts) >= 4 and parts[0].replace(".", "").replace("/", "").isalnum():
                try:
                    stmts = int(parts[1])
                    missing = int(parts[3].rstrip(")")) if parts[3].endswith(")") else 0
                    covered = stmts - missing
                    pct = (covered / stmts * 100) if stmts > 0 else 0

                    file_stats.append(
                        {
                            "file": parts[0],
                            "statements": stmts,
                            "covered": covered,
                            "missing": missing,
                            "percentage": round(pct, 1),
                        }
                    )

                    total_lines += stmts
                    covered_lines += covered
                    missing_lines += missing
                except (ValueError, IndexError):
                    continue

        overall_pct = (covered_lines / total_lines * 100) if total_lines > 0 else 0

        return {
            "total_statements": total_lines,
            "covered_statements": covered_lines,
            "missing_statements": missing_lines,
            "overall_percentage": round(overall_pct, 1),
            "files": file_stats,
        }

    def run_ruff_analysis(self, project_name: str) -> dict[str, Any]:
        """Run ruff static analysis on a project.

        Args:
            project_name: Name of the project.

        Returns:
            dict with ruff analysis results.
        """
        project_path = self.workspace_root / project_name

        if not project_path.exists():
            return {
                "success": False,
                "error": f"Project not found: {project_name}",
                "status": "project_not_found",
            }

        try:
            cmd = [
                "ruff",
                "check",
                str(project_path),
                "--output-format",
                "json",
            ]

            result = self._run_command(project_path, *cmd, timeout=60)

            if result.returncode not in (0, 1):  # 1 means issues found
                return {
                    "success": False,
                    "error": result.stderr,
                    "status": "ruff_not_available",
                    "message": "Install ruff with: pip install ruff",
                }

            issues = []
            if result.stdout.strip():
                try:
                    issues = json.loads(result.stdout)
                except json.JSONDecodeError:
                    issues = []

            return {
                "success": True,
                "status": "COMPLETED",
                "issues_count": len(issues),
                "issues": issues,
            }

        except FileNotFoundError:
            return {
                "success": False,
                "error": "Ruff not installed",
                "status": "ruff_not_available",
                "message": "Install ruff with: pip install ruff",
            }
        except Exception as error:
            return {
                "success": False,
                "error": str(error),
                "status": "error",
            }

    def run_pylint_analysis(self, project_name: str) -> dict[str, Any]:
        """Run pylint static analysis on a project.

        Args:
            project_name: Name of the project.

        Returns:
            dict with pylint analysis results.
        """
        project_path = self.workspace_root / project_name

        if not project_path.exists():
            return {
                "success": False,
                "error": f"Project not found: {project_name}",
                "status": "project_not_found",
            }

        try:
            cmd = [
                "pylint",
                str(project_path),
                "--output-format=json",
            ]

            result = self._run_command(project_path, *cmd, timeout=120)

            issues = []
            score = 0

            if result.stdout.strip():
                try:
                    issues = json.loads(result.stdout)
                    if issues:
                        score = issues[0].get("score", 0)
                except json.JSONDecodeError:
                    pass

            return {
                "success": True,
                "status": "COMPLETED",
                "score": round(score, 2),
                "issues_count": len(issues),
                "issues": issues[:50],  # Limit to 50 issues
            }

        except FileNotFoundError:
            return {
                "success": False,
                "error": "Pylint not installed",
                "status": "pylint_not_available",
                "message": "Install pylint with: pip install pylint",
            }
        except Exception as error:
            return {
                "success": False,
                "error": str(error),
                "status": "error",
            }

    def generate_quality_report(self, project_name: str) -> dict[str, Any]:
        """Generate comprehensive quality report.

        Args:
            project_name: Name of the project.

        Returns:
            dict with complete quality analysis.
        """
        coverage_result = self.run_coverage(project_name)
        ruff_result = self.run_ruff_analysis(project_name)
        pylint_result = self.run_pylint_analysis(project_name)

        return {
            "project": project_name,
            "timestamp": subprocess.run(["date", "/t"], capture_output=True, text=True).stdout.strip(),
            "coverage": coverage_result,
            "ruff": ruff_result,
            "pylint": pylint_result,
        }
