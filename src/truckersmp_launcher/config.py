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
        self.selected_game = "Euro Truck Simulator 2"
        self.multiplayer = True
        self.render_backend = DEFAULT_RENDER
        self.proton_dir = ""
        self.runtime_dir = ""
        self.mod_dir = ""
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

        return cls(
            selected_game=str(data.get("selected_game", "Euro Truck Simulator 2") or "Euro Truck Simulator 2"),
            multiplayer=_bool(data.get("multiplayer", True), True),
            render_backend=str(data.get("render_backend", DEFAULT_RENDER) or DEFAULT_RENDER),
            proton_dir=str(data.get("proton_dir", "") or ""),
            runtime_dir=str(data.get("runtime_dir", "") or ""),
            mod_dir=str(data.get("mod_dir", "") or ""),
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
        else:
            data[key] = settings.value(f"config/{key}", default_val)
    return LauncherConfig.from_mapping(data)


def save_to_qsettings(settings: Any, config: LauncherConfig) -> None:
    """LauncherConfig verisini QSettings nesnesine yazar."""
    for key, val in config.to_dict().items():
        settings.setValue(f"config/{key}", val)
