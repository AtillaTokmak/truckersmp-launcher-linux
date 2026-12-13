"""Guncellemeler sekmesi ve arka plan surum kontrol iscisi (QThread)."""

from __future__ import annotations

import logging
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFontDatabase
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from . import GITHUB_REPO, __version__
from .backend import build_install_steps, build_launch_command, find_truckersmp_cli, managed_venv_dir
from .config import LauncherConfig
from .steam import is_path_in_steam_library
from .terminal import launch_in_terminal
from .updates import (
    UpdateSnapshot,
    collect_update_snapshot,
    suggested_temporary_branch,
)


class UpdateCheckWorker(QThread):
    """Arayuzu dondurmadan arka planda guncelleme kontrolu yapar."""

    finished_snapshot = Signal(object)

    def __init__(
        self,
        *,
        ets2_dir: Path | None,
        ats_dir: Path | None,
        cli_path: Path | None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._ets2_dir = ets2_dir
        self._ats_dir = ats_dir
        self._cli_path = cli_path

    def run(self) -> None:
        snapshot = collect_update_snapshot(
            ets2_dir=self._ets2_dir,
            ats_dir=self._ats_dir,
            cli_path=self._cli_path,
        )
        self.finished_snapshot.emit(snapshot)


def build_cli_upgrade_command(cli_path: Path | None) -> tuple[str, list[list[str]]]:
    """Kurulu truckersmp-cli yontemine gore yukseltme komutunu belirler."""
    if cli_path is None:
        return build_install_steps()
    path_str = str(cli_path)
    venv_bin = managed_venv_dir() / "bin" / "python"
    if str(managed_venv_dir()) in path_str and venv_bin.is_file():
        return ("venv", [[str(venv_bin), "-m", "pip", "install", "--upgrade", "truckersmp-cli"]])
    pipx = shutil.which("pipx")
    if pipx and "pipx" in path_str:
        return ("pipx", [[pipx, "upgrade", "truckersmp-cli"]])
    # Kullanici ~/.local/bin pip kurulumu ise --user ile yukseltme yerine guvenli venv veya pip
    if "/.local/bin/" in path_str:
        return ("pip-user", [[sys.executable, "-m", "pip", "install", "--user", "--upgrade", "truckersmp-cli"]])
    return build_install_steps()


class UpdatesTab(QScrollArea):
    """Oyun, TruckersMP dosyaları, truckersmp-cli ve Launcher icin ayri guncelleme sekmesi."""

    notice_changed = Signal(bool)
    check_requested = Signal()

    def __init__(self, logger: logging.Logger, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.logger = logger
        self.snapshot: UpdateSnapshot | None = None
        self._cli_proc: QProcess | None = None
        self._cli_queue: list[list[str]] = []
        self._config: LauncherConfig | None = None
        self._libraries: list[Path] = []
        self._resolved_game_dir: Path | None = None
        self._resolved_proton_dir: Path | None = None
        self._resolved_runtime_dir: Path | None = None
        self._resolved_prefix_dir: Path | None = None
        self._cli_path: Path | None = None

        self.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)

        # Ust durum cubugu
        top_row = QHBoxLayout()
        self.status_lbl = QLabel("Güncelleme durumu henüz kontrol edilmedi.")
        self.status_lbl.setWordWrap(True)
        self.check_now_btn = QPushButton("Şimdi Kontrol Et")
        self.check_now_btn.clicked.connect(self.check_requested.emit)
        top_row.addWidget(self.status_lbl, 1)
        top_row.addWidget(self.check_now_btn)
        layout.addLayout(top_row)

        # 1. Oyun (ETS2 / ATS)
        game_box = QGroupBox("1. Oyun Güncelleme / Sürüm Düşürme (ETS2 / ATS)")
        game_layout = QVBoxLayout(game_box)
        self.game_ver_lbl = QLabel("Oyun sürümü kontrol ediliyor...")
        self.game_ver_lbl.setWordWrap(True)
        self.steam_guide_lbl = QLabel()
        self.steam_guide_lbl.setWordWrap(True)
        game_layout.addWidget(self.game_ver_lbl)
        game_layout.addWidget(self.steam_guide_lbl)

        beta_row = QHBoxLayout()
        self.beta_edit = QLineEdit()
        self.beta_edit.setPlaceholderText("Opsiyonel --beta dalı (örn. temporary_1_62)")
        self.steamcmd_update_btn = QPushButton("SteamCMD ile Güncelle (update)")
        self.steamcmd_downgrade_btn = QPushButton("SteamCMD ile Sürüm Düşür (downgrade)")
        beta_row.addWidget(self.beta_edit, 1)
        beta_row.addWidget(self.steamcmd_update_btn)
        beta_row.addWidget(self.steamcmd_downgrade_btn)
        game_layout.addLayout(beta_row)
        layout.addWidget(game_box)

        # 2. TruckersMP Mod Dosyalari
        tmp_box = QGroupBox("2. TruckersMP Mod Dosyaları")
        tmp_layout = QVBoxLayout(tmp_box)
        self.tmp_info_lbl = QLabel("TruckersMP sürümü kontrol ediliyor...")
        self.tmp_info_lbl.setWordWrap(True)
        tmp_layout.addWidget(self.tmp_info_lbl)
        layout.addWidget(tmp_box)

        # 3. truckersmp-cli
        cli_box = QGroupBox("3. truckersmp-cli (Backend)")
        cli_layout = QVBoxLayout(cli_box)
        cli_row = QHBoxLayout()
        self.cli_info_lbl = QLabel("truckersmp-cli sürümü kontrol ediliyor...")
        self.cli_info_lbl.setWordWrap(True)
        self.cli_upgrade_btn = QPushButton("truckersmp-cli Güncelle (PyPI)")
        cli_row.addWidget(self.cli_info_lbl, 1)
        cli_row.addWidget(self.cli_upgrade_btn)
        cli_layout.addLayout(cli_row)

        self.cli_upgrade_log = QPlainTextEdit(readOnly=True)
        self.cli_upgrade_log.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.cli_upgrade_log.setMaximumHeight(110)
        self.cli_upgrade_log.hide()
        cli_layout.addWidget(self.cli_upgrade_log)
        layout.addWidget(cli_box)

        # 4. TruckersMP Launcher (Kendisi)
        launcher_box = QGroupBox("4. TruckersMP Launcher (Bu Uygulama)")
        launcher_row = QHBoxLayout(launcher_box)
        self.launcher_info_lbl = QLabel(f"Kurulu sürüm: v{__version__}")
        self.launcher_info_lbl.setWordWrap(True)
        self.open_releases_btn = QPushButton("GitHub Releases Sayfasını Aç")
        launcher_row.addWidget(self.launcher_info_lbl, 1)
        launcher_row.addWidget(self.open_releases_btn)
        layout.addWidget(launcher_box)

        layout.addStretch(1)
        self.setWidget(container)

        self.steamcmd_update_btn.clicked.connect(lambda: self._run_steamcmd("update"))
        self.steamcmd_downgrade_btn.clicked.connect(lambda: self._run_steamcmd("downgrade"))
        self.cli_upgrade_btn.clicked.connect(self._start_cli_upgrade)
        self.open_releases_btn.clicked.connect(self._open_releases_page)

    def set_checking(self) -> None:
        self.check_now_btn.setEnabled(False)
        self.status_lbl.setText("Arka planda güncellemeler kontrol ediliyor...")

    def sync_context(
        self,
        *,
        config: LauncherConfig,
        libraries: list[Path],
        game_dir: Path | None,
        prefix_dir: Path | None,
        proton_dir: Path | None,
        runtime_dir: Path | None,
        cli_path: Path | None,
    ) -> None:
        self._config = config
        self._libraries = libraries
        self._resolved_game_dir = game_dir
        self._resolved_prefix_dir = prefix_dir
        self._resolved_proton_dir = proton_dir
        self._resolved_runtime_dir = runtime_dir
        self._cli_path = cli_path
        self._refresh_display()

    def apply_snapshot(self, snapshot: UpdateSnapshot) -> None:
        self.snapshot = snapshot
        self.check_now_btn.setEnabled(True)
        if not snapshot.online:
            self.status_lbl.setText("İnternet bağlantısı yok veya sunuculara ulaşılamadı (sessizce geçildi).")
        elif snapshot.has_any_notice:
            self.status_lbl.setText(
                "<b>Dikkat / Güncelleme mevcut:</b> Onayın olmadan hiçbir kurulum yapılmaz; ayrıntılar aşağıda."
            )
        else:
            self.status_lbl.setText("Tüm kontrol edilen bileşenler güncel ve uyumlu.")
        self.notice_changed.emit(snapshot.has_any_notice)
        self._refresh_display()

    def _refresh_display(self) -> None:
        cfg = self._config
        snap = self.snapshot
        game_key = cfg.selected_game_key() if cfg else "ets2"
        game_name = cfg.selected_game if cfg else "Euro Truck Simulator 2"

        # 1. Oyun bolumu
        in_steam = is_path_in_steam_library(self._resolved_game_dir, libraries=self._libraries)
        installed_ver = None
        supported_ver = None
        if snap is not None:
            installed_ver = snap.installed_ets2_version if game_key == "ets2" else snap.installed_ats_version
            if snap.truckersmp:
                supported_ver = snap.truckersmp.ets2_supported if game_key == "ets2" else snap.truckersmp.ats_supported

        branch_hint = suggested_temporary_branch(supported_ver) or "temporary_X_Y"
        ver_parts = [f"<b>{game_name}</b>"]
        ver_parts.append(f"Kurulu: <code>{installed_ver or 'bilinmiyor'}</code>")
        ver_parts.append(f"TruckersMP desteklenen: <code>{supported_ver or 'çevrimdışı'}</code>")
        if snap and ((game_key == "ets2" and snap.ets2_newer_than_supported) or (game_key == "ats" and snap.ats_newer_than_supported)):
            ver_parts.append("<span style='color:#c62828; font-weight:bold;'>UYARI: Kurulu oyun sürümü TruckersMP'den daha yeni!</span>")
        self.game_ver_lbl.setText(" | ".join(ver_parts))

        if self._resolved_game_dir is None or in_steam:
            # KURAL: Steam kutuphanesindeki oyun klasorunde SteamCMD update/downgrade KAPALI
            self.steamcmd_update_btn.setEnabled(False)
            self.steamcmd_downgrade_btn.setEnabled(False)
            self.beta_edit.setEnabled(False)
            self.steam_guide_lbl.setText(
                "<b>SteamCMD kapalı (Oyun klasörü Steam kütüphanesinde):</b><br>"
                "• <b>Güncellemek için:</b> Steam istemcisini aç, Kütüphane'den oyunu doğrudan Steam ile güncelle.<br>"
                f"• <b>Sürüm düşürmek (downgrade) için:</b> Steam → Kütüphane → {game_name} → Sağ tık → "
                f"<i>Özellikler → Betalar → Beta Katılımı</i> listesinden <code>{branch_hint}</code> dalını seç.<br>"
                "<i>Not: SteamCMD yalnızca Ayarlar sekmesinden Steam kütüphanesi dışında ayrı bir oyun klasörü "
                "belirlenirse etkinleşir.</i>"
            )
        else:
            self.steamcmd_update_btn.setEnabled(True)
            self.steamcmd_downgrade_btn.setEnabled(True)
            self.beta_edit.setEnabled(True)
            self.steam_guide_lbl.setText(
                f"Ayrı oyun klasörü algılandı (<code>{self._resolved_game_dir}</code>). "
                "SteamCMD işlemleri Steam'i kapatır ve gerçek bir terminalde giriş yaptırır "
                "(şifre/Steam Guard kaydedilmez ve loglanmaz)."
            )

        # 2. TruckersMP Mod Dosyalari
        mod_path, _ = cfg.resolve_mod_dir() if cfg else (Path("~/.local/share/truckersmp-cli/TruckersMP"), False)
        if snap and snap.truckersmp:
            self.tmp_info_lbl.setText(
                f"TruckersMP istemci sürümü: <code>{snap.truckersmp.client_version}</code> | "
                f"ETS2 desteklenen: <code>{snap.truckersmp.ets2_supported}</code> | "
                f"ATS desteklenen: <code>{snap.truckersmp.ats_supported}</code><br>"
                f"Mod klasörü: <code>{mod_path}</code><br>"
                "<i>Not: Çok oyunculu modda 'Oyunu başlat' dediğinde truckersmp-cli mod dosyalarını otomatik günceller.</i>"
            )
        else:
            self.tmp_info_lbl.setText(
                f"Mod klasörü: <code>{mod_path}</code> — Uzak sürüm bilgisi alınamadı (çevrimdışı)."
            )

        # 3. truckersmp-cli
        if snap:
            cur = snap.installed_cli_version or "bulunamadı"
            lat = snap.latest_cli_version or "kontrol edilemedi"
            if snap.cli_update_available:
                self.cli_info_lbl.setText(
                    f"Kurulu: <code>{cur}</code> → PyPI son sürüm: <code>{lat}</code> "
                    "<b style='color:#2e7d32;'>(Yeni sürüm mevcut!)</b>"
                )
            else:
                self.cli_info_lbl.setText(f"Kurulu: <code>{cur}</code> | PyPI son sürüm: <code>{lat}</code>")

        # 4. Launcher kendisi
        if snap and snap.latest_launcher:
            if snap.launcher_update_available:
                self.launcher_info_lbl.setText(
                    f"Kurulu: <code>v{snap.launcher_version}</code> → GitHub son sürüm: "
                    f"<code>v{snap.latest_launcher.version}</code> <b style='color:#2e7d32;'>(Yeni sürüm mevcut!)</b>"
                )
            else:
                self.launcher_info_lbl.setText(
                    f"Kurulu: <code>v{snap.launcher_version}</code> | GitHub son sürüm: "
                    f"<code>v{snap.latest_launcher.version}</code> (Güncel)"
                )
        else:
            self.launcher_info_lbl.setText(
                f"Kurulu: <code>v{__version__}</code> | GitHub Releases: yayınlanmış sürüm bulunamadı veya çevrimdışı."
            )

    def _open_releases_page(self) -> None:
        url = (
            self.snapshot.latest_launcher.html_url
            if self.snapshot and self.snapshot.latest_launcher
            else f"https://github.com/{GITHUB_REPO}/releases"
        )
        QDesktopServices.openUrl(QUrl(url))

    def _run_steamcmd(self, action: str) -> None:
        if self._config is None or self._resolved_game_dir is None:
            return
        # Cift guvenlik: Steam kutuphanesindeki oyun klasorunde asla calisma
        if is_path_in_steam_library(self._resolved_game_dir, libraries=self._libraries):
            QMessageBox.warning(
                self,
                "SteamCMD Engellendi",
                "Oyun klasörü Steam kütüphanesinde olduğu için SteamCMD kapalıdır. "
                "Lütfen Steam istemcisini kullan.",
            )
            return

        cli_path = find_truckersmp_cli()
        if cli_path is None:
            QMessageBox.warning(self, "truckersmp-cli Eksik", "Önce truckersmp-cli kurulumunu tamamla.")
            return

        reply = QMessageBox.warning(
            self,
            "SteamCMD Onayı",
            "Bu işlem SteamCMD kullanacaktır:\n\n"
            "1. Çalışan Steam istemcisi otomatik olarak KAPATILACAKTIR.\n"
            "2. Steam girişi (şifre ve Steam Guard kodu) gerçek bir terminal penceresinde yapılacaktır.\n"
            "3. Şifre ve Guard kodun bu uygulama tarafından ASLA kaydedilmez ve loglara yazılmaz.\n\n"
            "Devam etmek istiyor musun?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        proton_in_steam = is_path_in_steam_library(self._resolved_proton_dir, libraries=self._libraries)
        mod_dir, mod_is_manual = self._config.resolve_mod_dir()

        cmd = build_launch_command(
            cli_path=cli_path,
            game_name=self._config.selected_game,
            game_dir=self._resolved_game_dir,
            proton_dir=self._resolved_proton_dir,
            runtime_dir=self._resolved_runtime_dir,
            render=self._config.render_backend,
            action=action,
            prefix_dir=self._resolved_prefix_dir,
            mod_dir=mod_dir if mod_is_manual else None,
            multiplayer=self._config.multiplayer,
            runner=self._config.runner,
            flatpak_steam=self._config.flatpak_steam,
            native_steam_dir=self._config.native_steam_dir,
            disable_steamruntime=self._config.disable_steamruntime,
            disable_proton_overlay=self._config.disable_proton_overlay,
            verbose_level=self._config.verbose_level,
            cli_configfile=self._config.cli_configfile,
            steam_account=self._config.steam_account,
            beta=self.beta_edit.text().strip(),
            download_throttle=self._config.download_throttle,
            proton_appid=self._config.proton_appid,
            skip_update_proton=self._config.skip_update_proton,
            proton_in_steam_library=proton_in_steam,
            do_not_backup_libraryfolders_vdf=self._config.do_not_backup_libraryfolders_vdf,
        )
        self.logger.info("SteamCMD gerçek terminalde başlatılıyor (%s).", action)
        if not launch_in_terminal(cmd):
            QMessageBox.critical(
                self,
                "Terminal Bulunamadı",
                "Sistemde desteklenen bir terminal emülatörü (konsole, kitty, alacritty, gnome-terminal, xterm) bulunamadı.",
            )

    def _start_cli_upgrade(self) -> None:
        if self._cli_proc is not None and self._cli_proc.state() != QProcess.ProcessState.NotRunning:
            return
        reply = QMessageBox.question(
            self,
            "truckersmp-cli Güncelleme Onayı",
            "truckersmp-cli PyPI üzerinden güncellensin mi?",
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        method, steps = build_cli_upgrade_command(self._cli_path)
        self._cli_queue = list(steps)
        self.cli_upgrade_log.show()
        self.cli_upgrade_log.clear()
        self.cli_upgrade_btn.setEnabled(False)
        self.cli_upgrade_log.appendPlainText(f"truckersmp-cli güncelleniyor (yöntem: {method})...")
        self.logger.info("truckersmp-cli güncellemesi başlatıldı (yöntem: %s).", method)
        self._run_next_cli_step()

    def _run_next_cli_step(self) -> None:
        if not self._cli_queue:
            self.cli_upgrade_log.appendPlainText("Güncelleme tamamlandı. Sürümler yenileniyor...")
            self.cli_upgrade_btn.setEnabled(True)
            self.check_requested.emit()
            return
        cmd = self._cli_queue.pop(0)
        self.cli_upgrade_log.appendPlainText(f"$ {' '.join(cmd)}")
        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        proc.readyReadStandardOutput.connect(
            lambda p=proc: self.cli_upgrade_log.appendPlainText(
                bytes(p.readAllStandardOutput()).decode(errors="replace").rstrip()
            )
        )
        proc.finished.connect(self._on_cli_step_finished)
        self._cli_proc = proc
        proc.start(cmd[0], cmd[1:])

    def _on_cli_step_finished(self, code: int, _status: QProcess.ExitStatus) -> None:
        if code != 0:
            self.cli_upgrade_log.appendPlainText(f"Güncelleme hata koduyla bitti (kod {code}).")
            self.logger.error("truckersmp-cli güncellemesi başarısız (kod %d).", code)
            self._cli_queue.clear()
            self.cli_upgrade_btn.setEnabled(True)
            return
        self._run_next_cli_step()
