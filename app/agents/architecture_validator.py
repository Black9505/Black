import ast
import logging
from pathlib import PurePosixPath

logger = logging.getLogger(__name__)


class ArchitectureValidationError(ValueError):
    """Raised when a generated project violates its architecture contract."""


class ArchitectureValidator:
    """Validates generated project files against an architecture contract."""

    MAX_FILES = 40
    MAX_FILE_SIZE = 100_000
    MAX_TOTAL_SIZE = 1_000_000

    def _validate_local_imports(self, normalized):
        """Check imports that resolve to modules inside the generated project."""
        errors = []
        modules = {}
        packages = set()
        symbols = {}

        for file_path, content in normalized.items():
            if not file_path.endswith(".py"):
                continue

            parts = file_path[:-3].split("/")

            if parts[-1] == "__init__":
                module_parts = parts[:-1]
            else:
                module_parts = parts

            if not module_parts:
                continue

            module_name = ".".join(module_parts)
            modules[module_name] = file_path

            for index in range(1, len(module_parts)):
                packages.add(".".join(module_parts[:index]))

            if file_path.endswith("/__init__.py"):
                packages.add(module_name)

            try:
                tree = ast.parse(content, filename=file_path)
            except SyntaxError as exc:
                logger.warning("Syntax error in %s: %s", file_path, exc)
                continue

            available = set()

            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                     ast.ClassDef)):
                    available.add(node.name)

                elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                    targets = (
                        node.targets if isinstance(node, ast.Assign)
                        else [node.target]
                    )

                    for target in targets:
                        for child in ast.walk(target):
                            if isinstance(child, ast.Name):
                                available.add(child.id)

                elif isinstance(node, (ast.Import, ast.ImportFrom)):
                    for alias in node.names:
                        available.add(alias.asname or alias.name.split(".")[0])

            symbols[module_name] = available

        local_roots = {
            module.split(".")[0]
            for module in modules
        } | {
            package.split(".")[0]
            for package in packages
        }

        for file_path, content in normalized.items():
            if not file_path.endswith(".py"):
                continue

            try:
                tree = ast.parse(content, filename=file_path)
            except SyntaxError as exc:
                logger.warning("Syntax error in %s: %s", file_path, exc)
                continue

            file_parts = file_path[:-3].split("/")
            current_package = file_parts[:-1]

            for node in ast.walk(tree):

                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imported = alias.name.casefold()
                        root = imported.split(".")[0]

                        if root not in local_roots:
                            continue

                        if imported not in modules and imported not in packages:
                            errors.append(
                                f"{file_path}: local module "
                                f"'{alias.name}' does not exist."
                            )

                elif isinstance(node, ast.ImportFrom):
                    if node.level:
                        remove_count = node.level - 1

                        if node.level > len(current_package):
                            errors.append(
                                f"{file_path}: invalid relative import "
                                f"'{node.module or ''}'."
                            )
                            continue

                        base_parts = current_package[:len(current_package) - remove_count]

                        if node.module:
                            base_parts.extend(node.module.casefold().split("."))

                        base_module = ".".join(base_parts)
                    else:
                        base_module = (node.module or "").casefold()

                    if not base_module:
                        continue

                    root = base_module.split(".")[0]

                    if root not in local_roots:
                        continue

                    if base_module not in modules and base_module not in packages:
                        errors.append(
                            f"{file_path}: local module "
                            f"'{base_module}' does not exist."
                        )
                        continue

                    for alias in node.names:
                        if alias.name == "*":
                            continue

                        child_module = base_module + "." + alias.name.casefold()

                        if child_module in modules or child_module in packages:
                            continue

                        available = symbols.get(base_module, set())

                        # A package may re-export symbols from __init__.py.
                        if alias.name in available:
                            continue

                        if base_module in packages:
                            errors.append(
                                f"{file_path}: '{alias.name}' is not a "
                                f"module or exported symbol inside "
                                f"package '{base_module}'."
                            )
                            continue

                        if alias.name not in available:
                            errors.append(
                                f"{file_path}: symbol '{alias.name}' "
                                f"does not exist in module '{base_module}'."
                            )

        return errors

    def validate(self, files, contract=None):
        if not isinstance(files, dict) or not files:
            raise ArchitectureValidationError(
                "Project files must be a non-empty dictionary."
            )

        if contract is None:
            contract = {}
        elif not isinstance(contract, dict):
            raise ArchitectureValidationError(
                "Architecture contract must be a dictionary."
            )

        errors = []
        normalized = {}
        total_size = 0

        if len(files) > self.MAX_FILES:
            errors.append("Too many files.")

        for raw_path, content in files.items():
            if not isinstance(raw_path, str) or not raw_path:
                errors.append("Invalid empty file path.")
                continue

            if not isinstance(content, str):
                errors.append(f"{raw_path}: content must be text.")
                continue

            # Validate the original path before PurePosixPath normalizes it.
            if (
                "\\" in raw_path
                or ":" in raw_path
                or "\x00" in raw_path
                or any(ord(char) < 32 for char in raw_path)
            ):
                errors.append(f"{raw_path!r}: unsafe path characters.")
                continue

            raw_parts = raw_path.split("/")

            if (
                raw_path.startswith("/")
                or raw_path.endswith("/")
                or any(part in ("", ".", "..") for part in raw_parts)
            ):
                errors.append(f"{raw_path!r}: unsafe relative file path.")
                continue

            # Normalize Unicode to prevent lookalike character attacks
            # (e.g., \u2024 FULL STOP instead of ASCII dot)
            import unicodedata
            normalized_path = unicodedata.normalize("NFC", raw_path)

            path = PurePosixPath(normalized_path)

            if path.is_absolute():
                errors.append(f"{raw_path!r}: absolute paths are forbidden.")
                continue

            key = path.as_posix().casefold()

            if key in normalized:
                errors.append(f"{raw_path}: duplicate path.")
                continue

            normalized[key] = content

            size = len(content.encode("utf-8"))
            total_size += size

            if size > self.MAX_FILE_SIZE:
                errors.append(f"{raw_path}: file exceeds size limit.")

            is_package_marker = (
                raw_path == "__init__.py"
                or raw_path.endswith("/__init__.py")
            )

            if not content.strip() and not is_package_marker:
                errors.append(f"{raw_path}: empty file.")

            if raw_path.lower().endswith(".py"):
                try:
                    ast.parse(content, filename=raw_path)
                except SyntaxError as error:
                    errors.append(
                        f"{raw_path}: syntax error at line "
                        f"{error.lineno}: {error.msg}"
                    )

                stripped = content.strip()

                if stripped in ("...", "pass", "raise NotImplementedError"):
                    errors.append(
                        f"{raw_path}: file contains only a placeholder."
                    )

                if stripped.endswith(("TODO", "IMPLEMENT ME")):
                    errors.append(
                        f"{raw_path}: unfinished implementation marker."
                    )

        if total_size > self.MAX_TOTAL_SIZE:
            errors.append("Total project size exceeds limit.")

        # Reject paths where a file is also required to be a directory.
        for file_path in normalized:
            parts = file_path.split("/")
            for index in range(1, len(parts)):
                parent = "/".join(parts[:index])
                if parent in normalized:
                    errors.append(
                        f"Path conflict: '{parent}' is a file and cannot "
                        f"contain '{file_path}'."
                    )
                    break

        errors.extend(self._validate_local_imports(normalized))

        required_files = contract.get("required_files", [])

        if not isinstance(required_files, list):
            errors.append("required_files must be a list.")
            required_files = []

        for required in required_files:
            if not isinstance(required, str):
                errors.append("Invalid required file entry.")
                continue

            if required.casefold() not in normalized:
                errors.append(f"Missing required file: {required}")

        required_symbols = contract.get("required_symbols", {})

        if not isinstance(required_symbols, dict):
            errors.append("required_symbols must be a dictionary.")
            required_symbols = {}

        for file_name, symbols in required_symbols.items():
            if not isinstance(file_name, str) or not file_name:
                errors.append("required_symbols contains an invalid file name.")
                continue

            content = normalized.get(file_name.casefold())

            if content is None:
                errors.append(
                    f"Cannot check symbols: missing file {file_name}."
                )
                continue

            if not isinstance(symbols, list):
                errors.append(
                    f"{file_name}: required symbols must be a list."
                )
                continue

            if not file_name.lower().endswith(".py"):
                errors.append(
                    f"{file_name}: symbols can only be checked in Python files."
                )
                continue

            try:
                tree = ast.parse(content, filename=file_path)
            except SyntaxError as exc:
                logger.warning("Syntax error in %s: %s", file_path, exc)
                continue

            available = set()

            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                     ast.ClassDef)):
                    available.add(node.name)

            for symbol in symbols:
                if symbol not in available:
                    errors.append(
                        f"{file_name}: missing required symbol {symbol}."
                    )

        if contract.get("tests_required") is True:
            has_tests = any(
                key.startswith("tests/")
                and key.endswith(".py")
                for key in normalized
            )

            if not has_tests:
                errors.append(
                    "Tests are required, but no Python test files were found."
                )

        if errors:
            raise ArchitectureValidationError(
                "Architecture validation failed:\n- "
                + "\n- ".join(errors)
            )

        return {
            "success": True,
            "files_checked": len(normalized),
            "python_files": sum(
                key.endswith(".py") for key in normalized
            ),
            "tests_found": any(
                key.startswith("tests/") and key.endswith(".py")
                for key in normalized
            ),
            "errors": [],
        }
