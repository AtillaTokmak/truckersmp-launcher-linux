"""Ilk acilis ve sistem durumu kontrolleri (Steam, oyun, Proton, runtime, truckersmp-cli)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable

from .backend import find_truckersmp_cli, is_steam_running
from .steam import (
    DEFAULT_PROTON,
    ProtonInstallation,
    discover_games,
    discover_libraries,
    discover_protons,
    find_steam_root,
)


class CheckStatus(Enum):
    OK = "ok"
    WARNING = "warning"
    MISSING = "missing"


@dataclass(frozen=True)
class CheckResult:
    key: str
    title: str
    status: CheckStatus
    summary: str
    remediation: str = ""


@dataclass(frozen=True)
class EnvironmentReport:
    results: list[CheckResult]
    libraries: list[Path]
    games: dict[str, Path]
    protons: list[ProtonInstallation]
    cli_path: Path | None

    @property
    def has_missing(self) -> bool:
        return any(r.status == CheckStatus.MISSING for r in self.results)

    @property
    def all_ready(self) -> bool:
        return not self.has_missing


def run_environment_checks(
    *,
    home: Path | None = None,
    steam_root: Path | None = None,
    cli_finder: Callable[[], Path | None] | None = None,
    steam_running_checker: Callable[[], bool] = is_steam_running,
) -> EnvironmentReport:
    """Tum gerekli bilesenleri kontrol eder ve ayrintili rapor dondurur."""
    results: list[CheckResult] = []

    detected_steam = steam_root if steam_root is not None else find_steam_root(home=home)
    libs = discover_libraries(steam_root=detected_steam, home=home) if detected_steam else []

    # 1. Steam kontrolu
    if not detected_steam or not libs:
        results.append(
            CheckResult(
                key="steam",
                title="Steam",
                status=CheckStatus.MISSING,
                summary="Native Steam kurulumu veya steamapps klasoru bulunamadi.",
                remediation=(
                    "Fedora'da RPM Fusion depolarini etkinlestirip native Steam'i kur "
                    "(sudo dnf install steam) ve Steam'i en az bir kez acip giris yap."
                ),
            )
        )
    else:
        running = steam_running_checker()
        lib_text = f"{len(libs)} kutuphane bulundu ({', '.join(str(p.parent) for p in libs)})."
        if running:
            results.append(
                CheckResult(
                    key="steam",
                    title="Steam",
                    status=CheckStatus.OK,
                    summary=f"Steam hazir ve calisiyor. {lib_text}",
                )
            )
        else:
            results.append(
                CheckResult(
                    key="steam",
                    title="Steam",
                    status=CheckStatus.WARNING,
                    summary=f"Steam kurulu ancak su an calismiyor. {lib_text}",
                    remediation="Oyunu baslatmadan once Steam istemcisini ac.",
                )
            )

    # 2. Oyun kontrolu (ETS2 / ATS)
    games = discover_games(libraries=libs) if libs else {}
    if not games:
        results.append(
            CheckResult(
                key="game",
                title="Oyun (ETS2 / ATS)",
                status=CheckStatus.MISSING,
                summary="Euro Truck Simulator 2 veya American Truck Simulator bulunamadi.",
                remediation=(
                    "Steam uzerinden Euro Truck Simulator 2 (veya American Truck Simulator) kur. "
                    "Oyun ikinci bir diskteyse diskin bagli (mount) oldugundan emin ol."
                ),
            )
        )
    else:
        found_str = ", ".join(f"{name} ({path})" for name, path in games.items())
        results.append(
            CheckResult(
                key="game",
                title="Oyun (ETS2 / ATS)",
                status=CheckStatus.OK,
                summary=f"Bulundu: {found_str}",
            )
        )

    # 3. Proton kontrolu
    protons = discover_protons(libraries=libs) if libs else []
    if not protons:
        results.append(
            CheckResult(
                key="proton",
                title="Proton",
                status=CheckStatus.MISSING,
                summary="Gecerli bir Proton kurulumu bulunamadi.",
                remediation=(
                    f"Steam Kutuphanesi > Araclar bolumunden {DEFAULT_PROTON} "
                    "(veya guncel bir Proton surumu) indirip kur."
                ),
            )
        )
    else:
        names = ", ".join(p.name for p in protons)
        results.append(
            CheckResult(
                key="proton",
                title="Proton",
                status=CheckStatus.OK,
                summary=f"{len(protons)} surum bulundu: {names}",
            )
        )

    # 4. Steam Linux Runtime kontrolu
    if not protons:
        results.append(
            CheckResult(
                key="runtime",
                title="Steam Linux Runtime",
                status=CheckStatus.MISSING,
                summary="Proton bulunamadigi icin runtime eslestirmesi yapilamadi.",
                remediation=(
                    "Once Steam'den Proton kur; Steam ilgili Steam Linux Runtime aracini "
                    "otomatik veya Araclar bolumunden kurmana izin verir."
                ),
            )
        )
    else:
        matched = [p for p in protons if p.runtime_path is not None]
        missing_rt = [p for p in protons if p.runtime_path is None]
        if not matched:
            needed = sorted({p.runtime_folder or f"appid:{p.required_runtime_appid or '?'}" for p in missing_rt})
            results.append(
                CheckResult(
                    key="runtime",
                    title="Steam Linux Runtime",
                    status=CheckStatus.MISSING,
                    summary="Bulunan Proton surumleri icin gereken Steam Linux Runtime kurulu degil.",
                    remediation=(
                        "Steam Kutuphanesi > Araclar bolumunden su runtime paketini kur: "
                        + ", ".join(needed)
                    ),
                )
            )
        elif missing_rt:
            ok_str = ", ".join(f"{p.name} -> {p.runtime_folder}" for p in matched)
            miss_str = ", ".join(
                f"{p.name} ({p.runtime_folder or p.required_runtime_appid or 'bilinmiyor'})"
                for p in missing_rt
            )
            results.append(
                CheckResult(
                    key="runtime",
                    title="Steam Linux Runtime",
                    status=CheckStatus.WARNING,
                    summary=f"Hazir: {ok_str}. Eksik runtime: {miss_str}.",
                    remediation=(
                        "Eksik Proton surumlerini kullanmak istersen Steam > Araclar "
                        "bolumunden ilgili Steam Linux Runtime aracini kur."
                    ),
                )
            )
        else:
            ok_str = ", ".join(f"{p.name} -> {p.runtime_folder}" for p in matched)
            results.append(
                CheckResult(
                    key="runtime",
                    title="Steam Linux Runtime",
                    status=CheckStatus.OK,
                    summary=f"Tum Proton surumleri icin runtime hazir: {ok_str}",
                )
            )

    # 5. truckersmp-cli kontrolu
    cli_path = cli_finder() if cli_finder is not None else find_truckersmp_cli(home=home)
    if cli_path is None:
        results.append(
            CheckResult(
                key="truckersmp_cli",
                title="truckersmp-cli",
                status=CheckStatus.MISSING,
                summary="truckersmp-cli bulunamadi.",
                remediation=(
                    "Asagidaki 'truckersmp-cli Kur (PyPI)' dugmesine basarak otomatik "
                    "kurabilir ya da terminalde 'pipx install truckersmp-cli' calistirabilirsin."
                ),
            )
        )
    else:
        results.append(
            CheckResult(
                key="truckersmp_cli",
                title="truckersmp-cli",
                status=CheckStatus.OK,
                summary=f"Bulundu: {cli_path}",
            )
        )

    return EnvironmentReport(
        results=results,
        libraries=libs,
        games=games,
        protons=protons,
        cli_path=cli_path,
    )
