"""Uygulama ayarlari veri modeli: ETS2/ATS ayri yollar, otomatik kesif ve varsayilana don."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

from .steam import (
    DEFAULT_PROTON,
    DEFAULT_RENDER,
    GAMES,
    ProtonInstallation,
    discover_libraries,
    discover_protons,
    find_app_dir,
    match_runtime,
    prefix_dir_for_game,
)

DEFAULT_GAME_OPTIONS = "-nointro -64bit"

GAME_KEY_TO_NAME: dict[str, str] = {
    "ets2": "Euro Truck Simulator 2",
    "ats": "American Truck Simulator",
}
GAME_NAME_TO_KEY: dict[str, str] = {v: k for k, v in GAME_KEY_TO_NAME.items()}


def default_mod_dir(home: Path | None = None) -> Path:
    """truckersmp-cli'nin varsayilan TruckersMP mod klasoru."""
    env_dir = os.environ.get("XDG_DATA_HOME")
    if env_dir and home is None:
        return Path(env_dir) / "truckersmp-cli" / "TruckersMP"
    base = home if home is not None else Path.home()
    return base / ".local" / "share" / "truckersmp-cli" / "TruckersMP"


@dataclass
class GameSettings:
    """Tek bir oyun (ETS2 veya ATS) icin elle degistirilebilen ayarlar."""

    game_dir: str = ""
    prefix_dir: str = ""
    game_options: str = DEFAULT_GAME_OPTIONS


@dataclass
class LauncherConfig:
    """Tum baslatici ayarlari. Bos string olan yol alanlari otomatik kesfi kullanir."""

    selected_game: str = "Euro Truck Simulator 2"
    multiplayer: bool = True
    render_backend: str = DEFAULT_RENDER
    proton_dir: str = ""
    runtime_dir: str = ""
    mod_dir: str = ""
    # Gelismis secenekler (varsayilanlar calisan kurulumu bozmaz)
    runner: str = "proton"  # "proton" | "wine"
    flatpak_steam: bool = False
    native_steam_dir: str = ""
    disable_steamruntime: bool = False
    disable_proton_overlay: bool = False
    use_wined3d: bool = False
    activate_native_d3dcompiler_47: bool = False
    discord_rich_presence: bool = True
    wine_desktop: str = ""
    wine_steam_dir: str = ""
    check_windows_steam: bool = False
    verbose_level: int = 1  # 0: error, 1: -v (info), 2: -vv (debug)
    cli_logfile: str = ""
    cli_configfile: str = ""
    # SteamCMD gelismis secenekleri (sifre/Guard ASLA kaydedilmez)
    steam_account: str = ""
    download_throttle: int = -1
    proton_appid: str = ""
    skip_update_proton: bool = True
    do_not_backup_libraryfolders_vdf: bool = False
    games: dict[str, GameSettings] = field(
        default_factory=lambda: {
            "ets2": GameSettings(),
            "ats": GameSettings(),
        }
    )

    def game_settings(self, game_key: str) -> GameSettings:
        if game_key not in self.games:
            self.games[game_key] = GameSettings()
        return self.games[game_key]

    def selected_game_key(self) -> str:
        return GAME_NAME_TO_KEY.get(self.selected_game, "ets2")

    def selected_mode(self) -> str:
        key = self.selected_game_key()
        return f"{key}mp" if self.multiplayer else key

    def reset_game_defaults(self, game_key: str) -> None:
        self.games[game_key] = GameSettings()

    def reset_all_defaults(self) -> None:
        fresh = LauncherConfig()
        self.selected_game = fresh.selected_game
        self.multiplayer = fresh.multiplayer
        self.render_backend = fresh.render_backend
        self.proton_dir = fresh.proton_dir
        self.runtime_dir = fresh.runtime_dir
        self.mod_dir = fresh.mod_dir
        self.runner = fresh.runner
        self.flatpak_steam = fresh.flatpak_steam
        self.native_steam_dir = fresh.native_steam_dir
        self.disable_steamruntime = fresh.disable_steamruntime
        self.disable_proton_overlay = fresh.disable_proton_overlay
        self.use_wined3d = fresh.use_wined3d
        self.activate_native_d3dcompiler_47 = fresh.activate_native_d3dcompiler_47
        self.discord_rich_presence = fresh.discord_rich_presence
        self.wine_desktop = fresh.wine_desktop
        self.wine_steam_dir = fresh.wine_steam_dir
        self.check_windows_steam = fresh.check_windows_steam
        self.verbose_level = fresh.verbose_level
        self.cli_logfile = fresh.cli_logfile
        self.cli_configfile = fresh.cli_configfile
        self.steam_account = fresh.steam_account
        self.download_throttle = fresh.download_throttle
        self.proton_appid = fresh.proton_appid
        self.skip_update_proton = fresh.skip_update_proton
        self.do_not_backup_libraryfolders_vdf = fresh.do_not_backup_libraryfolders_vdf
        self.games = {
            "ets2": GameSettings(),
            "ats": GameSettings(),
        }

    def resolve_game_dir(
        self,
        game_key: str,
        libraries: Iterable[Path] | None = None,
    ) -> tuple[Path | None, bool]:
        """(yol, elle_mi) dondurur. Elle ayar yoksa Steam kutuphanelerinden bulur."""
        manual = self.game_settings(game_key).game_dir.strip()
        if manual:
            return Path(manual).expanduser(), True
        game_name = GAME_KEY_TO_NAME[game_key]
        return find_app_dir(game_name, libraries=libraries), False

    def resolve_prefix_dir(
        self,
        game_key: str,
        resolved_game_dir: Path | None,
    ) -> tuple[Path | None, bool]:
        """(yol, elle_mi) dondurur. Elle ayar yoksa oyun kutuphanesindeki compatdata yolunu hesaplar."""
        manual = self.game_settings(game_key).prefix_dir.strip()
        if manual:
            return Path(manual).expanduser(), True
        if resolved_game_dir is None:
            return None, False
        game_name = GAME_KEY_TO_NAME[game_key]
        _, appid = GAMES[game_name]
        return prefix_dir_for_game(resolved_game_dir, appid), False

    def resolve_mod_dir(self, home: Path | None = None) -> tuple[Path, bool]:
        """(yol, elle_mi) dondurur."""
        manual = self.mod_dir.strip()
        if manual:
            return Path(manual).expanduser(), True
        return default_mod_dir(home=home), False

    def resolve_proton_dir(
        self,
        protons: list[ProtonInstallation] | None = None,
        libraries: Iterable[Path] | None = None,
    ) -> tuple[Path | None, bool]:
        """(yol, elle_mi) dondurur. Varsayilan olarak Proton 10.0 tercih edilir."""
        manual = self.proton_dir.strip()
        if manual:
            return Path(manual).expanduser(), True
        items = protons if protons is not None else discover_protons(libraries=libraries)
        for item in items:
            if item.name == DEFAULT_PROTON:
                return item.path, False
        if items:
            return items[0].path, False
        return None, False

    def resolve_runtime_dir(
        self,
        proton_dir: Path | None,
        libraries: Iterable[Path] | None = None,
    ) -> tuple[str | None, str | None, Path | None, bool]:
        """(req_appid, runtime_folder, runtime_path, elle_mi) dondurur."""
        manual = self.runtime_dir.strip()
        if manual:
            return None, None, Path(manual).expanduser(), True
        if proton_dir is None:
            return None, None, None, False
        libs = list(libraries) if libraries is not None else discover_libraries()
        appid, folder, rt_path = match_runtime(proton_dir, libraries=libs)
        return appid, folder, rt_path, False

    def to_dict(self) -> dict[str, Any]:
        return {
            "selected_game": self.selected_game,
            "multiplayer": self.multiplayer,
            "render_backend": self.render_backend,
            "proton_dir": self.proton_dir,
            "runtime_dir": self.runtime_dir,
            "mod_dir": self.mod_dir,
            "runner": self.runner,
            "flatpak_steam": self.flatpak_steam,
            "native_steam_dir": self.native_steam_dir,
            "disable_steamruntime": self.disable_steamruntime,
            "disable_proton_overlay": self.disable_proton_overlay,
            "use_wined3d": self.use_wined3d,
            "activate_native_d3dcompiler_47": self.activate_native_d3dcompiler_47,
            "discord_rich_presence": self.discord_rich_presence,
            "wine_desktop": self.wine_desktop,
            "wine_steam_dir": self.wine_steam_dir,
            "check_windows_steam": self.check_windows_steam,
            "verbose_level": self.verbose_level,
            "cli_logfile": self.cli_logfile,
            "cli_configfile": self.cli_configfile,
            "steam_account": self.steam_account,
            "download_throttle": self.download_throttle,
            "proton_appid": self.proton_appid,
            "skip_update_proton": self.skip_update_proton,
            "do_not_backup_libraryfolders_vdf": self.do_not_backup_libraryfolders_vdf,
            "ets2_game_dir": self.game_settings("ets2").game_dir,
            "ets2_prefix_dir": self.game_settings("ets2").prefix_dir,
            "ets2_game_options": self.game_settings("ets2").game_options,
            "ats_game_dir": self.game_settings("ats").game_dir,
            "ats_prefix_dir": self.game_settings("ats").prefix_dir,
            "ats_game_options": self.game_settings("ats").game_options,
        }

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> "LauncherConfig":
        def _bool(val: Any, default: bool) -> bool:
            if isinstance(val, bool):
                return val
            if isinstance(val, str):
                return val.strip().lower() in ("1", "true", "yes", "on")
            return default

        def _int(val: Any, default: int) -> int:
            try:
                return int(val)
            except (TypeError, ValueError):
                return default

        runner = str(data.get("runner", "proton") or "proton")
        if runner not in ("proton", "wine"):
            runner = "proton"

        return cls(
            selected_game=str(data.get("selected_game", "Euro Truck Simulator 2") or "Euro Truck Simulator 2"),
            multiplayer=_bool(data.get("multiplayer", True), True),
            render_backend=str(data.get("render_backend", DEFAULT_RENDER) or DEFAULT_RENDER),
            proton_dir=str(data.get("proton_dir", "") or ""),
            runtime_dir=str(data.get("runtime_dir", "") or ""),
            mod_dir=str(data.get("mod_dir", "") or ""),
            runner=runner,
            flatpak_steam=_bool(data.get("flatpak_steam", False), False),
            native_steam_dir=str(data.get("native_steam_dir", "") or ""),
            disable_steamruntime=_bool(data.get("disable_steamruntime", False), False),
            disable_proton_overlay=_bool(data.get("disable_proton_overlay", False), False),
            use_wined3d=_bool(data.get("use_wined3d", False), False),
            activate_native_d3dcompiler_47=_bool(data.get("activate_native_d3dcompiler_47", False), False),
            discord_rich_presence=_bool(data.get("discord_rich_presence", True), True),
            wine_desktop=str(data.get("wine_desktop", "") or ""),
            wine_steam_dir=str(data.get("wine_steam_dir", "") or ""),
            check_windows_steam=_bool(data.get("check_windows_steam", False), False),
            verbose_level=max(0, min(2, _int(data.get("verbose_level", 1), 1))),
            cli_logfile=str(data.get("cli_logfile", "") or ""),
            cli_configfile=str(data.get("cli_configfile", "") or ""),
            steam_account=str(data.get("steam_account", "") or ""),
            download_throttle=_int(data.get("download_throttle", -1), -1),
            proton_appid=str(data.get("proton_appid", "") or ""),
            skip_update_proton=_bool(data.get("skip_update_proton", True), True),
            do_not_backup_libraryfolders_vdf=_bool(data.get("do_not_backup_libraryfolders_vdf", False), False),
            games={
                "ets2": GameSettings(
                    game_dir=str(data.get("ets2_game_dir", "") or ""),
                    prefix_dir=str(data.get("ets2_prefix_dir", "") or ""),
                    game_options=str(data.get("ets2_game_options", DEFAULT_GAME_OPTIONS) or DEFAULT_GAME_OPTIONS),
                ),
                "ats": GameSettings(
                    game_dir=str(data.get("ats_game_dir", "") or ""),
                    prefix_dir=str(data.get("ats_prefix_dir", "") or ""),
                    game_options=str(data.get("ats_game_options", DEFAULT_GAME_OPTIONS) or DEFAULT_GAME_OPTIONS),
                ),
            },
        )


def load_from_qsettings(settings: Any) -> LauncherConfig:
    """QSettings nesnesinden LauncherConfig okur."""
    defaults = LauncherConfig().to_dict()
    data: dict[str, Any] = {}
    for key, default_val in defaults.items():
        if isinstance(default_val, bool):
            data[key] = settings.value(f"config/{key}", default_val, type=bool)
        elif isinstance(default_val, int):
            data[key] = settings.value(f"config/{key}", default_val, type=int)
        else:
            data[key] = settings.value(f"config/{key}", default_val)
    return LauncherConfig.from_mapping(data)


def save_to_qsettings(settings: Any, config: LauncherConfig) -> None:
    """LauncherConfig verisini QSettings nesnesine yazar."""
    for key, val in config.to_dict().items():
        settings.setValue(f"config/{key}", val)
