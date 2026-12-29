import ast
import re
from pathlib import Path
import sys

from sandbox_manifest import validate_project_package


class ProjectBuilder:
    def __init__(self, workspace_root=None):
        base = (
            Path(sys.executable).resolve().parent
            if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parents[2]
        )
        workspace_candidate = Path(
            workspace_root or base / "projects"
        )

        if (
            workspace_candidate.is_symlink()
            or workspace_candidate.is_junction()
        ):
            raise ValueError(
                "Workspace root cannot be a symlink or junction"
            )

        self.workspace_root = workspace_candidate.resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)

    def _validate_name(self, name):
        if not isinstance(name, str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", name
        ):
            raise ValueError(
                "Project name must contain only English letters, "
                "numbers, _ and -"
            )

    def _iter_project_python_files(self, root):
        """Yield Python files without entering symlinks or Windows junctions."""
        pending = [Path(root)]

        while pending:
            directory = pending.pop()

            if directory.is_symlink() or directory.is_junction():
                continue

            try:
                entries = list(directory.iterdir())
            except OSError:
                continue

            for entry in entries:
                try:
                    if entry.is_symlink() or entry.is_junction():
                        continue

                    if entry.is_dir():
                        pending.append(entry)
                    elif entry.is_file() and entry.suffix.lower() == ".py":
                        yield entry
                except OSError:
                    continue

    def create_project(self, name, files):
        self._validate_name(name)

        validated_package = validate_project_package({
            "project_name": name,
            "files": files,
        })
        name = validated_package["project_name"]
        files = validated_package["files"]

        root = (self.workspace_root / name).resolve()

        if root.parent != self.workspace_root:
            raise ValueError("Invalid project path")

        if root.exists():
            raise FileExistsError(
                f"Project already exists: {root}"
            )

        prepared = []
        seen_paths = set()

        for relative_name, content in files.items():
            if not isinstance(relative_name, str) or not relative_name:
                raise ValueError("File name must be a non-empty string")

            relative = Path(relative_name)

            if (
                relative.is_absolute()
                or relative.drive
                or ".." in relative.parts
            ):
                raise ValueError(
                    f"Unsafe file path: {relative_name}"
                )

            if not relative.parts or relative.name in ("", ".", ".."):
                raise ValueError("Invalid file name")

            if not isinstance(content, str):
                raise TypeError(
                    f"File content must be text: {relative_name}"
                )

            normalized_key = relative.as_posix().casefold()

            if normalized_key in seen_paths:
                raise ValueError(
                    f"Duplicate file path (case-insensitive): {relative_name}"
                )

            for existing_key in seen_paths:
                if (
                    normalized_key.startswith(existing_key + "/")
                    or existing_key.startswith(normalized_key + "/")
                ):
                    raise ValueError(
                        f"File path conflicts with another file path: "
                        f"{relative_name}"
                    )

            seen_paths.add(normalized_key)

            destination = (root / relative).resolve()

            if destination != root and root not in destination.parents:
                raise ValueError("File escapes project directory")

            prepared.append((destination, content))

        root.mkdir(parents=True, exist_ok=False)

        try:
            for destination, content in prepared:
                destination.parent.mkdir(
                    parents=True, exist_ok=True
                )
                destination.write_bytes(
                    content.encode("utf-8")
                )
        except Exception:
            import shutil
            shutil.rmtree(root, ignore_errors=True)
            raise

        return {
            "success": True,
            "project": name,
            "path": str(root),
            "files": [str(path.relative_to(root)) for path, _ in prepared]
        }

    def validate_project(self, name):
        self._validate_name(name)

        project_path = self.workspace_root / name

        if project_path.is_symlink() or project_path.is_junction():
            raise FileNotFoundError("Project root cannot be a symlink or junction")

        root = project_path.resolve()

        if root.parent != self.workspace_root or not root.is_dir():
            raise FileNotFoundError("Project not found")

        python_files = list(self._iter_project_python_files(root))
        errors = []
        checked = 0

        for file_path in python_files:
            checked += 1

            try:
                source = file_path.read_text(encoding="utf-8-sig")
                ast.parse(source, filename=str(file_path))
            except (SyntaxError, UnicodeError) as error:
                errors.append({
                    "file": str(file_path.relative_to(root)),
                    "error": str(error)
                })

        return {
            "success": len(errors) == 0,
            "project": name,
            "checked_files": checked,
            "errors": errors
        }

    def save_report(self, name, result):
        self._validate_name(name)

        project_path = self.workspace_root / name

        if project_path.is_symlink() or project_path.is_junction():
            raise FileNotFoundError("Project root cannot be a symlink or junction")

        root = project_path.resolve()

        if root.parent != self.workspace_root or not root.is_dir():
            raise FileNotFoundError("Project not found")

        report = root / "validation_report.txt"

        lines = [
            "BLACK AI DEV TEAM ? VALIDATION REPORT",
            f"Project: {name}",
            f"Checked Python files: {result['checked_files']}",
            f"Status: {'SUCCESS' if result['success'] else 'FAILED'}",
            "",
        ]

        for error in result["errors"]:
            lines.append(f"FILE: {error['file']}")
            lines.append(f"ERROR: {error['error']}")
            lines.append("")

        # Write a new file in the project directory, then replace the
        # directory entry. This avoids writing through an existing
        # symlink or hard link at validation_report.txt.
        import os
        import tempfile

        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="",
                dir=str(root),
                prefix=".validation_report_",
                suffix=".tmp",
                delete=False,
            ) as temporary:
                temporary_path = Path(temporary.name)
                temporary.write("\n".join(lines))
                temporary.flush()
                os.fsync(temporary.fileno())

            os.replace(temporary_path, report)
            temporary_path = None
        finally:
            if temporary_path is not None:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    pass

        return str(report)
