"""XDG state dizinine rotasyonlu dosya loglama ve Qt arayuz koprusu."""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import APP_ID

LOGGER_NAME = "truckersmp_launcher"


def xdg_state_dir(home: Path | None = None) -> Path:
    """XDG_STATE_HOME altinda uygulama log/durum dizinini dondurur."""
    env_dir = os.environ.get("XDG_STATE_HOME")
    if env_dir and home is None:
        return Path(env_dir) / APP_ID
    base = home if home is not None else Path.home()
    return base / ".local" / "state" / APP_ID


def default_log_file(home: Path | None = None) -> Path:
    """Varsayilan kalici log dosyasi yolunu dondurur."""
    return xdg_state_dir(home=home) / "launcher.log"


def configure_logging(log_file: Path | None = None) -> tuple[logging.Logger, Path]:
    """Dosya loglamayi yapilandirir ve (logger, log_path) dondurur."""
    target = log_file if log_file is not None else default_log_file()
    target.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    # Ayni dosyaya cift handler eklemeyi onle
    resolved_target = target.resolve()
    has_file_handler = any(
        isinstance(h, RotatingFileHandler) and Path(h.baseFilename).resolve() == resolved_target
        for h in logger.handlers
    )
    if not has_file_handler:
        file_handler = RotatingFileHandler(
            resolved_target,
            maxBytes=2 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")
        )
        logger.addHandler(file_handler)

    return logger, resolved_target
