"""Code Validator — static analysis for Python projects."""

from __future__ import annotations

import ast
import importlib.util
import re
import sys
from pathlib import Path

from ._path_utils import APP_ROOT, _is_link

__all__ = [
    "CodeValidator",
]

SKIP_DIRS = {".venv", "venv", "__pycache__", "build", "dist", "node_modules", ".git"}

SECRET_PATTERN = re.compile(
    r"""(?i)\b(api[_-]?key|secret[_-]?key|password|passwd|token)\b""" r"""\s*[:=]\s*["']([^"' ]{8,})["']"""
)

PLACEHOLDERS = {"your_api_key", "your_secret", "changeme", "replace_me", "example", "password123"}


class CodeValidator:
    def __init__(self, project_root=None):
        self.project_root = Path(project_root or APP_ROOT).resolve()

    def _issue(self, issues, severity, file, line, code, message, fix=""):
        issues.append(
            {
                "severity": severity,
                "file": str(file),
                "line": line,
                "code": code,
                "message": message,
                "recommendation": fix,
            }
        )

    def _check_unused_imports(self, tree, source, filename, issues):
        imported = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for item in node.names:
                    name = item.asname or item.name.split(".")[0]
                    imported.append((name, node.lineno, item.name))
            elif isinstance(node, ast.ImportFrom):
                for item in node.names:
                    if item.name == "*":
                        continue
                    name = item.asname or item.name
                    imported.append((name, node.lineno, item.name))

        used = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)}

        for name, line, original in imported:
            if name not in used:
                self._issue(
                    issues,
                    "warning",
                    filename,
                    line,
                    "UNUSED_IMPORT",
                    f"Import '{original}' may be unused.",
                    "Remove the import if it is not needed.",
                )

    def _check_ast_security(self, tree, filename, issues):
        # ????????? ??????? ?????????? ????????:
        # import subprocess as sp
        # from os import system as execute
        aliases = {}

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for item in node.names:
                    bound_name = item.asname or item.name.split(".")[0]
                    aliases[bound_name] = item.name if item.asname else item.name.split(".")[0]

            elif isinstance(node, ast.ImportFrom) and node.module:
                for item in node.names:
                    if item.name == "*":
                        continue
                    bound_name = item.asname or item.name
                    aliases[bound_name] = f"{node.module}.{item.name}"

        def resolve_name(node):
            if isinstance(node, ast.Name):
                return aliases.get(node.id, node.id)

            if isinstance(node, ast.Attribute):
                base = resolve_name(node.value)
                return f"{base}.{node.attr}" if base else node.attr

            return ""

        dynamic_names = {
            "eval",
            "builtins.eval",
            "exec",
            "builtins.exec",
        }

        subprocess_calls = {
            "subprocess.run",
            "subprocess.call",
            "subprocess.Popen",
            "subprocess.check_output",
        }

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue

            name = resolve_name(node.func)

            if name in dynamic_names:
                self._issue(
                    issues,
                    "warning",
                    filename,
                    node.lineno,
                    "DYNAMIC_EXECUTION",
                    f"Use of {name}() can execute dynamically supplied code.",
                    "Avoid dynamic execution or strictly validate the input.",
                )

            elif name == "os.system":
                self._issue(
                    issues,
                    "warning",
                    filename,
                    node.lineno,
                    "OS_SYSTEM",
                    "os.system() executes a system command.",
                    "Prefer subprocess with explicit arguments and no shell.",
                )

            elif name in {"pickle.load", "pickle.loads"}:
                self._issue(
                    issues,
                    "warning",
                    filename,
                    node.lineno,
                    "UNSAFE_PICKLE",
                    "Untrusted pickle data can execute arbitrary code.",
                    "Only load trusted pickle files; consider JSON for data.",
                )

            elif name == "yaml.load":
                self._issue(
                    issues,
                    "warning",
                    filename,
                    node.lineno,
                    "UNSAFE_YAML",
                    "yaml.load() may be unsafe with untrusted input.",
                    "Use yaml.safe_load() for untrusted YAML.",
                )

            if name in subprocess_calls:
                for keyword in node.keywords:
                    if (
                        keyword.arg == "shell"
                        and isinstance(keyword.value, ast.Constant)
                        and keyword.value.value is True
                    ):
                        self._issue(
                            issues,
                            "warning",
                            filename,
                            node.lineno,
                            "SHELL_TRUE",
                            "Subprocess is called with shell=True.",
                            "Use shell=False and pass arguments as a list.",
                        )

    def _check_imports(self, tree, filename, issues, project_root=None):
        project_root = Path(project_root or self.project_root)

        if _is_link(project_root):
            project_root = self.project_root

        project_root = project_root.resolve()
        local_roots = set()

        try:
            for path in project_root.iterdir():
                if _is_link(path):
                    continue

                if path.is_file() and path.suffix == ".py":
                    local_roots.add(path.stem)
                elif path.is_dir():
                    local_roots.add(path.name)
        except OSError:
            pass

        for node in ast.walk(tree):
            modules = []

            if isinstance(node, ast.Import):
                modules = [(item.name.split(".")[0], node.lineno) for item in node.names]

            elif isinstance(node, ast.ImportFrom) and node.module:
                modules = [(node.module.split(".")[0], node.lineno)]

            for module, line in modules:
                stdlib = getattr(sys, "stdlib_module_names", set())
                if module in stdlib or module in local_roots:
                    continue

                try:
                    found = importlib.util.find_spec(module)
                except (ImportError, ValueError, ModuleNotFoundError):
                    found = None

                if found is None:
                    self._issue(
                        issues,
                        "warning",
                        filename,
                        line,
                        "IMPORT_NOT_FOUND",
                        f"Module '{module}' was not found in this Python environment.",
                        "Check requirements.txt or install the missing dependency.",
                    )

    def _check_source_lines(self, source, filename, issues):
        for number, line in enumerate(source.splitlines(), start=1):
            if len(line) > 120:
                self._issue(
                    issues,
                    "info",
                    filename,
                    number,
                    "LONG_LINE",
                    f"Line contains {len(line)} characters.",
                    "Consider splitting the line for readability.",
                )

            if "TODO" in line or "FIXME" in line:
                self._issue(
                    issues,
                    "info",
                    filename,
                    number,
                    "TODO_MARKER",
                    "Unfinished TODO/FIXME marker found.",
                    "Review whether this task still needs implementation.",
                )

            match = SECRET_PATTERN.search(line)
            if match:
                value = match.group(2).lower()
                if value not in PLACEHOLDERS and not value.startswith("your_"):
                    self._issue(
                        issues,
                        "warning",
                        filename,
                        number,
                        "POSSIBLE_SECRET",
                        f"Possible hardcoded secret in '{match.group(1)}'.",
                        "Move secrets to environment variables and rotate exposed credentials.",
                    )

    def validate_file(self, file_path):
        path = Path(file_path).resolve()
        issues = []

        try:
            path.relative_to(self.project_root)
        except ValueError:
            return [
                {
                    "severity": "error",
                    "file": str(path),
                    "line": 0,
                    "code": "OUTSIDE_PROJECT",
                    "message": "File is outside the project directory.",
                    "recommendation": "Select a file inside the project.",
                }
            ]

        try:
            source = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as error:
            return [
                {
                    "severity": "error",
                    "file": str(path),
                    "line": 0,
                    "code": "READ_ERROR",
                    "message": str(error),
                    "recommendation": "Check file encoding and permissions.",
                }
            ]

        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError as error:
            return [
                {
                    "severity": "error",
                    "file": str(path),
                    "line": error.lineno or 0,
                    "code": "SYNTAX_ERROR",
                    "message": error.msg,
                    "recommendation": "Fix the Python syntax at the reported line.",
                }
            ]

        self._check_unused_imports(tree, source, path.name, issues)
        self._check_ast_security(tree, path.name, issues)
        relative_path = path.relative_to(self.project_root)
        candidate_root = (
            self.project_root / relative_path.parts[0] if len(relative_path.parts) >= 2 else self.project_root
        )
        local_project_root = (
            candidate_root if (candidate_root.is_dir() and not _is_link(candidate_root)) else self.project_root
        )

        self._check_imports(tree, path.name, issues, project_root=local_project_root)
        self._check_source_lines(source, path.name, issues)

        return issues

    def _iter_python_files_safe(self, root):
        """Walk Python files without following symlinks or junctions."""
        pending = [Path(root)]

        while pending:
            directory = pending.pop()

            if _is_link(directory):
                continue

            try:
                entries = list(directory.iterdir())
            except OSError:
                continue

            for entry in entries:
                try:
                    if _is_link(entry):
                        continue

                    if entry.is_dir():
                        if entry.name not in SKIP_DIRS:
                            pending.append(entry)
                    elif entry.is_file() and entry.suffix == ".py":
                        yield entry
                except OSError:
                    continue

    def validate_project(self, project_name=None):
        candidate = self.project_root / project_name if project_name else self.project_root

        if _is_link(candidate):
            raise ValueError("Project root cannot be a symlink or junction.")

        root = candidate.resolve()

        try:
            root.relative_to(self.project_root)
        except ValueError:
            raise ValueError("Project path is outside workspace.")

        if not root.is_dir():
            raise FileNotFoundError(f"Project not found: {root}")

        files = list(self._iter_python_files_safe(root))

        issues = []
        for path in sorted(files):
            issues.extend(self.validate_file(path))

        errors = sum(item["severity"] == "error" for item in issues)
        warnings = sum(item["severity"] == "warning" for item in issues)
        info = sum(item["severity"] == "info" for item in issues)

        return {
            "success": errors == 0,
            "project": root.name,
            "path": str(root),
            "checked_files": len(files),
            "errors": errors,
            "warnings": warnings,
            "info": info,
            "issues": issues,
        }

    def save_report(self, result, output_path=None):
        destination = Path(output_path or (Path(result["path"]) / "code_quality_report.txt"))

        lines = [
            "BLACK AI CODE VALIDATOR",
            "=" * 60,
            f"Project: {result['project']}",
            f"Path: {result['path']}",
            f"Checked files: {result['checked_files']}",
            f"Errors: {result['errors']}",
            f"Warnings: {result['warnings']}",
            f"Info: {result['info']}",
            "",
            "ISSUES",
            "-" * 60,
        ]

        if not result["issues"]:
            lines.append("No issues found.")

        for item in result["issues"]:
            lines.extend(
                [
                    f"[{item['severity'].upper()}] " f"{item['file']}:{item['line']} — {item['code']}",
                    f"  {item['message']}",
                    f"  Recommendation: {item['recommendation']}",
                    "",
                ]
            )

        _atomic_write_text(destination, "\n".join(lines))
        return str(destination)


def _atomic_write_text(path, text):
    """Atomically write text to path via temp file + os.replace."""
    import os
    import tempfile

    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=str(path.parent),
            prefix="." + path.name + ".",
            suffix=".tmp",
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(text)
            temporary.flush()
            os.fsync(temporary.fileno())

        os.replace(temporary_path, path)
        temporary_path = None
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass
