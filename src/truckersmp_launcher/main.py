"""Uygulama giris noktasi."""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

from . import APP_ID, APP_NAME, ORG_NAME, __version__
from .checks import run_environment_checks
from .logging_setup import configure_logging


def install_user_desktop_entry(
    home: Path | None = None,
    exec_command: str | None = None,
) -> tuple[Path, Path]:
    """
    pipx veya paket disi kurulumlar icin kullanici seviyesinde .desktop ve SVG ikon kurar.
    (desktop_path, icon_path) dondurur.
    """
    xdg_data = os.environ.get("XDG_DATA_HOME") if home is None else None
    data_root = Path(xdg_data) if xdg_data else ((home or Path.home()) / ".local" / "share")

    icon_dest = data_root / "icons" / "hicolor" / "scalable" / "apps" / f"{APP_ID}.svg"
    icon_dest.parent.mkdir(parents=True, exist_ok=True)
    bundled_svg = Path(__file__).resolve().parent / "assets" / f"{APP_ID}.svg"
    if bundled_svg.is_file():
        shutil.copy2(bundled_svg, icon_dest)

    if exec_command is None:
        found_bin = shutil.which(APP_ID)
        exec_command = found_bin if found_bin else f"{sys.executable} -m truckersmp_launcher.main"

    desktop_dest = data_root / "applications" / f"{APP_ID}.desktop"
    desktop_dest.parent.mkdir(parents=True, exist_ok=True)
    desktop_dest.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Version=1.0\n"
        f"Name={APP_NAME}\n"
        "GenericName=TruckersMP Başlatıcı\n"
        "Comment=Linux (native Steam + Proton) için TruckersMP başlatıcı arayüzü\n"
        f"Exec={exec_command}\n"
        f"Icon={APP_ID}\n"
        "Terminal=false\n"
        "Categories=Game;\n"
        "Keywords=ETS2;ATS;TruckersMP;Steam;Proton;\n"
        "StartupNotify=true\n"
        f"StartupWMClass={APP_ID}\n",
        encoding="utf-8",
    )
    return desktop_dest, icon_dest


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog=APP_ID,
        description="Linux (Fedora KDE) için truckersmp-cli PySide6 arayüzü",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Başlatıcıdan önce sistem kontrol ekranını zorunlu aç",
    )
    parser.add_argument(
        "--install-desktop",
        action="store_true",
        help="pipx/kullanıcı kurulumları için uygulama menüsü (.desktop) ve ikonu kur",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.install_desktop:
        desktop_path, icon_path = install_user_desktop_entry()
        print(f"Masaüstü kısayolu kuruldu: {desktop_path}")
        print(f"İkon kuruldu: {icon_path}")
        return 0

    logger, log_file = configure_logging()
    logger.info("%s v%s başlatılıyor (log: %s)", APP_NAME, __version__, log_file)

    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from .ui import LauncherWindow, PreflightDialog, load_app_icon

    app = QApplication(sys.argv)
    app.setApplicationName(APP_ID)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setDesktopFileName(APP_ID)
    app.setWindowIcon(load_app_icon())

    settings = QSettings(ORG_NAME, APP_ID)
    first_run = not settings.value("onboarding/completed", False, type=bool)
    initial_report = run_environment_checks()

    if args.check or first_run or initial_report.has_missing:
        dialog = PreflightDialog(logger)
        dialog.exec()
        settings.setValue("onboarding/completed", True)

    window = LauncherWindow(logger=logger, log_file=log_file)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
