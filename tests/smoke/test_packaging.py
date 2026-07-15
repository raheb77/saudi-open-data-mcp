"""Packaging smoke tests that do not rely on pytest's source-path injection."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from collections.abc import Sequence
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_NAME = "saudi_open_data_mcp"


def _uv_executable() -> str:
    uv = shutil.which("uv")
    assert uv is not None, "uv is required for packaging smoke tests"
    return uv


def _clean_environment() -> dict[str, str]:
    environment = os.environ.copy()
    environment.pop("PYTHONHOME", None)
    environment.pop("PYTHONPATH", None)
    environment.pop("VIRTUAL_ENV", None)
    return environment


def _run(
    command: Sequence[str | Path],
    *,
    cwd: Path,
    environment: dict[str, str],
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        [str(part) for part in command],
        cwd=cwd,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, (
        f"command failed with exit code {result.returncode}: {' '.join(map(str, command))}\n"
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    return result


def _scripts_directory(virtual_environment: Path) -> Path:
    return virtual_environment / ("Scripts" if sys.platform == "win32" else "bin")


def test_normal_wheel_contains_package_and_cli_entry_point(tmp_path: Path) -> None:
    """The distributable wheel contains the import package and console entry point."""

    wheel_directory = tmp_path / "wheel"
    environment = _clean_environment()
    _run(
        [_uv_executable(), "build", "--wheel", "--out-dir", wheel_directory],
        cwd=REPOSITORY_ROOT,
        environment=environment,
    )

    wheels = list(wheel_directory.glob("*.whl"))
    assert len(wheels) == 1
    with zipfile.ZipFile(wheels[0]) as wheel:
        members = set(wheel.namelist())
        assert f"{PACKAGE_NAME}/__init__.py" in members
        assert f"{PACKAGE_NAME}/cli.py" in members
        entry_points_name = next(
            member for member in members if member.endswith(".dist-info/entry_points.txt")
        )
        entry_points = wheel.read(entry_points_name).decode()

    assert f"saudi-open-data-mcp = {PACKAGE_NAME}.cli:main" in entry_points


def test_isolated_editable_install_imports_package_and_runs_cli(tmp_path: Path) -> None:
    """A fresh editable environment works without the checkout or PYTHONPATH masking it."""

    virtual_environment = tmp_path / "venv"
    environment = _clean_environment()
    environment["UV_PROJECT_ENVIRONMENT"] = str(virtual_environment)
    _run(
        [_uv_executable(), "sync", "--frozen", "--all-extras", "--dev"],
        cwd=REPOSITORY_ROOT,
        environment=environment,
    )

    scripts_directory = _scripts_directory(virtual_environment)
    python = scripts_directory / ("python.exe" if sys.platform == "win32" else "python")
    cli = scripts_directory / (
        "saudi-open-data-mcp.exe" if sys.platform == "win32" else "saudi-open-data-mcp"
    )
    child_environment = _clean_environment()

    imported = _run(
        [python, "-c", f"import {PACKAGE_NAME}; print({PACKAGE_NAME}.__file__)"],
        cwd=tmp_path,
        environment=child_environment,
    )
    assert str(REPOSITORY_ROOT / "src" / PACKAGE_NAME / "__init__.py") in imported.stdout

    help_result = _run(
        [cli, "--help"],
        cwd=tmp_path,
        environment=child_environment,
    )
    assert "usage: saudi-open-data-mcp" in help_result.stdout

    site_packages_result = _run(
        [python, "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
        cwd=tmp_path,
        environment=child_environment,
    )
    editable_path_file = Path(site_packages_result.stdout.strip()) / f"{PACKAGE_NAME}.pth"
    assert editable_path_file.read_text().strip() == str(REPOSITORY_ROOT / "src")
    assert not editable_path_file.name.startswith("_")
