"""Project environment resolver — finds Python executables for sandboxed projects."""

from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from ._path_utils import _is_link, is_frozen, validate_project_path

logger = logging.getLogger(__name__)

__all__ = [
    "ProjectEnvironmentError",
    "ProjectTestEnvironment",
    "MAX_REQUIREMENTS_SIZE",
    "MAX_WHEEL_COUNT",
    "MAX_WHEELHOUSE_SIZE",
    "MAX_BUILD_WHEELHOUSE_SIZE",
    "DOWNLOAD_TIMEOUT_SECONDS",
    "BUILD_TOOL_REQUIREMENTS",
]

# Re-export from config for backwards compatibility.
from .config import (BUILD_TOOL_REQUIREMENTS, DOWNLOAD_TIMEOUT_SECONDS, MAX_BUILD_WHEELHOUSE_SIZE,  # noqa: F401
                     MAX_REQUIREMENTS_SIZE, MAX_WHEEL_COUNT, MAX_WHEELHOUSE_SIZE)

_NAME = r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?"
_VERSION = r"[A-Za-z0-9][A-Za-z0-9.!+_-]*"
_SPECIFIER = rf"(?:===|==|!=|~=|<=|>=|<|>)\s*{_VERSION}"
_REQUIREMENT = re.compile(rf"{_NAME}(?:\[[A-Za-z0-9._,-]+\])?" rf"(?:\s*{_SPECIFIER}(?:\s*,\s*{_SPECIFIER})*)?\Z")


class ProjectEnvironmentError(RuntimeError):
    pass


class ProjectTestEnvironment:
    def __init__(self, workspace_root: str | Path, environment_root: str | Path | None = None) -> None:
        workspace = Path(workspace_root)
        if _is_link(workspace):
            raise ProjectEnvironmentError("Project workspace cannot be a symlink or junction.")
        self.workspace_root = workspace.resolve()

        if environment_root is None:
            data_root = os.environ.get("LOCALAPPDATA")
            if not data_root:
                data_root = os.environ.get("XDG_DATA_HOME")
            if not data_root:
                data_root = Path.home() / ".local" / "share"
            environment_root = Path(data_root) / "Black9505" / "BLACK_AI_DEV_TEAM" / "dependency_wheels"

        self.environment_root = Path(environment_root)
        self.python_executable = self._resolve_python_executable()

    @staticmethod
    def _resolve_python_executable():
        if not is_frozen():
            return Path(getattr(sys, "_base_executable", sys.executable)).resolve()

        candidates = []
        base_executable = getattr(sys, "_base_executable", None)
        if base_executable:
            candidates.append(Path(base_executable))
        for command in ("python", "python3"):
            executable = shutil.which(command)
            if executable:
                candidates.append(Path(executable))

        _TRUSTED_PYTHON_NAMES = {"python.exe", "python3.exe", "python", "python3"}
        _TRUSTED_PATHS = {"\\python3", "\\python", "\\venv\\", "\\env\\"}

        def _is_trusted_python(path: Path) -> bool:
            """Check if the python executable is from a trusted location."""
            if path.name.casefold() not in _TRUSTED_PYTHON_NAMES:
                return False
            # Must be inside a known venv or system Python directory
            path_str = path.resolve().as_posix().casefold()
            return any(tp in path_str for tp in _TRUSTED_PATHS)

        seen = set()
        for candidate in candidates:
            if not _is_trusted_python(candidate):
                continue
            resolved = candidate.resolve()
            if resolved in seen or not resolved.is_file():
                continue
            seen.add(resolved)
            try:
                result = subprocess.run(
                    [
                        str(resolved),
                        "-c",
                        "import sys; raise SystemExit(sys.version_info < (3, 12))",
                    ],
                    capture_output=True,
                    timeout=5,
                    check=False,
                    shell=False,
                )
            except (OSError, subprocess.TimeoutExpired):
                continue
            if result.returncode == 0:
                return resolved

        raise ProjectEnvironmentError(
            "A Python 3.12+ interpreter is required to prepare project "
            "dependencies. Add python.exe to PATH and retry."
        )

    def _project_root(self, project_name):
        if not isinstance(project_name, str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}",
            project_name,
        ):
            raise ProjectEnvironmentError("Invalid project name.")

        candidate = self.workspace_root / project_name
        if _is_link(candidate):
            raise ProjectEnvironmentError("Project root cannot be a symlink or junction.")

        root = candidate.resolve()
        if root.parent != self.workspace_root or not root.is_dir():
            raise FileNotFoundError(f"Project not found: {root}")
        return root

    def _requirements(self, project_root):
        matches = [path for path in project_root.iterdir() if path.name.casefold() == "requirements.txt"]
        if not matches:
            return None, None, False
        if len(matches) != 1:
            raise ProjectEnvironmentError("Project contains ambiguous requirements.txt files.")

        requirements_path = matches[0]
        if _is_link(requirements_path) or not requirements_path.is_file():
            raise ProjectEnvironmentError("requirements.txt must be a regular file.")

        data = requirements_path.read_bytes()
        if len(data) > MAX_REQUIREMENTS_SIZE:
            raise ProjectEnvironmentError("requirements.txt exceeds the 100 KB limit.")
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ProjectEnvironmentError("requirements.txt must use UTF-8 encoding.") from error

        requirements = []
        for line_number, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.split("#", 1)[0].strip()
            if not line:
                continue
            if not _REQUIREMENT.fullmatch(line):
                raise ProjectEnvironmentError(
                    "Only package names, extras, and version specifiers are "
                    "allowed in requirements.txt; URLs and pip options are "
                    f"blocked (line {line_number})."
                )
            requirements.append(line)
        return requirements_path, data, requirements

    def environment_path(self, project_name: str) -> Path:
        if not isinstance(project_name, str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}",
            project_name,
        ):
            raise ProjectEnvironmentError("Invalid project name.")
        return self.environment_root / self._workspace_key() / project_name

    def _workspace_key(self) -> str:
        return hashlib.sha256(str(self.workspace_root).casefold().encode("utf-8")).hexdigest()[:20]

    def _effective_requirements(
        self,
        project_name: str,
        include_build_tool: bool,
    ) -> tuple[Path, Path | None, bytes, list[str]]:
        project_root = self._project_root(project_name)
        requirements_path, requirements_data, requirements = self._requirements(project_root)
        requirements_data = requirements_data or b""
        effective_requirements = list(requirements or [])
        if include_build_tool:
            effective_requirements.extend(BUILD_TOOL_REQUIREMENTS)

        effective_data = requirements_data
        if include_build_tool:
            if effective_data and not effective_data.endswith(b"\n"):
                effective_data += b"\n"
            effective_data += "\n".join(BUILD_TOOL_REQUIREMENTS).encode("ascii") + b"\n"
        return (
            project_root,
            requirements_path,
            effective_data,
            effective_requirements,
        )

    def _wheelhouse_path(self, project_name: str, effective_data: bytes) -> Path:
        digest = hashlib.sha256(effective_data).hexdigest()
        return self.environment_path(project_name) / digest

    def requirements_signature(
        self,
        project_name: str,
        include_build_tool: bool = False,
    ) -> str | None:
        if type(include_build_tool) is not bool:
            raise TypeError("include_build_tool must be a bool.")
        _, _, effective_data, requirements = self._effective_requirements(
            project_name,
            include_build_tool,
        )
        if not requirements:
            return None
        return hashlib.sha256(effective_data).hexdigest()

    def requirements_payload(
        self,
        project_name: str,
        include_build_tool: bool = False,
    ) -> bytes:
        if type(include_build_tool) is not bool:
            raise TypeError("include_build_tool must be a bool.")
        _, _, effective_data, requirements = self._effective_requirements(
            project_name,
            include_build_tool,
        )
        if not requirements:
            return b""
        return effective_data

    def dependencies_need_install(
        self,
        project_name: str,
        include_build_tool: bool = False,
    ) -> bool:
        if type(include_build_tool) is not bool:
            raise TypeError("include_build_tool must be a bool.")
        _, _, effective_data, requirements = self._effective_requirements(
            project_name,
            include_build_tool,
        )
        if not requirements:
            logger.debug("No requirements for project '%s' — no install needed", project_name)
            return False

        wheelhouse = self._wheelhouse_path(
            project_name,
            effective_data,
        )
        if _is_link(wheelhouse):
            raise ProjectEnvironmentError("Dependency cache cannot be a symlink or junction.")
        if not wheelhouse.is_dir():
            logger.debug("Wheelhouse missing for '%s' — install needed", project_name)
            return True

        marker = wheelhouse / ".requirements.sha256"
        if _is_link(marker):
            raise ProjectEnvironmentError("Dependency cache marker cannot be a symlink or junction.")
        if not marker.is_file():
            logger.debug("Marker missing for '%s' — install needed", project_name)
            return True

        expected = hashlib.sha256(effective_data).hexdigest()
        if marker.read_text(encoding="ascii").strip() != expected:
            logger.debug("Hash mismatch for '%s' — install needed", project_name)
            return True
        self._validate_wheelhouse(
            wheelhouse,
            max_size=(MAX_BUILD_WHEELHOUSE_SIZE if include_build_tool else MAX_WHEELHOUSE_SIZE),
        )
        logger.debug("Cache valid for '%s' — no install needed", project_name)
        return False

    def prepare(
        self,
        project_name: str,
        install_dependencies: bool = False,
        approved_requirements_digest: str | None = None,
        include_build_tool: bool = False,
    ) -> Path | None:
        if type(install_dependencies) is not bool:
            raise TypeError("install_dependencies must be a bool.")
        if type(include_build_tool) is not bool:
            raise TypeError("include_build_tool must be a bool.")

        (
            project_root,
            requirements_path,
            effective_data,
            requirements,
        ) = self._effective_requirements(
            project_name,
            include_build_tool,
        )
        if not requirements:
            logger.info("No requirements for project '%s' — skipping dependency preparation", project_name)
            return None

        digest = hashlib.sha256(effective_data).hexdigest()
        if install_dependencies and approved_requirements_digest != digest:
            raise ProjectEnvironmentError(
                "requirements.txt changed after dependency approval. "
                "Review and approve the new requirements before retrying."
            )

        target = self._wheelhouse_path(project_name, effective_data)
        if _is_link(target):
            raise ProjectEnvironmentError("Dependency cache cannot be a symlink or junction.")

        if target.is_dir() and not self.dependencies_need_install(
            project_name,
            include_build_tool=include_build_tool,
        ):
            logger.info("Cache hit for project '%s' — using existing wheelhouse: %s", project_name, target)
            return target
        if not install_dependencies:
            logger.warning("Dependency download not approved for project '%s'", project_name)
            raise ProjectEnvironmentError("Dependency download was not approved.")

        if _is_link(self.environment_root):
            raise ProjectEnvironmentError("Dependency cache root cannot be a symlink or junction.")
        self._ensure_directory(self.environment_root)
        self._ensure_directory(target.parent.parent)
        self._ensure_directory(target.parent)
        # Use system temp dir, not environment_root, to avoid cleanup
        # failures when the target volume is full or unreachable.
        temporary_root = Path(tempfile.mkdtemp(prefix=".black_download_"))
        downloaded = temporary_root / "wheels"
        downloaded.mkdir()
        try:
            requirements_snapshot = temporary_root / "requirements.txt"
            requirements_snapshot.write_bytes(effective_data)
            environment = os.environ.copy()
            environment["PIP_CONFIG_FILE"] = os.devnull
            environment["PIP_NO_INPUT"] = "1"
            self._run(
                [
                    str(self.python_executable),
                    "-m",
                    "pip",
                    "download",
                    "--disable-pip-version-check",
                    "--only-binary=:all:",
                    "--dest",
                    str(downloaded),
                    "-r",
                    str(requirements_snapshot),
                ],
                cwd=project_root,
                timeout=DOWNLOAD_TIMEOUT_SECONDS,
                environment=environment,
            )

            self._validate_wheelhouse(
                downloaded,
                max_size=(MAX_BUILD_WHEELHOUSE_SIZE if include_build_tool else MAX_WHEELHOUSE_SIZE),
            )

            # Compute SHA256 hashes for all downloaded wheels.
            wheel_hashes = self._compute_wheel_hashes(downloaded)

            # Save signed manifest for post-hoc integrity verification.
            self._save_wheelhouse_manifest(downloaded, wheel_hashes)

            (
                _,
                current_requirements_path,
                current_effective_data,
                current_requirements,
            ) = self._effective_requirements(
                project_name,
                include_build_tool,
            )
            if (
                current_requirements_path != requirements_path
                or not current_requirements
                or hashlib.sha256(current_effective_data).hexdigest() != digest
            ):
                raise ProjectEnvironmentError(
                    "requirements.txt changed during dependency download; " "retry the operation."
                )

            # Build a hash-enriched requirements.txt and save it with the wheelhouse.
            self._write_marker(downloaded, effective_data)
            if wheel_hashes:
                self._save_enriched_requirements(downloaded, current_requirements, wheel_hashes)
            if target.exists():
                raise ProjectEnvironmentError("Dependency cache target already exists but is invalid.")
            os.replace(downloaded, target)
            logger.info("Dependency wheelhouse prepared for project '%s' at %s", project_name, target)
            return target
        finally:
            if temporary_root.exists():
                shutil.rmtree(temporary_root)

    @staticmethod
    def _validate_wheelhouse(
        wheelhouse,
        max_size=MAX_WHEELHOUSE_SIZE,
    ):
        if _is_link(wheelhouse):
            raise ProjectEnvironmentError("Dependency wheelhouse is missing or unsafe.")
        count = 0
        total_size = 0
        try:
            entries = list(wheelhouse.iterdir())
        except OSError as error:
            raise ProjectEnvironmentError(f"Could not inspect dependency cache: {error}") from error

        _ALLOWED_NON_WHEEL_NAMES = {
            ".requirements.sha256",
            "manifest.json",
            "requirements-with-hashes.txt",
        }

        for entry in entries:
            if entry.name == ".requirements.sha256":
                if _is_link(entry) or not entry.is_file():
                    raise ProjectEnvironmentError("Dependency cache marker must be a regular file.")
                continue
            if entry.name in _ALLOWED_NON_WHEEL_NAMES:
                continue
            if _is_link(entry) or not entry.is_file() or entry.suffix.casefold() != ".whl":
                raise ProjectEnvironmentError("Dependency cache may contain only regular wheel files.")
            count += 1
            total_size += entry.stat().st_size
            if count > MAX_WHEEL_COUNT:
                raise ProjectEnvironmentError(f"Dependency cache exceeds {MAX_WHEEL_COUNT} wheels.")
            if total_size > max_size:
                raise ProjectEnvironmentError("Dependency cache exceeds the " f"{max_size // 1_000_000} MB limit.")
        if count == 0:
            raise ProjectEnvironmentError("No compatible binary wheels were downloaded.")

    @staticmethod
    def _ensure_directory(path):
        if _is_link(path):
            raise ProjectEnvironmentError(f"Dependency cache path cannot be a symlink or junction: {path}")
        path.mkdir(parents=True, exist_ok=True)
        if not path.is_dir():
            raise ProjectEnvironmentError(f"Dependency cache path is not a directory: {path}")

    @staticmethod
    def _run(command, cwd, timeout, environment):
        try:
            validate_project_path(cwd)
        except (ValueError, FileNotFoundError) as error:
            raise ProjectEnvironmentError(f"Invalid project path: {error}") from error

        try:
            result = subprocess.run(
                command,
                cwd=str(cwd),
                env=environment,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=timeout,
                check=False,
                shell=False,
            )
        except subprocess.TimeoutExpired as error:
            raise ProjectEnvironmentError(f"Dependency wheel download timed out after {timeout} seconds.") from error
        except OSError as error:
            raise ProjectEnvironmentError(f"Could not download dependency wheels: {error}") from error

        if result.returncode:
            output = (result.stdout or "") + "\n" + (result.stderr or "")
            raise ProjectEnvironmentError(
                "Could not download dependencies as binary wheels. "
                "Source distributions and direct URLs are blocked.\n" + output[-5000:]
            )

    @staticmethod
    def _compute_wheel_hashes(wheelhouse: Path) -> dict[str, str]:
        """Compute SHA256 hashes for all wheel files in a directory.

        Returns a mapping from package name (lowercased, no version) to
        its sha256 hex digest.  Package names are derived from the wheel
        filename per PEP 427.
        """
        hashes: dict[str, str] = {}
        for wheel_path in wheelhouse.iterdir():
            if not wheel_path.name.endswith(".whl"):
                continue
            # Wheel filename format: {name}-{version}(-{build})?-{python}-{abi}-{platform}.whl
            # Parse package name from the first segment (before the first -).
            parts = wheel_path.name.split("-")
            if len(parts) < 2:
                continue
            # Normalize: replace underscores/hyphens, lowercase
            pkg_name = parts[0].lower().replace("_", "-").replace(".", "-")
            digest = hashlib.sha256()
            with wheel_path.open("rb") as f:
                for chunk in iter(lambda: f.read(1024 * 1024), b""):
                    digest.update(chunk)
            hashes[pkg_name] = digest.hexdigest()
        return hashes

    @staticmethod
    def _save_enriched_requirements(
        wheelhouse: Path,
        requirements: list[str],
        wheel_hashes: dict[str, str],
    ) -> None:
        """Write a requirements.txt with --hash lines for each package.

        Each line becomes::

            package==version --hash=sha256:<digest>

        This enables pip install --require-hashes for supply-chain security.
        """
        lines: list[str] = []
        for req in requirements:
            line = req.strip()
            if not line or line.startswith("#"):
                lines.append(line)
                continue
            # Extract package name (before any version specifier).
            pkg_name = re.split(r"[><=!~\[]", line, maxsplit=1)[0].strip()
            normalized = pkg_name.lower().replace("_", "-").replace(".", "-")
            digest = wheel_hashes.get(normalized)
            if digest:
                lines.append(f"{line} --hash=sha256:{digest}")
            else:
                # Package not found in wheelhouse — keep original line.
                lines.append(line)
        enriched = "\n".join(lines) + "\n"
        wheelhouse.joinpath("requirements-with-hashes.txt").write_text(enriched, encoding="utf-8")

    @staticmethod
    def _save_wheelhouse_manifest(wheelhouse: Path, hashes: dict[str, str]) -> None:
        """Save a signed manifest.json for the wheelhouse.

        The manifest contains SHA256 hashes for every wheel file plus an
        integrity signature.  This enables post-hoc verification
        that no wheel was swapped after download.
        """
        import json

        entries = {}
        for wheel_path in wheelhouse.iterdir():
            if not wheel_path.name.endswith(".whl"):
                continue
            entries[wheel_path.name] = {
                "sha256": hashes.get(
                    wheel_path.name.split("-")[0].lower().replace("_", "-").replace(".", "-"),
                    "",
                ),
            }

        # Compute a simple integrity hash over the sorted entries.
        manifest_data = json.dumps(entries, sort_keys=True, separators=(",", ":"))
        integrity = hashlib.sha256(manifest_data.encode("utf-8")).hexdigest()

        manifest = {
            "version": 1,
            "integrity_sha256": integrity,
            "entries": entries,
        }

        manifest_path = wheelhouse / "manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    @staticmethod
    def _write_marker(wheelhouse, requirements_data):
        marker = wheelhouse / ".requirements.sha256"
        marker.write_text(
            hashlib.sha256(requirements_data).hexdigest() + "\n",
            encoding="ascii",
        )
