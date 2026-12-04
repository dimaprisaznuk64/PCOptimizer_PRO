from __future__ import annotations

from .download import UpdateDownloadError, download_installer, installer_path
from .install import (
    InstallError,
    build_updater_script,
    launch_installer,
    updater_script_path,
)
from .service import (
    API_URL,
    NOTES_LIMIT,
    RELEASES_PAGE,
    REPOSITORY,
    UpdateInfo,
    UpdateService,
    parse_version,
)

__all__ = [
    "API_URL",
    "InstallError",
    "NOTES_LIMIT",
    "UpdateDownloadError",
    "build_updater_script",
    "download_installer",
    "installer_path",
    "launch_installer",
    "updater_script_path",
    "RELEASES_PAGE",
    "REPOSITORY",
    "UpdateInfo",
    "UpdateService",
    "parse_version",
]
