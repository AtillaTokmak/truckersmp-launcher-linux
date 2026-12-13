"""Arka plan guncelleme kontrolleri (Oyun, TruckersMP, truckersmp-cli, Launcher) ve surum karsilastirma."""

from __future__ import annotations

import json
import re
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import GITHUB_REPO, __version__
from .backend import find_truckersmp_cli

TRUCKERSMP_VERSION_API = "https://api.truckersmp.com/v2/version"
PYPI_CLI_API = "https://pypi.org/pypi/truckersmp-cli/json"
_PE_FILE_VERSION_RE = re.compile(
    b"F\x00i\x00l\x00e\x00V\x00e\x00r\x00s\x00i\x00o\x00n\x00.{0,16}?([0-9]\x00(?:\\.\x00|[0-9]\x00)+)",
    re.DOTALL,
)
_VERSION_DIGITS_RE = re.compile(r"\d+")


@dataclass(frozen=True)
class TruckersMPVersionInfo:
    client_version: str
    ets2_supported: str
    ats_supported: str


@dataclass(frozen=True)
class LauncherReleaseInfo:
    version: str
    html_url: str


@dataclass(frozen=True)
class UpdateSnapshot:
    online: bool
    installed_ets2_version: str | None
    installed_ats_version: str | None
    truckersmp: TruckersMPVersionInfo | None
    installed_cli_version: str | None
    latest_cli_version: str | None
    launcher_version: str
    latest_launcher: LauncherReleaseInfo | None

    @property
    def cli_update_available(self) -> bool:
        return is_version_newer(self.latest_cli_version, self.installed_cli_version)

    @property
    def launcher_update_available(self) -> bool:
        if self.latest_launcher is None:
            return False
        return is_version_newer(self.latest_launcher.version, self.launcher_version)

    @property
    def ets2_newer_than_supported(self) -> bool:
        if self.truckersmp is None:
            return False
        return is_version_newer(self.installed_ets2_version, self.truckersmp.ets2_supported)

    @property
    def ats_newer_than_supported(self) -> bool:
        if self.truckersmp is None:
            return False
        return is_version_newer(self.installed_ats_version, self.truckersmp.ats_supported)

    @property
    def has_any_notice(self) -> bool:
        return (
            self.cli_update_available
            or self.launcher_update_available
            or self.ets2_newer_than_supported
            or self.ats_newer_than_supported
        )


def parse_version_tuple(raw: str | None) -> tuple[int, ...]:
    """'1.62.3.3s', 'v0.11.0' gibi surum dizelerini karsilastirilabilir tamsayi demetine cevirir."""
    if not raw:
        return ()
    return tuple(int(part) for part in _VERSION_DIGITS_RE.findall(raw))


def is_version_newer(candidate: str | None, baseline: str | None) -> bool:
    """candidate surumu baseline surumunden kesinlikle yeniyse True dondurur."""
    c_tuple = parse_version_tuple(candidate)
    b_tuple = parse_version_tuple(baseline)
    if not c_tuple or not b_tuple:
        return False
    max_len = max(len(c_tuple), len(b_tuple))
    c_padded = c_tuple + (0,) * (max_len - len(c_tuple))
    b_padded = b_tuple + (0,) * (max_len - len(b_tuple))
    return c_padded > b_padded


def suggested_temporary_branch(supported_version: str | None) -> str | None:
    """'1.62.3.3s' -> 'temporary_1_62' seklinde Steam beta dal adini uretir."""
    parts = parse_version_tuple(supported_version)
    if len(parts) < 2:
        return None
    return f"temporary_{parts[0]}_{parts[1]}"


def read_installed_game_version(game_dir: Path | None, game_key: str) -> str | None:
    """eurotrucks2.exe veya amtrucks.exe PE kaynaklarindan FileVersion bilgisini okur."""
    if game_dir is None:
        return None
    exe_name = "amtrucks.exe" if game_key == "ats" else "eurotrucks2.exe"
    exe_path = game_dir / "bin" / "win_x64" / exe_name
    if not exe_path.is_file():
        return None
    try:
        # PE FileVersion bilgisi genelde dosyanin son kaynak bolumundedir; once son 2 MB'a bak
        size = exe_path.stat().st_size
        with exe_path.open("rb") as fh:
            if size > 2 * 1024 * 1024:
                fh.seek(size - 2 * 1024 * 1024)
            tail = fh.read()
        match = _PE_FILE_VERSION_RE.search(tail)
        if not match and size > 2 * 1024 * 1024:
            match = _PE_FILE_VERSION_RE.search(exe_path.read_bytes())
        if match:
            return match.group(1).decode("utf-16le", errors="ignore").strip(".")
    except OSError:
        return None
    return None


def read_installed_cli_version(cli_path: Path | None = None) -> str | None:
    """Kurulu truckersmp-cli surumunu once metadata, sonra --version ile okur."""
    target = cli_path if cli_path is not None else find_truckersmp_cli()
    if target is None or not target.is_file():
        return None
    try:
        first_line = target.read_text(encoding="utf-8", errors="ignore").splitlines()[0]
        if first_line.startswith("#!"):
            interp = first_line[2:].strip().split()[0]
            if "python" in Path(interp).name:
                out = subprocess.run(
                    [interp, "-c", 'import importlib.metadata as m; print(m.version("truckersmp-cli"))'],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    check=False,
                )
                ver = out.stdout.strip()
                if out.returncode == 0 and ver:
                    return ver
    except (OSError, IndexError, subprocess.SubprocessError):
        pass

    try:
        out = subprocess.run(
            [str(target), "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        ver = out.stdout.strip()
        if out.returncode == 0 and ver and ver.lower() != "unknown":
            return ver
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def _fetch_json(url: str, timeout: float = 5.0) -> dict | None:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": f"truckersmp-launcher/{__version__}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.load(resp)
    except (OSError, urllib.error.URLError, ValueError, TimeoutError):
        return None


def fetch_truckersmp_version(timeout: float = 5.0) -> TruckersMPVersionInfo | None:
    data = _fetch_json(TRUCKERSMP_VERSION_API, timeout=timeout)
    if not isinstance(data, dict):
        return None
    client_ver = str(data.get("name", "")).strip()
    ets2_ver = str(data.get("supported_game_version", "")).strip()
    ats_ver = str(data.get("supported_ats_game_version", "")).strip()
    if not client_ver and not ets2_ver:
        return None
    return TruckersMPVersionInfo(
        client_version=client_ver,
        ets2_supported=ets2_ver,
        ats_supported=ats_ver,
    )


def fetch_pypi_cli_version(timeout: float = 5.0) -> str | None:
    data = _fetch_json(PYPI_CLI_API, timeout=timeout)
    if not isinstance(data, dict):
        return None
    info = data.get("info")
    if isinstance(info, dict) and info.get("version"):
        return str(info["version"]).strip()
    return None


def fetch_launcher_github_release(
    repo: str = GITHUB_REPO,
    timeout: float = 5.0,
) -> LauncherReleaseInfo | None:
    if not repo or "/" not in repo:
        return None
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    data = _fetch_json(url, timeout=timeout)
    if not isinstance(data, dict):
        return None
    tag = str(data.get("tag_name", "")).strip()
    html_url = str(data.get("html_url", "")).strip()
    if not tag:
        return None
    return LauncherReleaseInfo(
        version=tag.lstrip("vV"),
        html_url=html_url or f"https://github.com/{repo}/releases",
    )


def collect_update_snapshot(
    *,
    ets2_dir: Path | None,
    ats_dir: Path | None,
    cli_path: Path | None,
    github_repo: str = GITHUB_REPO,
    timeout: float = 5.0,
) -> UpdateSnapshot:
    """Tum 4 bilesen icin yerel + uzak surum bilgisini toplar; internet yoksa sessizce doner."""
    ets2_ver = read_installed_game_version(ets2_dir, "ets2")
    ats_ver = read_installed_game_version(ats_dir, "ats")
    cli_ver = read_installed_cli_version(cli_path)

    tmp_info = fetch_truckersmp_version(timeout=timeout)
    pypi_cli = fetch_pypi_cli_version(timeout=timeout)
    gh_launcher = fetch_launcher_github_release(repo=github_repo, timeout=timeout)

    online = any(x is not None for x in (tmp_info, pypi_cli, gh_launcher))
    return UpdateSnapshot(
        online=online,
        installed_ets2_version=ets2_ver,
        installed_ats_version=ats_ver,
        truckersmp=tmp_info,
        installed_cli_version=cli_ver,
        latest_cli_version=pypi_cli,
        launcher_version=__version__,
        latest_launcher=gh_launcher,
    )
