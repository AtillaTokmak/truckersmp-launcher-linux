"""Uygulama giris noktasi."""

from __future__ import annotations

import argparse
import sys

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from . import APP_ID, APP_NAME, ORG_NAME, __version__
from .checks import run_environment_checks
from .logging_setup import configure_logging
from .ui import LauncherWindow, PreflightDialog, load_app_icon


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
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logger, log_file = configure_logging()
    logger.info("%s v%s başlatılıyor (log: %s)", APP_NAME, __version__, log_file)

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
