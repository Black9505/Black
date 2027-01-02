"""Update checker for BLACK AI DEV TEAM Agent.

Checks GitHub releases for new versions and offers to download/install updates.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Optional

import requests

logger = logging.getLogger(__name__)

# GitHub API settings
GITHUB_REPO = "Black9505/Black"
GITHUB_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
GITHUB_RAW_URL = f"https://github.com/{GITHUB_REPO}/releases/download"

# Current version (imported from app)
CURRENT_VERSION = "1.7.1"


class UpdateInfo:
    """Information about a new update."""

    def __init__(
        self,
        version: str,
        title: str,
        body: str,
        download_url: str,
        asset_name: str,
        is_prerelease: bool = False,
        published_at: str = "",
    ):
        self.version = version
        self.title = title
        self.body = body
        self.download_url = download_url
        self.asset_name = asset_name
        self.is_prerelease = is_prerelease
        self.published_at = published_at

    @property
    def is_available(self) -> bool:
        """Check if update is available (version is newer)."""
        return self._parse_version(self.version) > self._parse_version(CURRENT_VERSION)

    @staticmethod
    def _parse_version(version: str) -> tuple:
        """Parse version string into comparable tuple."""
        # Remove 'v' prefix if present
        version = version.lstrip("v")
        parts = version.split(".")
        result = []
        for part in parts:
            try:
                result.append(int(part))
            except ValueError:
                result.append(0)
        # Pad to at least 3 parts
        while len(result) < 3:
            result.append(0)
        return tuple(result)

    def __str__(self) -> str:
        return f"Update {self.version}: {self.title}"


def check_for_updates(timeout: int = 10) -> Optional[UpdateInfo]:
    """Check GitHub for the latest release.

    Parameters
    ----------
    timeout : int
        Request timeout in seconds.

    Returns
    -------
    UpdateInfo or None
        Update information if available, None if error or no update.
    """
    try:
        headers = {"Accept": "application/vnd.github.v3+json"}
        resp = requests.get(GITHUB_API_URL, headers=headers, timeout=timeout)

        if resp.status_code != 200:
            logger.warning("GitHub API returned status %d", resp.status_code)
            return None

        data = resp.json()
        version = data.get("tag_name", "").lstrip("v")
        title = data.get("name", "")
        body = data.get("body", "")
        is_prerelease = data.get("prerelease", False)
        published_at = data.get("published_at", "")

        # Find the EXE asset
        assets = data.get("assets", [])
        exe_asset = None
        for asset in assets:
            if asset["name"].endswith(".exe"):
                exe_asset = asset
                break

        if not exe_asset:
            logger.warning("No .exe asset found in release")
            return None

        update = UpdateInfo(
            version=version,
            title=title,
            body=body,
            download_url=exe_asset["browser_download_url"],
            asset_name=exe_asset["name"],
            is_prerelease=is_prerelease,
            published_at=published_at,
        )

        return update

    except requests.RequestException as exc:
        logger.warning("Failed to check for updates: %s", exc)
        return None
    except (json.JSONDecodeError, KeyError) as exc:
        logger.warning("Failed to parse release data: %s", exc)
        return None


def download_update(update: UpdateInfo, progress_callback=None) -> Optional[Path]:
    """Download the update EXE file.

    Parameters
    ----------
    update : UpdateInfo
        Update information.
    progress_callback : callable, optional
        Function called with (downloaded_bytes, total_bytes).

    Returns
    -------
    Path or None
        Path to downloaded file, or None on error.
    """
    try:
        # Download location
        temp_dir = Path(__file__).resolve().parent.parent / "data" / "updates"
        temp_dir.mkdir(parents=True, exist_ok=True)
        download_path = temp_dir / update.asset_name

        logger.info("Downloading update from %s", update.download_url)

        resp = requests.get(update.download_url, stream=True, timeout=300)
        if resp.status_code != 200:
            logger.error("Download failed with status %d", resp.status_code)
            return None

        total_size = int(resp.headers.get("content-length", 0))
        downloaded = 0

        with open(download_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
                    if progress_callback and total_size:
                        progress_callback(downloaded, total_size)

        logger.info("Download complete: %s (%.1f MB)", download_path, downloaded / 1024 / 1024)
        return download_path

    except Exception as exc:
        logger.error("Download failed: %s", exc)
        return None


def install_update(exe_path: Path) -> bool:
    """Install the update by replacing current executable.

    Creates a batch script that:
    1. Stops current process
    2. Replaces the old EXE with new one
    3. Restarts the application

    Parameters
    ----------
    exe_path : Path
        Path to the downloaded EXE.

    Returns
    -------
    bool
        True if update will be installed, False on error.
    """
    try:
        current_exe = Path(sys.executable).resolve()
        app_dir = current_exe.parent

        # Create update script
        update_script = app_dir / "_update_and_restart.bat"
        update_script.write_text(
            f"@echo off\n"
            f"timeout /t 2 /nobreak >nul\n"
            f"copy /y \"{exe_path}\" \"{current_exe}\" >nul\n"
            f"start \"\" \"{current_exe}\"\n"
            f"exit\n",
            encoding="utf-8",
        )

        # Start the update script (will run after this process exits)
        import subprocess

        subprocess.Popen(
            [str(update_script)],
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

        logger.info("Update scheduled: %s", update_script)
        return True

    except Exception as exc:
        logger.error("Failed to schedule update: %s", exc)
        return False


def should_auto_check() -> bool:
    """Check if auto-update checking is enabled.

    Returns
    -------
    bool
        True if auto-checking is enabled.
    """
    try:
        from app.core.app_settings import get_setting

        return get_setting("app.auto_check_updates", True)
    except Exception:
        return True


def set_auto_check(enabled: bool) -> None:
    """Set auto-update checking preference.

    Parameters
    ----------
    enabled : bool
        True to enable auto-checking.
    """
    try:
        from app.core.app_settings import set_setting

        set_setting("app.auto_check_updates", enabled)
    except Exception as exc:
        logger.warning("Failed to save auto-check setting: %s", exc)
