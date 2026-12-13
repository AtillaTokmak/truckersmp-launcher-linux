"""Steam kutuphane kesfi, oyun bulma ve Proton-runtime eslestirme mantigi."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping

GAMES: dict[str, tuple[str, str]] = {
    "Euro Truck Simulator 2": ("ets2mp", "227300"),
    "American Truck Simulator": ("atsmp", "270880"),
}

RUNTIMES: dict[str, str] = {
    "1391110": "SteamLinuxRuntime_soldier",
    "1628350": "SteamLinuxRuntime_sniper",
    "4183110": "SteamLinuxRuntime_4",
}

DEFAULT_PROTON = "Proton 10.0"
DEFAULT_RENDER = "dx11"
RENDER_OPTIONS = ("dx11", "gl", "auto")

_VDF_PATH_RE = re.compile(r'"path"\s+"([^"]+)"')
_REQUIRE_TOOL_APPID_RE = re.compile(r'"require_tool_appid"\s+"(\d+)"')


@dataclass(frozen=True)
class ProtonInstallation:
    """Bulunan bir Proton kurulumu ve eslesen Steam Linux Runtime bilgisi."""

    name: str
    path: Path
    required_runtime_appid: str | None
    runtime_folder: str | None
    runtime_path: Path | None


def default_steam_roots(home: Path | None = None) -> list[Path]:
    """Native Steam'in olasi kok dizinlerini dondurur."""
    base = home if home is not None else Path.home()
    return [
        base / ".local" / "share" / "Steam",
        base / ".steam" / "steam",
    ]


def find_steam_root(home: Path | None = None) -> Path | None:
    """Ilk mevcut native Steam kok dizinini dondurur."""
    for root in default_steam_roots(home=home):
        if (root / "steamapps").is_dir():
            return root
    return None


def parse_libraryfolders_vdf(vdf_path: Path) -> list[Path]:
    """libraryfolders.vdf icindeki kutuphane yollarini (steamapps) cikarir."""
    if not vdf_path.is_file():
        return []
    text = vdf_path.read_text(encoding="utf-8", errors="ignore")
    result: list[Path] = []
    for raw_path in _VDF_PATH_RE.findall(text):
        unescaped = raw_path.replace("\\\\", "\\")
        result.append(Path(unescaped) / "steamapps")
    return result


def discover_libraries(
    steam_root: Path | None = None,
    home: Path | None = None,
) -> list[Path]:
    """Steam'in bildigi tum kutuphanelerin steamapps klasorlerini dondurur."""
    candidates: list[Path] = []
    if steam_root is not None:
        roots = [steam_root]
    else:
        roots = default_steam_roots(home=home)

    for root in roots:
        main = root / "steamapps"
        candidates.append(main)
        vdf = main / "libraryfolders.vdf"
        candidates.extend(parse_libraryfolders_vdf(vdf))

    resolved: list[Path] = []
    seen: set[Path] = set()
    for path in candidates:
        if path.is_dir():
            real = path.resolve()
            if real not in seen:
                seen.add(real)
                resolved.append(real)
    return resolved


def find_app_dir(
    name: str,
    libraries: Iterable[Path] | None = None,
) -> Path | None:
    """Verilen uygulama klasorunu tum Steam kutuphanelerinde arar."""
    libs = list(libraries) if libraries is not None else discover_libraries()
    for lib in libs:
        candidate = lib / "common" / name
        if candidate.is_dir():
            return candidate
    return None


def discover_games(
    libraries: Iterable[Path] | None = None,
    games: Mapping[str, tuple[str, str]] = GAMES,
) -> dict[str, Path]:
    """Kurulu desteklenen oyunlari {oyun_adi: dizin} seklinde dondurur."""
    libs = list(libraries) if libraries is not None else discover_libraries()
    found: dict[str, Path] = {}
    for game_name in games:
        game_dir = find_app_dir(game_name, libraries=libs)
        if game_dir is not None:
            found[game_name] = game_dir
    return found


def read_required_runtime_appid(proton_dir: Path) -> str | None:
    """Proton dizinindeki toolmanifest.vdf'den require_tool_appid degerini okur."""
    manifest = proton_dir / "toolmanifest.vdf"
    if not manifest.is_file():
        return None
    text = manifest.read_text(encoding="utf-8", errors="ignore")
    match = _REQUIRE_TOOL_APPID_RE.search(text)
    return match.group(1) if match else None


def match_runtime(
    proton_dir: Path,
    libraries: Iterable[Path] | None = None,
    runtimes: Mapping[str, str] = RUNTIMES,
) -> tuple[str | None, str | None, Path | None]:
    """Verilen Proton icin (appid, runtime_klasor_adi, bulunan_yol) uclusunu dondurur."""
    appid = read_required_runtime_appid(proton_dir)
    folder = runtimes.get(appid) if appid else None
    runtime_path = find_app_dir(folder, libraries=libraries) if folder else None
    return appid, folder, runtime_path


def discover_protons(
    libraries: Iterable[Path] | None = None,
    runtimes: Mapping[str, str] = RUNTIMES,
) -> list[ProtonInstallation]:
    """Tum Steam kutuphanelerindeki gecerli Proton kurulumlarini ve runtime eslesmelerini bulur."""
    libs = list(libraries) if libraries is not None else discover_libraries()
    found: list[ProtonInstallation] = []
    seen_paths: set[Path] = set()

    for lib in libs:
        common = lib / "common"
        if not common.is_dir():
            continue
        for proton_dir in sorted(common.glob("Proton*")):
            if not proton_dir.is_dir():
                continue
            if not (proton_dir / "proton").exists():
                continue
            real = proton_dir.resolve()
            if real in seen_paths:
                continue
            seen_paths.add(real)
            appid, folder, runtime_path = match_runtime(
                real, libraries=libs, runtimes=runtimes
            )
            found.append(
                ProtonInstallation(
                    name=proton_dir.name,
                    path=real,
                    required_runtime_appid=appid,
                    runtime_folder=folder,
                    runtime_path=runtime_path,
                )
            )
    return found


def prefix_dir_for_game(game_dir: Path, appid: str) -> Path:
    """Oyun dizininden ilgili kutuphanedeki Proton compatdata prefix dizinini hesaplar."""
    return game_dir.parents[1] / "compatdata" / appid


def is_path_in_steam_library(
    path: Path | str | None,
    libraries: Iterable[Path] | None = None,
) -> bool:
    """Verilen yolun herhangi bir Steam kutuphanesi (steamapps) icinde olup olmadigini kontrol eder."""
    if not path:
        return False
    target = Path(path).expanduser()
    try:
        resolved_target = target.resolve()
    except OSError:
        resolved_target = target

    libs = list(libraries) if libraries is not None else discover_libraries()
    for lib in libs:
        try:
            resolved_lib = lib.resolve()
        except OSError:
            resolved_lib = lib
        if resolved_target == resolved_lib or resolved_lib in resolved_target.parents:
            return True
    return False


def game_log_locations(
    prefix_dir: Path,
    game_key: str,
    use_wine: bool = False,
) -> tuple[Path, Path]:
    """Oyun log dosyasi (game.log.txt) ve TMP log klasoru (ETS2MP/ATSMP/logs) yollarini dondurur."""
    user_dir = "steamuser" if not use_wine else Path.home().name
    pfx_root = prefix_dir if use_wine else (prefix_dir / "pfx")
    base_user = pfx_root / "drive_c" / "users" / user_dir

    # Proton genelde "Documents" veya "My Documents" kullanir
    docs = base_user / "Documents"
    my_docs = base_user / "My Documents"
    docs_dir = my_docs if my_docs.exists() and not docs.exists() else docs

    if game_key == "ats":
        game_folder = "American Truck Simulator"
        mp_folder = "ATSMP"
    else:
        game_folder = "Euro Truck Simulator 2"
        mp_folder = "ETS2MP"

    return (
        docs_dir / game_folder / "game.log.txt",
        docs_dir / mp_folder / "logs",
    )
