"""Code quality dashboard — metrics and analysis for projects.

Provides cyclomatic complexity, PEP8 compliance, and coverage metrics.
"""

from __future__ import annotations

import json
import logging
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core._path_utils import validate_project_path

logger = logging.getLogger(__name__)

__all__ = ["CodeQualityAnalyzer", "QualityReport"]


class QualityReport:
    """Aggregated code quality report."""

    def __init__(
        self,
        project_name: str,
        pep8_score: float = 10.0,
        complexity_avg: float = 0.0,
        complexity_max: float = 0.0,
        coverage: float = 0.0,
        total_lines: int = 0,
        test_lines: int = 0,
        issues_count: int = 0,
        issues: list[dict] | None = None,
    ):
        self.project_name = project_name
        self.pep8_score = max(0.0, min(10.0, pep8_score))
        self.complexity_avg = round(complexity_avg, 2)
        self.complexity_max = round(complexity_max, 2)
        self.coverage = round(max(0.0, min(100.0, coverage)), 1)
        self.total_lines = total_lines
        self.test_lines = test_lines
        self.issues_count = issues_count
        self.issues = issues or []

    @property
    def grade(self) -> str:
        """Letter grade A-F based on combined metrics."""
        score = (
            self.pep8_score * 7 +  # 70% weight
            self.coverage * 0.2 +  # 20% weight
            max(0, 10 - self.complexity_max) * 0.3  # 10% weight
        ) / 10
        if score >= 9.0:
            return "A"
        elif score >= 8.0:
            return "B"
        elif score >= 7.0:
            return "C"
        elif score >= 6.0:
            return "D"
        return "F"

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_name": self.project_name,
            "grade": self.grade,
            "pep8_score": self.pep8_score,
            "complexity_avg": self.complexity_avg,
            "complexity_max": self.complexity_max,
            "coverage": self.coverage,
            "total_lines": self.total_lines,
            "test_lines": self.test_lines,
            "issues_count": self.issues_count,
            "issues": self.issues[:20],  # Top 20 issues
            "timestamp": datetime.now().isoformat(),
        }


class CodeQualityAnalyzer:
    """Analyzes code quality metrics for Python projects.

    Features:
    - PEP8/style checking with pycodestyle/flake8
    - Cyclomatic complexity with radon
    - Coverage with coverage.py
    - Line counting
    - Automated issue detection
    """

    def __init__(self, workspace_root: Path) -> None:
        self.workspace_root = workspace_root.resolve()

    def analyze_project(self, project_name: str) -> QualityReport:
        """Run full quality analysis on a project.

        Returns QualityReport with all metrics.
        """
        project_path = self.workspace_root / project_name

        pep8_score = self._check_pep8(project_path)
        complexity = self._analyze_complexity(project_path)
        coverage = self._run_coverage(project_path)
        lines = self._count_lines(project_path)
        issues = self._detect_issues(project_path)

        return QualityReport(
            project_name=project_name,
            pep8_score=pep8_score,
            complexity_avg=complexity["avg"],
            complexity_max=complexity["max"],
            coverage=coverage,
            total_lines=lines["total"],
            test_lines=lines["tests"],
            issues_count=len(issues),
            issues=issues,
        )

    def _check_pep8(self, project_path: Path) -> float:
        """Check PEP8 compliance. Returns score 0-10."""
        try:
            validate_project_path(project_path)
        except (ValueError, FileNotFoundError) as error:
            logger.warning("Invalid project path for PEP8 check: %s", error)
            return 5.0

        try:
            result = subprocess.run(
                ["python", "-m", "pycodestyle", "--count", str(project_path)],
                capture_output=True,
                text=True,
                timeout=60,
            )
            errors = int(result.stdout.strip()) if result.stdout.strip() else 0
            if errors == 0:
                return 10.0
            # Scale: 1 error = 10.0, 100+ errors = 0.0
            return max(0.0, 10.0 - errors * 0.1)
        except (FileNotFoundError, subprocess.TimeoutExpired, ValueError):
            return 5.0  # Default if tool not available

    def _analyze_complexity(self, project_path: Path) -> dict[str, float]:
        """Analyze cyclomatic complexity. Returns avg and max."""
        try:
            validate_project_path(project_path)
        except (ValueError, FileNotFoundError) as error:
            logger.warning("Invalid project path for complexity analysis: %s", error)
            return {"avg": 0.0, "max": 0.0}

        try:
            result = subprocess.run(
                ["python", "-m", "radon.cc", "-s", str(project_path)],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if result.returncode != 0:
                return {"avg": 0.0, "max": 0.0}

            max_complexity = 0.0
            total = 0
            count = 0

            for line in result.stdout.splitlines():
                # Parse: path/to/file.py:N:M - C
                parts = line.split(":")
                if len(parts) >= 3:
                    try:
                        complexity = float(parts[-1].split("-")[-1].strip())
                        max_complexity = max(max_complexity, complexity)
                        total += complexity
                        count += 1
                    except (ValueError, IndexError):
                        continue

            return {
                "avg": round(total / count, 2) if count > 0 else 0.0,
                "max": round(max_complexity, 2),
            }
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return {"avg": 0.0, "max": 0.0}

    def _run_coverage(self, project_path: Path) -> float:
        """Run coverage analysis. Returns percentage 0-100."""
        try:
            validate_project_path(project_path)
        except (ValueError, FileNotFoundError) as error:
            logger.warning("Invalid project path for coverage analysis: %s", error)
            return 0.0

        try:
            # Run tests with coverage
            result = subprocess.run(
                ["python", "-m", "coverage", "run", "--source=" + str(project_path.name),
                 "-m", "pytest", str(project_path / "tests"), "-q"],
                capture_output=True,
                text=True,
                timeout=120,
                cwd=str(project_path),
            )

            if result.returncode not in (0, 1):  # 1 = some tests failed
                # Try without tests dir
                result = subprocess.run(
                    ["python", "-m", "coverage", "run", "--source=" + str(project_path.name),
                     "-m", "pytest", "-q"],
                    capture_output=True,
                    text=True,
                    timeout=120,
                    cwd=str(project_path),
                )

            # Get coverage report
            result = subprocess.run(
                ["python", "-m", "coverage", "report"],
                capture_output=True,
                text=True,
                timeout=30,
                cwd=str(project_path),
            )

            # Parse percentage from report
            for line in result.stdout.splitlines():
                if "TOTAL" in line:
                    parts = line.split()
                    for part in parts:
                        if "%" in part:
                            return float(part.replace("%", ""))

            return 0.0

        except (FileNotFoundError, subprocess.TimeoutExpired):
            return 0.0

    def _count_lines(self, project_path: Path) -> dict[str, int]:
        """Count source and test lines."""
        total = 0
        tests = 0

        for root, dirs, files in __import__("os").walk(project_path, topdown=True):
            dirs[:] = [d for d in dirs if d not in {".git", "__pycache__", ".venv", "venv"}]
            for fname in files:
                if fname.endswith(".py"):
                    fpath = Path(root) / fname
                    try:
                        count = len(fpath.read_text(encoding="utf-8").splitlines())
                        total += count
                        if "/tests/" in str(fpath) or fname.startswith("test_"):
                            tests += count
                    except (OSError, UnicodeDecodeError):
                        continue

        return {"total": total, "tests": tests}

    def _detect_issues(self, project_path: Path, max_issues: int = 20) -> list[dict]:
        """Detect common code issues."""
        issues: list[dict] = []

        for root, dirs, files in __import__("os").walk(project_path, topdown=True):
            dirs[:] = [d for d in dirs if d not in {".git", "__pycache__", ".venv", "venv"}]
            for fname in files:
                if not fname.endswith(".py"):
                    continue

                fpath = Path(root) / fname
                try:
                    lines = fpath.read_text(encoding="utf-8").splitlines()
                    for i, line in enumerate(lines, 1):
                        stripped = line.strip()

                        # TODO/FIXME comments
                        if stripped.startswith("# TODO") or stripped.startswith("# FIXME"):
                            issues.append({
                                "file": str(fpath.relative_to(project_path)),
                                "line": i,
                                "type": "todo",
                                "message": stripped,
                            })

                        # print() statements
                        elif stripped.startswith("print("):
                            issues.append({
                                "file": str(fpath.relative_to(project_path)),
                                "line": i,
                                "type": "print",
                                "message": "Use logging instead of print()",
                            })

                        # Bare except
                        elif stripped == "except:" or stripped.startswith("except:"):
                            issues.append({
                                "file": str(fpath.relative_to(project_path)),
                                "line": i,
                                "type": "bare_except",
                                "message": "Use specific exception types",
                            })

                except (OSError, UnicodeDecodeError):
                    continue

                if len(issues) >= max_issues * 2:
                    break

            if len(issues) >= max_issues * 2:
                break

        # Sort by type priority
        priority = {"bare_except": 0, "print": 1, "todo": 2}
        issues.sort(key=lambda i: priority.get(i["type"], 3))

        return issues[:max_issues]

    def generate_report(self, project_name: str) -> str:
        """Generate human-readable report."""
        report = self.analyze_project(project_name)
        d = report.to_dict()

        output = [
            f"{'='*60}",
            f"CODE QUALITY REPORT — {project_name}",
            f"{'='*60}",
            f"Grade: {d['grade']}",
            f"PEP8 Score: {d['pep8_score']:.1f}/10.0",
            f"Avg Complexity: {d['complexity_avg']:.2f}",
            f"Max Complexity: {d['complexity_max']:.2f}",
            f"Coverage: {d['coverage']:.1f}%",
            f"Total Lines: {d['total_lines']}",
            f"Test Lines: {d['test_lines']}",
            f"Issues Found: {d['issues_count']}",
            f"{'='*60}",
        ]

        if d["issues"]:
            output.append("\nTOP ISSUES:")
            for i, issue in enumerate(d["issues"][:10], 1):
                output.append(f"  {i}. [{issue['type']}] {issue['file']}:{issue['line']} — {issue['message']}")

        return "\n".join(output)
