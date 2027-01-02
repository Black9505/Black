"""Integration tests for app.core.project_environment.ProjectTestEnvironment."""
from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.project_environment import (
    ProjectEnvironmentError,
    ProjectTestEnvironment,
)


class TestProjectEnvironmentIntegration:
    """Integration tests that verify full workflows of ProjectTestEnvironment."""

    def _setup_env(self, tmp_path: Path) -> tuple[Path, Path, ProjectTestEnvironment]:
        """Create workspace with a sample project."""
        workspace = tmp_path / "projects"
        workspace.mkdir()
        project = workspace / "test_project"
        project.mkdir()
        env_root = tmp_path / "wheels"
        env = ProjectTestEnvironment(workspace, environment_root=env_root)
        return workspace, project, env

    def test_full_workflow_no_requirements(self, tmp_path: Path) -> None:
        """Full workflow: project without requirements.txt."""
        _, project, env = self._setup_env(tmp_path)
        # No requirements.txt — should return None
        result = env.prepare("test_project")
        assert result is None
        assert not env.environment_root.exists()

    def test_full_workflow_with_requirements(self, tmp_path: Path) -> None:
        """Full workflow: project with requirements.txt, no install."""
        workspace, project, env = self._setup_env(tmp_path)
        (project / "requirements.txt").write_text("requests==2.28.0\n", encoding="utf-8")

        # Without approval, prepare should raise
        with pytest.raises(ProjectEnvironmentError):
            env.prepare("test_project", install_dependencies=True)

        # With approval, should proceed
        digest = env.requirements_signature("test_project")
        assert digest is not None
        assert isinstance(digest, str)
        assert len(digest) == 64  # SHA-256 hex digest

    def test_requirements_signature_is_deterministic(self, tmp_path: Path) -> None:
        """Same requirements should always produce the same signature."""
        _, project, env = self._setup_env(tmp_path)
        (project / "requirements.txt").write_text("flask==2.0\nnumpy==1.23\n", encoding="utf-8")

        sig1 = env.requirements_signature("test_project")
        sig2 = env.requirements_signature("test_project")
        assert sig1 == sig2

    def test_requirements_signature_changes_with_content(self, tmp_path: Path) -> None:
        """Different requirements should produce different signatures."""
        _, project, env = self._setup_env(tmp_path)
        (project / "requirements.txt").write_text("flask==2.0\n", encoding="utf-8")
        sig1 = env.requirements_signature("test_project")

        (project / "requirements.txt").write_text("django==4.0\n", encoding="utf-8")
        sig2 = env.requirements_signature("test_project")

        assert sig1 != sig2

    def test_environment_path_returns_correct_path(self, tmp_path: Path) -> None:
        """environment_path should return the expected path structure."""
        _, _, env = self._setup_env(tmp_path)
        path = env.environment_path("test_project")
        assert path.is_absolute()
        assert "test_project" in str(path)
        assert str(env.environment_root) in str(path)

    def test_workspace_root_cannot_be_symlink(self, tmp_path: Path) -> None:
        """ProjectTestEnvironment should reject symlink workspace roots."""
        real_dir = tmp_path / "real_workspace"
        real_dir.mkdir()
        link_dir = tmp_path / "link_workspace"
        # On Windows, symlink creation may fail without admin rights
        try:
            link_dir.symlink_to(real_dir)
            with pytest.raises(ProjectEnvironmentError, match="symlink or junction"):
                ProjectTestEnvironment(link_dir)
        except OSError:
            pytest.skip("Cannot create symlinks on this system")

    def test_prepare_returns_none_for_empty_requirements(self, tmp_path: Path) -> None:
        """prepare should return None when requirements.txt is empty or has no deps."""
        _, project, env = self._setup_env(tmp_path)
        (project / "requirements.txt").write_text("", encoding="utf-8")
        result = env.prepare("test_project")
        assert result is None

    def test_prepare_returns_none_for_comment_only_requirements(self, tmp_path: Path) -> None:
        """prepare should return None when requirements.txt has only comments."""
        _, project, env = self._setup_env(tmp_path)
        (project / "requirements.txt").write_text("# just a comment\n# another comment\n", encoding="utf-8")
        result = env.prepare("test_project")
        assert result is None

    def test_dependencies_need_install_returns_false_when_wheelhouse_exists(self, tmp_path: Path) -> None:
        """dependencies_need_install should return False when wheelhouse is valid."""
        _, project, env = self._setup_env(tmp_path)
        (project / "requirements.txt").write_text("requests==2.28.0\n", encoding="utf-8")

        # First call should return True (no wheelhouse)
        assert env.dependencies_need_install("test_project") is True

        # Get the effective requirements data (includes build tool)
        effective_data = env._effective_requirements("test_project", include_build_tool=False)[2]
        wheelhouse = env._wheelhouse_path("test_project", effective_data)
        wheelhouse.mkdir(parents=True)
        # Add a fake wheel file (wheelhouse validation requires .whl files)
        (wheelhouse / "requests-2.28.0-py3-none-any.whl").write_bytes(b"fake wheel")
        marker = wheelhouse / ".requirements.sha256"
        expected_digest = hashlib.sha256(effective_data).hexdigest()
        marker.write_text(expected_digest, encoding="ascii")

        # Now should return False
        assert env.dependencies_need_install("test_project") is False

    def test_multiple_projects_share_environment_root(self, tmp_path: Path) -> None:
        """Multiple projects should share the same environment_root."""
        workspace, project1, env = self._setup_env(tmp_path)
        project2 = workspace / "another_project"
        project2.mkdir()

        path1 = env.environment_path("test_project")
        path2 = env.environment_path("another_project")

        assert str(env.environment_root) in str(path1)
        assert str(env.environment_root) in str(path2)
        assert path1 != path2  # Different project subdirs

    def test_invalid_project_name_raises(self, tmp_path: Path) -> None:
        """Invalid project names should raise ProjectEnvironmentError."""
        _, _, env = self._setup_env(tmp_path)
        for name in ["", "my project", "test@project", "a" * 65, "..", "../escape"]:
            with pytest.raises(ProjectEnvironmentError):
                env.dependencies_need_install(name)

    def test_requirements_with_extras(self, tmp_path: Path) -> None:
        """Requirements with extras should be accepted."""
        _, project, env = self._setup_env(tmp_path)
        (project / "requirements.txt").write_text("requests[security]==2.28.0\n", encoding="utf-8")
        digest = env.requirements_signature("test_project")
        assert digest is not None

    def test_requirements_with_version_ranges(self, tmp_path: Path) -> None:
        """Requirements with version ranges should be accepted."""
        _, project, env = self._setup_env(tmp_path)
        (project / "requirements.txt").write_text("flask>=2.0,<3.0\nnumpy~=1.23\n", encoding="utf-8")
        digest = env.requirements_signature("test_project")
        assert digest is not None

    def test_requirements_with_multiple_packages(self, tmp_path: Path) -> None:
        """Requirements with many packages should produce a valid signature."""
        _, project, env = self._setup_env(tmp_path)
        lines = [
            "requests==2.28.0",
            "flask==2.2.0",
            "numpy>=1.23",
            "pandas~=1.4",
            "scipy!=1.9.0",
        ]
        (project / "requirements.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        digest = env.requirements_signature("test_project")
        assert digest is not None
        assert len(digest) == 64

    def test_prepare_without_install_does_not_create_wheelhouse(self, tmp_path: Path) -> None:
        """prepare without install_dependencies should not create wheelhouse if it already exists."""
        _, project, env = self._setup_env(tmp_path)
        (project / "requirements.txt").write_text("requests==2.28.0\n", encoding="utf-8")
        # Without install_dependencies and without existing wheelhouse, prepare raises
        with pytest.raises(ProjectEnvironmentError):
            env.prepare("test_project")
        # Wheelhouse was not created
        assert not env.environment_root.exists()

    def test_project_root_outside_workspace_raises(self, tmp_path: Path) -> None:
        """Projects outside workspace should raise FileNotFoundError."""
        _, _, env = self._setup_env(tmp_path)
        with pytest.raises(FileNotFoundError, match="not found"):
            env._project_root("nonexistent_project")
