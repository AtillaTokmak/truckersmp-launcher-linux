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


def build_launch_command(
    cli_path: Path | str,
    game_name: str,
    game_dir: Path,
    proton_dir: Path,
    runtime_dir: Path,
    render: str,
    action: str,
    *,
    prefix_dir: Path | None = None,
    mod_dir: Path | None = None,
    game_options: str | None = None,
    multiplayer: bool = True,
) -> list[str]:
    """truckersmp-cli icin arguman listesini olusturur."""
    if game_name not in GAMES:
        raise ValueError(f"Desteklenmeyen oyun: {game_name}")
    if action not in ("start", "kill"):
        raise ValueError(f"Gecersiz islem: {action}")

    mp_mode, appid = GAMES[game_name]
    mode = mp_mode if multiplayer else mp_mode.removesuffix("mp")
    resolved_prefix = prefix_dir if prefix_dir is not None else prefix_dir_for_game(game_dir, appid)

    cmd = [
        str(cli_path),
        "-v",
        "-r",
        render,
        "--gamedir",
        str(game_dir),
        "--prefixdir",
        str(resolved_prefix),
        "--protondir",
        str(proton_dir),
        "--steamruntimedir",
        str(runtime_dir),
    ]
    if mod_dir is not None:
        cmd.extend(["--moddir", str(mod_dir)])
    if game_options is not None and game_options.strip():
        cmd.append(f"--game-options={game_options.strip()}")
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
