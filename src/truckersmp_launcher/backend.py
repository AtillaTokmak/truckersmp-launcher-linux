"""truckersmp-cli kesfi, komut olusturma ve PyPI'dan izole kurulum yardimcilari."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import APP_ID
from .steam import GAMES, prefix_dir_for_game


def xdg_data_dir(home: Path | None = None) -> Path:
    """XDG_DATA_HOME altinda uygulama veri dizinini dondurur."""
    env_dir = os.environ.get("XDG_DATA_HOME")
    if env_dir and home is None:
        return Path(env_dir) / APP_ID
    base = home if home is not None else Path.home()
    return base / ".local" / "share" / APP_ID


def managed_venv_dir(home: Path | None = None) -> Path:
    """Uygulamanin yonetilen izole Python venv dizinini dondurur."""
    return xdg_data_dir(home=home) / "venv"


def find_truckersmp_cli(
    home: Path | None = None,
    which_func=shutil.which,
) -> Path | None:
    """Kurulu truckersmp-cli calistirilabilir dosyasini arar."""
    base = home if home is not None else Path.home()

    in_path = which_func("truckersmp-cli")
    if in_path:
        path_obj = Path(in_path)
        if path_obj.is_file():
            return path_obj

    candidates = [
        base / ".local" / "bin" / "truckersmp-cli",
        managed_venv_dir(home=home) / "bin" / "truckersmp-cli",
    ]
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    return None


def is_cli_package_managed(cli_path: Path | str | None) -> bool:
    """
    truckersmp-cli'nin pip/pipx/venv/sistem paketi olarak kurulup kurulmadigini tespit eder.
    Bu kurulumlarda --self-update tamamen devre disi birakilir.
    """
    if not cli_path:
        return True
    path = Path(cli_path)
    try:
        resolved = path.resolve()
    except OSError:
        resolved = path

    # Manuel GitHub release arsive acilan kurulumlarda yaninda RELEASE dosyasi olur
    if (resolved.parent / "RELEASE").is_file():
        return False

    path_str = str(resolved)
    if any(marker in path_str for marker in ("/.local/bin/", "/pipx/", "/venv/", "/usr/bin/", "/usr/local/bin/")):
        return True

    try:
        first_line = resolved.read_text(encoding="utf-8", errors="ignore").splitlines()[0]
        if "python" in first_line and "truckersmp_cli" in resolved.read_text(encoding="utf-8", errors="ignore"):
            return True
    except (OSError, IndexError):
        pass

    return True


def build_launch_command(
    cli_path: Path | str,
    game_name: str,
    game_dir: Path,
    proton_dir: Path | None,
    runtime_dir: Path | None,
    render: str,
    action: str,
    *,
    prefix_dir: Path | None = None,
    mod_dir: Path | None = None,
    game_options: str | None = None,
    multiplayer: bool = True,
    runner: str = "proton",
    flatpak_steam: bool = False,
    native_steam_dir: str = "",
    disable_steamruntime: bool = False,
    disable_proton_overlay: bool = False,
    use_wined3d: bool = False,
    activate_native_d3dcompiler_47: bool = False,
    discord_rich_presence: bool = True,
    wine_desktop: str = "",
    wine_steam_dir: str = "",
    check_windows_steam: bool = False,
    verbose_level: int = 1,
    cli_logfile: str = "",
    cli_configfile: str = "",
    steam_account: str = "",
    beta: str = "",
    download_throttle: int = -1,
    proton_appid: str = "",
    skip_update_proton: bool = True,
    proton_in_steam_library: bool = False,
    do_not_backup_libraryfolders_vdf: bool = False,
) -> list[str]:
    """truckersmp-cli icin tam arguman listesini olusturur."""
    if game_name not in GAMES:
        raise ValueError(f"Desteklenmeyen oyun: {game_name}")
    valid_actions = ("start", "kill", "update", "downgrade", "updateandstart", "downgradeandstart")
    if action not in valid_actions:
        raise ValueError(f"Gecersiz islem: {action}")
    if runner not in ("proton", "wine"):
        raise ValueError(f"Gecersiz calistirici: {runner}")

    mp_mode, appid = GAMES[game_name]
    mode = mp_mode if multiplayer else mp_mode.removesuffix("mp")
    resolved_prefix = prefix_dir if prefix_dir is not None else prefix_dir_for_game(game_dir, appid)

    cmd: list[str] = [str(cli_path)]
    if verbose_level >= 2:
        cmd.append("-vv")
    elif verbose_level == 1:
        cmd.append("-v")

    cmd.extend(["-r", render])
    cmd.extend(["--gamedir", str(game_dir)])
    cmd.extend(["--prefixdir", str(resolved_prefix)])

    if runner == "wine":
        cmd.append("--wine")
        if wine_steam_dir.strip():
            cmd.extend(["--wine-steam-dir", wine_steam_dir.strip()])
    else:
        if proton_dir is not None:
            cmd.extend(["--protondir", str(proton_dir)])
        if flatpak_steam:
            cmd.append("--flatpak-steam")
        elif disable_steamruntime:
            cmd.append("--disable-steamruntime")
        elif runtime_dir is not None:
            cmd.extend(["--steamruntimedir", str(runtime_dir)])
        if native_steam_dir.strip():
            cmd.extend(["--native-steam-dir", native_steam_dir.strip()])
        if disable_proton_overlay:
            cmd.append("--disable-proton-overlay")
        if use_wined3d:
            cmd.append("--use-wined3d")
        if check_windows_steam:
            cmd.append("--check-windows-steam")

    if mod_dir is not None:
        cmd.extend(["--moddir", str(mod_dir)])
    if game_options is not None and game_options.strip():
        cmd.append(f"--game-options={game_options.strip()}")
    if activate_native_d3dcompiler_47:
        cmd.append("--activate-native-d3dcompiler-47")
    if not discord_rich_presence:
        cmd.append("--without-wine-discord-ipc-bridge")
    if wine_desktop.strip():
        cmd.extend(["--wine-desktop", wine_desktop.strip()])
    if cli_logfile.strip():
        cmd.extend(["--logfile", cli_logfile.strip()])
    if cli_configfile.strip():
        cmd.extend(["--configfile", cli_configfile.strip()])

    # SteamCMD ile ilgili bayraklar
    is_steamcmd_action = action in ("update", "downgrade", "updateandstart", "downgradeandstart")
    if is_steamcmd_action:
        if steam_account.strip():
            cmd.extend(["--account", steam_account.strip()])
        if beta.strip():
            cmd.extend(["--beta", beta.strip()])
        if download_throttle > 0:
            cmd.extend(["--download-throttle", str(download_throttle)])
        if proton_appid.strip() and not proton_in_steam_library:
            cmd.extend(["--proton-appid", proton_appid.strip()])
        # KURAL: Steam'in Proton klasorunde --skip-update-proton zorunludur, kapatilamaz
        if proton_in_steam_library or skip_update_proton:
            cmd.append("--skip-update-proton")
        if do_not_backup_libraryfolders_vdf:
            cmd.append("--do-not-backup-libraryfolders-vdf")

    cmd.extend([action, mode])
    return cmd


def build_install_steps(
    home: Path | None = None,
    which_func=shutil.which,
    python_executable: str | None = None,
) -> tuple[str, list[list[str]]]:
    """truckersmp-cli'yi PyPI'dan kurmak icin yontem adi ve komut listesi dondurur."""
    pipx_path = which_func("pipx")
    if pipx_path:
        return ("pipx", [[pipx_path, "install", "truckersmp-cli"]])

    py = python_executable or sys.executable
    venv_dir = managed_venv_dir(home=home)
    venv_python = str(venv_dir / "bin" / "python")
    return (
        "venv",
        [
            [py, "-m", "venv", str(venv_dir)],
            [venv_python, "-m", "pip", "install", "--upgrade", "truckersmp-cli"],
        ],
    )


def is_steam_running() -> bool:
    """Steam istemcisinin su an calisip calismadigini kontrol eder."""
    try:
        res = subprocess.run(
            ["pgrep", "-x", "steam"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return res.returncode == 0
    except OSError:
        return False
