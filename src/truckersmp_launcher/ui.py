"""PySide6 arayuzu: Ilk acilis kontrol ekrani, Ana Ekran ve Ayarlar sekmesi."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QSettings, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFontDatabase, QIcon
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import APP_ID, APP_NAME, ORG_NAME, __version__
from .advanced_ui import AdvancedTab
from .backend import build_install_steps, build_launch_command, find_truckersmp_cli
from .checks import CheckResult, CheckStatus, EnvironmentReport, run_environment_checks
from .config import (
    DEFAULT_GAME_OPTIONS,
    LauncherConfig,
    load_from_qsettings,
    save_to_qsettings,
)
from .steam import (
    DEFAULT_PROTON,
    DEFAULT_RENDER,
    GAMES,
    RENDER_OPTIONS,
    game_log_locations,
    is_path_in_steam_library,
)
from .updates import UpdateSnapshot, is_version_newer, suggested_temporary_branch
from .updates_ui import UpdateCheckWorker, UpdatesTab


def load_app_icon() -> QIcon:
    """Sistem tema ikonunu, yoksa paket ici SVG ikonunu yukler."""
    icon = QIcon.fromTheme(APP_ID)
    if not icon.isNull():
        return icon
    bundled = Path(__file__).resolve().parent / "assets" / f"{APP_ID}.svg"
    if bundled.is_file():
        return QIcon(str(bundled))
    return QIcon.fromTheme("applications-games")


class QtLogBridge(QObject):
    """Python logging kayitlarini Qt sinyaline donusturur."""

    message_emitted = Signal(str)


class QtSignalLogHandler(logging.Handler):
    """Logging handler'i arayuz log kutusuna baglar."""

    def __init__(self, bridge: QtLogBridge) -> None:
        super().__init__()
        self._bridge = bridge
        self.setFormatter(logging.Formatter("[%(asctime)s] [%(levelname)s] %(message)s", "%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            self._bridge.message_emitted.emit(msg)
        except RuntimeError:
            pass


_STATUS_BADGE = {
    CheckStatus.OK: ("TAMAM", "#2e7d32"),
    CheckStatus.WARNING: ("UYARI", "#b26a00"),
    CheckStatus.MISSING: ("EKSİK", "#c62828"),
}


class AboutDialog(QDialog):
    """Uygulama ve truckersmp-cli lisans/kaynak bilgileri."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - Hakkında")
        self.setWindowIcon(load_app_icon())
        self.resize(520, 300)

        layout = QVBoxLayout(self)
        info = QLabel(
            f"<h3>{APP_NAME} v{__version__}</h3>"
            "<p>Linux (native Steam + Proton) için PySide6 tabanlı TruckersMP başlatıcı arayüzü.</p>"
            "<p><b>Lisans:</b> MIT License</p>"
            "<hr>"
            "<p><b>Backend Aracı:</b> <a href='https://github.com/truckersmp-cli/truckersmp-cli'>truckersmp-cli</a><br>"
            "<b>Lisans:</b> MIT License (© 2017 lhark)<br>"
            "Bu uygulama truckersmp-cli'yi kopyalamaz veya fork'lamaz; doğrudan sistemde kurulu "
            "truckersmp-cli komutunu backend olarak çağırır.</p>"
        )
        info.setWordWrap(True)
        info.setOpenExternalLinks(True)
        layout.addWidget(info)
        layout.addStretch(1)

        close_btn = QPushButton("Kapat")
        close_btn.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(close_btn)
        layout.addLayout(row)


class PreflightDialog(QDialog):
    """Ilk acilista ve istendiginde gosterilen sistem kontrol ekrani."""

    def __init__(
        self,
        logger: logging.Logger,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.logger = logger
        self.report: EnvironmentReport | None = None
        self._install_queue: list[list[str]] = []
        self._install_proc: QProcess | None = None

        self.setWindowTitle(f"{APP_NAME} - Sistem Kontrolü")
        self.setWindowIcon(load_app_icon())
        self.resize(700, 540)

        root = QVBoxLayout(self)

        header = QLabel(
            "<b>Sistem Hazırlık Kontrolü</b><br>"
            "Oyunu başlatmak için gereken bileşenler aşağıda kontrol edildi. "
            "Eksik bir bileşen varsa yapman gereken adımlar ilgili satırda yer alır."
        )
        header.setWordWrap(True)
        root.addWidget(header)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.cards_container = QWidget()
        self.cards_layout = QVBoxLayout(self.cards_container)
        self.cards_layout.setSpacing(8)
        self.scroll.setWidget(self.cards_container)
        root.addWidget(self.scroll, 3)

        self.install_log = QPlainTextEdit(readOnly=True)
        self.install_log.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.install_log.setPlaceholderText("Kurulum çıktısı burada görünür...")
        self.install_log.setMaximumHeight(130)
        self.install_log.hide()
        root.addWidget(self.install_log, 1)

        btn_row = QHBoxLayout()
        self.recheck_btn = QPushButton("Yeniden Kontrol Et")
        self.install_cli_btn = QPushButton("truckersmp-cli Kur (PyPI)")
        self.continue_btn = QPushButton("Başlatıcıya Geç")
        self.continue_btn.setDefault(True)

        btn_row.addWidget(self.recheck_btn)
        btn_row.addWidget(self.install_cli_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(self.continue_btn)
        root.addLayout(btn_row)

        self.recheck_btn.clicked.connect(self.refresh_checks)
        self.install_cli_btn.clicked.connect(self.start_cli_install)
        self.continue_btn.clicked.connect(self.accept)

        self.refresh_checks()

    def _clear_cards(self) -> None:
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _make_card(self, item: CheckResult) -> QFrame:
        card = QFrame()
        card.setFrameShape(QFrame.Shape.StyledPanel)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        badge_text, color = _STATUS_BADGE[item.status]
        title_lbl = QLabel(
            f"<span style='color:{color}; font-weight:bold;'>[{badge_text}]</span> "
            f"<b>{item.title}</b>"
        )
        layout.addWidget(title_lbl)

        summary_lbl = QLabel(item.summary)
        summary_lbl.setWordWrap(True)
        layout.addWidget(summary_lbl)

        if item.remediation:
            rem_lbl = QLabel(f"<i>Ne yapmalısın:</i> {item.remediation}")
            rem_lbl.setWordWrap(True)
            layout.addWidget(rem_lbl)

        return card

    def refresh_checks(self) -> None:
        self.report = run_environment_checks()
        self._clear_cards()
        for result in self.report.results:
            self.cards_layout.addWidget(self._make_card(result))
            self.logger.info("Kontrol [%s] %s: %s", result.status.value.upper(), result.title, result.summary)
        self.cards_layout.addStretch(1)

        cli_missing = self.report.cli_path is None
        self.install_cli_btn.setVisible(cli_missing)
        self.install_cli_btn.setEnabled(cli_missing)

    def start_cli_install(self) -> None:
        if self._install_proc is not None and self._install_proc.state() != QProcess.ProcessState.NotRunning:
            return
        method, steps = build_install_steps()
        self._install_queue = list(steps)
        self.install_log.show()
        self.install_log.clear()
        self.install_cli_btn.setEnabled(False)
        self.recheck_btn.setEnabled(False)
        self.continue_btn.setEnabled(False)
        msg = f"truckersmp-cli PyPI'dan kuruluyor (yöntem: {method})..."
        self.install_log.appendPlainText(msg)
        self.logger.info(msg)
        self._run_next_install_step()

    def _run_next_install_step(self) -> None:
        if not self._install_queue:
            self.install_log.appendPlainText("Kurulum tamamlandı. Kontroller yenileniyor...")
            self.logger.info("truckersmp-cli kurulumu tamamlandi.")
            self.recheck_btn.setEnabled(True)
            self.continue_btn.setEnabled(True)
            self.refresh_checks()
            return

        cmd = self._install_queue.pop(0)
        self.install_log.appendPlainText(f"$ {' '.join(cmd)}")
        self.logger.info("Kurulum komutu calistiriliyor: %s", " ".join(cmd))

        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        proc.readyReadStandardOutput.connect(lambda p=proc: self._on_install_output(p))
        proc.finished.connect(self._on_install_step_finished)
        proc.errorOccurred.connect(self._on_install_error)
        self._install_proc = proc
        proc.start(cmd[0], cmd[1:])

    def _on_install_output(self, proc: QProcess) -> None:
        text = bytes(proc.readAllStandardOutput()).decode(errors="replace").rstrip()
        if text:
            self.install_log.appendPlainText(text)
            for line in text.splitlines():
                self.logger.info("[kurulum] %s", line)

    def _on_install_step_finished(self, exit_code: int, _exit_status: QProcess.ExitStatus) -> None:
        if exit_code != 0:
            err = f"Kurulum adımı hata koduyla bitti (kod {exit_code}). İnternet bağlantını ve python3-pip paketini kontrol et."
            self.install_log.appendPlainText(err)
            self.logger.error(err)
            self._install_queue.clear()
            self.install_cli_btn.setEnabled(True)
            self.recheck_btn.setEnabled(True)
            self.continue_btn.setEnabled(True)
            return
        self._run_next_install_step()

    def _on_install_error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            err = "Kurulum komutu başlatılamadı (python3 / pipx bulunamadı)."
            self.install_log.appendPlainText(err)
            self.logger.error(err)
            self._install_queue.clear()
            self.install_cli_btn.setEnabled(True)
            self.recheck_btn.setEnabled(True)
            self.continue_btn.setEnabled(True)


class PathPickerRow(QWidget):
    """Otomatik yol ipucu + elle duzenleme + Gozat + Varsayilan dugmesi iceren satir."""

    changed = Signal(str)

    def __init__(self, dialog_title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._dialog_title = dialog_title
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.edit = QLineEdit()
        self.browse_btn = QPushButton("Gözat")
        self.reset_btn = QPushButton("Varsayılan")
        layout.addWidget(self.edit, 1)
        layout.addWidget(self.browse_btn)
        layout.addWidget(self.reset_btn)

        self.browse_btn.clicked.connect(self._browse)
        self.reset_btn.clicked.connect(self._reset)
        self.edit.textChanged.connect(self.changed.emit)

    def _browse(self) -> None:
        start_dir = self.edit.text().strip() or str(Path.home())
        chosen = QFileDialog.getExistingDirectory(self, self._dialog_title, start_dir)
        if chosen:
            self.edit.setText(chosen)

    def _reset(self) -> None:
        self.edit.setText("")

    def set_value(self, value: str) -> None:
        self.edit.blockSignals(True)
        self.edit.setText(value)
        self.edit.blockSignals(False)

    def value(self) -> str:
        return self.edit.text().strip()

    def set_auto_placeholder(self, text: str) -> None:
        self.edit.setPlaceholderText(text)


class LauncherWindow(QWidget):
    """Ana TruckersMP baslatici penceresi (Ana Ekran + Ayarlar sekmeleri)."""

    def __init__(self, logger: logging.Logger, log_file: Path) -> None:
        super().__init__()
        self.logger = logger
        self.log_file = log_file
        self._syncing_ui = False

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(load_app_icon())
        self.resize(780, 560)
        self.settings = QSettings(ORG_NAME, APP_ID)
        self.config: LauncherConfig = load_from_qsettings(self.settings)
        self.report: EnvironmentReport = run_environment_checks()

        self._log_bridge = QtLogBridge(self)
        self._log_handler = QtSignalLogHandler(self._log_bridge)
        self.logger.addHandler(self._log_handler)

        root = QVBoxLayout(self)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)

        self._build_main_tab()
        self._build_settings_tab()
        self.advanced_tab = AdvancedTab(self.logger, parent=self)
        self.advanced_tab.config_changed.connect(self._on_advanced_changed)
        self.tabs.addTab(self.advanced_tab, "Gelişmiş")

        self.updates_tab = UpdatesTab(self.logger, parent=self)
        self.updates_tab.check_requested.connect(self.start_background_update_check)
        self.updates_tab.notice_changed.connect(self._on_update_notice_changed)
        self._updates_tab_index = self.tabs.addTab(self.updates_tab, "Güncellemeler")
        self._update_worker: UpdateCheckWorker | None = None
        self._latest_snapshot: UpdateSnapshot | None = None

        self._log_bridge.message_emitted.connect(self.log_view.appendPlainText)

        self.proc = self._make_process("Başlatıcı kapandı")
        self.killer = self._make_process("Kapatma komutu bitti")
        self.proc.started.connect(lambda: self.start_btn.setEnabled(False))
        self.proc.finished.connect(lambda: self.start_btn.setEnabled(True))

        self.refresh_environment()
        # Acilista arayuzu dondurmadan arka planda guncelleme kontrolu baslat
        QTimer.singleShot(250, self.start_background_update_check)

    def _build_main_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)

        self.game_combo = QComboBox()
        self.game_combo.addItems(GAMES.keys())

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Çok Oyunculu (MP)", True)
        self.mode_combo.addItem("Tek Oyunculu (SP)", False)

        self.proton_combo = QComboBox()
        self.render_combo = QComboBox()
        self.render_combo.addItems(RENDER_OPTIONS)

        form = QFormLayout()
        form.addRow("Oyun", self.game_combo)
        form.addRow("Mod", self.mode_combo)
        form.addRow("Proton", self.proton_combo)
        form.addRow("Grafik", self.render_combo)
        layout.addLayout(form)

        self.start_btn = QPushButton("Oyunu başlat")
        self.stop_btn = QPushButton("Oyunu kapat")
        self.check_btn = QPushButton("Sistem kontrolü")
        self.about_btn = QPushButton("Hakkında")

        buttons = QHBoxLayout()
        buttons.addWidget(self.start_btn, 2)
        buttons.addWidget(self.stop_btn, 1)
        buttons.addWidget(self.check_btn, 1)
        buttons.addWidget(self.about_btn)
        layout.addLayout(buttons)

        self.log_view = QPlainTextEdit(readOnly=True)
        self.log_view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.log_view.setPlaceholderText("Başlatınca çıktı ve hatalar burada görünür. Önce Steam açık olsun.")
        layout.addWidget(self.log_view, 1)

        footer = QHBoxLayout()
        self.log_path_label = QLabel(f"Log: {self.log_file}")
        self.open_launcher_log_btn = QPushButton("Launcher logları")
        self.open_game_log_btn = QPushButton("Oyun logu")
        self.open_tmp_log_btn = QPushButton("TMP logları")
        self.clear_log_btn = QPushButton("Temizle")
        footer.addWidget(self.log_path_label, 1)
        footer.addWidget(self.open_launcher_log_btn)
        footer.addWidget(self.open_game_log_btn)
        footer.addWidget(self.open_tmp_log_btn)
        footer.addWidget(self.clear_log_btn)
        layout.addLayout(footer)

        self.game_combo.currentTextChanged.connect(self._on_main_controls_changed)
        self.mode_combo.currentIndexChanged.connect(self._on_main_controls_changed)
        self.proton_combo.currentIndexChanged.connect(self._on_main_proton_changed)
        self.render_combo.currentTextChanged.connect(self._on_main_controls_changed)

        self.start_btn.clicked.connect(lambda: self.run_action(self.proc, "start"))
        self.stop_btn.clicked.connect(lambda: self.run_action(self.killer, "kill"))
        self.check_btn.clicked.connect(self.open_preflight_dialog)
        self.about_btn.clicked.connect(lambda: AboutDialog(self).exec())
        self.open_launcher_log_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.log_file.parent)))
        )
        self.open_game_log_btn.clicked.connect(self._open_game_log)
        self.open_tmp_log_btn.clicked.connect(self._open_tmp_logs)
        self.clear_log_btn.clicked.connect(self.log_view.clear)

        self.tabs.addTab(tab, "Ana Ekran")

    def _build_settings_tab(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)

        hint = QLabel(
            "Boş bırakılan yol alanları otomatik olarak Steam kütüphanelerinden bulunur. "
            "İstersen her alanı elle değiştirebilir veya <b>Varsayılan</b> ile otomatik keşfe dönebilirsin."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        # ETS2 grubu
        ets2_box = QGroupBox("Euro Truck Simulator 2 (ETS2)")
        ets2_form = QFormLayout(ets2_box)
        self.ets2_game_row = PathPickerRow("ETS2 Oyun Klasörünü Seç")
        self.ets2_prefix_row = PathPickerRow("ETS2 Prefix Klasörünü Seç")
        self.ets2_opts_edit, self.ets2_opts_row = self._make_options_row()
        self.ets2_status_lbl = QLabel()
        self.ets2_status_lbl.setWordWrap(True)
        ets2_form.addRow("Oyun klasörü", self.ets2_game_row)
        ets2_form.addRow("Prefix klasörü", self.ets2_prefix_row)
        ets2_form.addRow("Oyun parametreleri", self.ets2_opts_row)
        ets2_form.addRow("Durum", self.ets2_status_lbl)
        layout.addWidget(ets2_box)

        # ATS grubu
        ats_box = QGroupBox("American Truck Simulator (ATS)")
        ats_form = QFormLayout(ats_box)
        self.ats_game_row = PathPickerRow("ATS Oyun Klasörünü Seç")
        self.ats_prefix_row = PathPickerRow("ATS Prefix Klasörünü Seç")
        self.ats_opts_edit, self.ats_opts_row = self._make_options_row()
        self.ats_status_lbl = QLabel()
        self.ats_status_lbl.setWordWrap(True)
        ats_form.addRow("Oyun klasörü", self.ats_game_row)
        ats_form.addRow("Prefix klasörü", self.ats_prefix_row)
        ats_form.addRow("Oyun parametreleri", self.ats_opts_row)
        ats_form.addRow("Durum", self.ats_status_lbl)
        layout.addWidget(ats_box)

        # Ortak ayarlar
        common_box = QGroupBox("Ortak Ayarlar (Mod, Proton, Runtime, Grafik)")
        common_form = QFormLayout(common_box)
        self.mod_dir_row = PathPickerRow("TruckersMP Mod Klasörünü Seç")
        self.proton_dir_row = PathPickerRow("Proton Klasörünü Seç")
        self.runtime_dir_row = PathPickerRow("Steam Linux Runtime Klasörünü Seç")
        self.settings_render_combo = QComboBox()
        self.settings_render_combo.addItems(RENDER_OPTIONS)
        self.proton_status_lbl = QLabel()
        self.proton_status_lbl.setWordWrap(True)

        common_form.addRow("TruckersMP mod klasörü", self.mod_dir_row)
        common_form.addRow("Proton klasörü", self.proton_dir_row)
        common_form.addRow("Steam Linux Runtime", self.runtime_dir_row)
        common_form.addRow("Grafik modu", self.settings_render_combo)
        common_form.addRow("Proton / Runtime durumu", self.proton_status_lbl)
        layout.addWidget(common_box)

        # Alt dugmeler
        bottom = QHBoxLayout()
        self.rescan_btn = QPushButton("Kütüphaneleri Yeniden Tara")
        self.reset_all_btn = QPushButton("Tüm Ayarları Varsayılana Döndür")
        bottom.addWidget(self.rescan_btn)
        bottom.addStretch(1)
        bottom.addWidget(self.reset_all_btn)
        layout.addLayout(bottom)
        layout.addStretch(1)

        scroll.setWidget(container)
        self.tabs.addTab(scroll, "Ayarlar")

        # Sinyaller
        self.ets2_game_row.changed.connect(self._on_settings_changed)
        self.ets2_prefix_row.changed.connect(self._on_settings_changed)
        self.ets2_opts_edit.textChanged.connect(self._on_settings_changed)
        self.ats_game_row.changed.connect(self._on_settings_changed)
        self.ats_prefix_row.changed.connect(self._on_settings_changed)
        self.ats_opts_edit.textChanged.connect(self._on_settings_changed)
        self.mod_dir_row.changed.connect(self._on_settings_changed)
        self.proton_dir_row.changed.connect(self._on_settings_changed)
        self.runtime_dir_row.changed.connect(self._on_settings_changed)
        self.settings_render_combo.currentTextChanged.connect(self._on_settings_changed)
        self.rescan_btn.clicked.connect(self.refresh_environment)
        self.reset_all_btn.clicked.connect(self._reset_all_settings)

    def _make_options_row(self) -> tuple[QLineEdit, QWidget]:
        wrapper = QWidget()
        row = QHBoxLayout(wrapper)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        edit = QLineEdit()
        edit.setPlaceholderText(DEFAULT_GAME_OPTIONS)
        reset_btn = QPushButton("Varsayılan")
        reset_btn.clicked.connect(lambda: edit.setText(DEFAULT_GAME_OPTIONS))
        row.addWidget(edit, 1)
        row.addWidget(reset_btn)
        return edit, wrapper

    def closeEvent(self, event) -> None:
        if self._update_worker is not None and self._update_worker.isRunning():
            self._update_worker.quit()
            self._update_worker.wait(1000)
        self.logger.removeHandler(self._log_handler)
        super().closeEvent(event)

    def start_background_update_check(self) -> None:
        """Arka planda surum kontrolu baslatir; arayuzu dondurmez, internet yoksa sessizce gecer."""
        if self._update_worker is not None and self._update_worker.isRunning():
            return
        libs = self.report.libraries
        ets2_dir, _ = self.config.resolve_game_dir("ets2", libraries=libs)
        ats_dir, _ = self.config.resolve_game_dir("ats", libraries=libs)
        self.updates_tab.set_checking()
        worker = UpdateCheckWorker(
            ets2_dir=ets2_dir,
            ats_dir=ats_dir,
            cli_path=self.report.cli_path,
            parent=self,
        )
        worker.finished_snapshot.connect(self._on_update_check_finished)
        self._update_worker = worker
        worker.start()

    def _on_update_check_finished(self, snapshot: UpdateSnapshot) -> None:
        self._latest_snapshot = snapshot
        self.updates_tab.apply_snapshot(snapshot)
        if not snapshot.online:
            return
        if snapshot.cli_update_available:
            self.logger.info(
                "Yeni truckersmp-cli sürümü mevcut: %s -> %s (Güncellemeler sekmesinden onaylayarak kurabilirsin).",
                snapshot.installed_cli_version,
                snapshot.latest_cli_version,
            )
        if snapshot.launcher_update_available and snapshot.latest_launcher:
            self.logger.info(
                "Yeni TruckersMP Launcher sürümü mevcut: v%s -> v%s (Güncellemeler sekmesine bak).",
                snapshot.launcher_version,
                snapshot.latest_launcher.version,
            )

    def _on_update_notice_changed(self, has_notice: bool) -> None:
        self.tabs.setTabText(
            self._updates_tab_index,
            "Güncellemeler (!)" if has_notice else "Güncellemeler",
        )

    def refresh_environment(self) -> None:
        """Steam kutuphanelerini tarar, Ana Ekran ve Ayarlar alanlarini gunceller."""
        self.report = run_environment_checks()
        self._sync_ui_from_config()

    def _sync_ui_from_config(self) -> None:
        self._syncing_ui = True
        try:
            libs = self.report.libraries

            # Ana ekran kontrolleri
            if self.game_combo.findText(self.config.selected_game) >= 0:
                self.game_combo.setCurrentText(self.config.selected_game)
            self.mode_combo.setCurrentIndex(0 if self.config.multiplayer else 1)

            self.proton_combo.clear()
            for item in self.report.protons:
                self.proton_combo.addItem(item.name, str(item.path))
            resolved_proton, proton_is_manual = self.config.resolve_proton_dir(
                protons=self.report.protons, libraries=libs
            )
            if resolved_proton is not None:
                idx = self.proton_combo.findData(str(resolved_proton))
                if idx >= 0:
                    self.proton_combo.setCurrentIndex(idx)
                elif proton_is_manual:
                    self.proton_combo.addItem(f"Özel: {resolved_proton.name}", str(resolved_proton))
                    self.proton_combo.setCurrentIndex(self.proton_combo.count() - 1)

            render = self.config.render_backend if self.config.render_backend in RENDER_OPTIONS else DEFAULT_RENDER
            self.render_combo.setCurrentText(render)
            self.settings_render_combo.setCurrentText(render)

            # Ayarlar: ETS2 / ATS
            self._sync_game_settings_ui("ets2", self.ets2_game_row, self.ets2_prefix_row, self.ets2_opts_edit, self.ets2_status_lbl)
            self._sync_game_settings_ui("ats", self.ats_game_row, self.ats_prefix_row, self.ats_opts_edit, self.ats_status_lbl)

            # Ayarlar: Ortak
            mod_path, _ = self.config.resolve_mod_dir()
            self.mod_dir_row.set_value(self.config.mod_dir)
            self.mod_dir_row.set_auto_placeholder(f"Varsayılan: {mod_path}")

            self.proton_dir_row.set_value(self.config.proton_dir)
            self.proton_dir_row.set_auto_placeholder(
                f"Otomatik: {resolved_proton}" if resolved_proton else f"Otomatik ({DEFAULT_PROTON} bulunamadı)"
            )

            _, rt_folder, rt_path, _ = self.config.resolve_runtime_dir(resolved_proton, libraries=libs)
            self.runtime_dir_row.set_value(self.config.runtime_dir)
            if rt_path:
                self.runtime_dir_row.set_auto_placeholder(f"Otomatik: {rt_path}")
            elif rt_folder:
                self.runtime_dir_row.set_auto_placeholder(f"Eksik runtime: {rt_folder}")
            else:
                self.runtime_dir_row.set_auto_placeholder("Otomatik eşleşme bulunamadı")

            if resolved_proton:
                in_steam = is_path_in_steam_library(resolved_proton, libraries=libs)
                origin = "Steam kütüphanesi (--skip-update-proton zorunlu)" if in_steam else "Özel klasör"
                rt_info = str(rt_path) if rt_path else f"Eksik ({rt_folder or 'bilinmiyor'})"
                self.proton_status_lbl.setText(f"Proton kaynağı: {origin} | Runtime: {rt_info}")
            else:
                in_steam = False
                self.proton_status_lbl.setText("Proton bulunamadı.")

            self.advanced_tab.sync_from_config(
                self.config,
                proton_in_steam_library=in_steam,
                cli_path=self.report.cli_path,
            )

            sel_key = self.config.selected_game_key()
            sel_game_dir, _ = self.config.resolve_game_dir(sel_key, libraries=libs)
            sel_prefix_dir, _ = self.config.resolve_prefix_dir(sel_key, sel_game_dir)
            self.updates_tab.sync_context(
                config=self.config,
                libraries=libs,
                game_dir=sel_game_dir,
                prefix_dir=sel_prefix_dir,
                proton_dir=resolved_proton,
                runtime_dir=rt_path,
                cli_path=self.report.cli_path,
            )
        finally:
            self._syncing_ui = False

    def _sync_game_settings_ui(
        self,
        game_key: str,
        game_row: PathPickerRow,
        prefix_row: PathPickerRow,
        opts_edit: QLineEdit,
        status_lbl: QLabel,
    ) -> None:
        libs = self.report.libraries
        gs = self.config.game_settings(game_key)
        game_row.set_value(gs.game_dir)
        prefix_row.set_value(gs.prefix_dir)
        opts_edit.blockSignals(True)
        opts_edit.setText(gs.game_options)
        opts_edit.blockSignals(False)

        auto_game, _ = LauncherConfig().resolve_game_dir(game_key, libraries=libs)
        game_row.set_auto_placeholder(
            f"Otomatik: {auto_game}" if auto_game else "Otomatik: Steam kütüphanesinde bulunamadı"
        )

        resolved_game, _ = self.config.resolve_game_dir(game_key, libraries=libs)
        auto_prefix, _ = LauncherConfig().resolve_prefix_dir(game_key, resolved_game)
        prefix_row.set_auto_placeholder(
            f"Otomatik: {auto_prefix}" if auto_prefix else "Otomatik: Oyun klasörü bulunamadığı için hesaplanamadı"
        )

        if resolved_game is None:
            status_lbl.setText("Oyun bulunamadı.")
        elif is_path_in_steam_library(resolved_game, libraries=libs):
            status_lbl.setText("Steam kütüphanesinde (oyun güncellemesi Steam üzerinden yapılır).")
        else:
            status_lbl.setText("Özel oyun klasörü.")

    def _on_main_controls_changed(self) -> None:
        if self._syncing_ui:
            return
        self.config.selected_game = self.game_combo.currentText()
        self.config.multiplayer = bool(self.mode_combo.currentData())
        self.config.render_backend = self.render_combo.currentText()
        save_to_qsettings(self.settings, self.config)
        self._sync_ui_from_config()

    def _on_main_proton_changed(self) -> None:
        if self._syncing_ui:
            return
        chosen = self.proton_combo.currentData()
        if chosen:
            # Varsayilan Proton 10.0 ise bos birakip otomatikte tutabiliriz; farkli secilirse kaydet
            if self.proton_combo.currentText() == DEFAULT_PROTON and not self.config.proton_dir:
                self.config.proton_dir = ""
            else:
                self.config.proton_dir = str(chosen)
        save_to_qsettings(self.settings, self.config)
        self._sync_ui_from_config()

    def _on_settings_changed(self) -> None:
        if self._syncing_ui:
            return
        ets2 = self.config.game_settings("ets2")
        ets2.game_dir = self.ets2_game_row.value()
        ets2.prefix_dir = self.ets2_prefix_row.value()
        ets2.game_options = self.ets2_opts_edit.text().strip() or DEFAULT_GAME_OPTIONS

        ats = self.config.game_settings("ats")
        ats.game_dir = self.ats_game_row.value()
        ats.prefix_dir = self.ats_prefix_row.value()
        ats.game_options = self.ats_opts_edit.text().strip() or DEFAULT_GAME_OPTIONS

        self.config.mod_dir = self.mod_dir_row.value()
        self.config.proton_dir = self.proton_dir_row.value()
        self.config.runtime_dir = self.runtime_dir_row.value()
        self.config.render_backend = self.settings_render_combo.currentText()

        save_to_qsettings(self.settings, self.config)
        self._sync_ui_from_config()

    def _on_advanced_changed(self) -> None:
        if self._syncing_ui:
            return
        libs = self.report.libraries
        resolved_proton, _ = self.config.resolve_proton_dir(protons=self.report.protons, libraries=libs)
        in_steam = is_path_in_steam_library(resolved_proton, libraries=libs)
        self.advanced_tab.apply_to_config(self.config, proton_in_steam_library=in_steam)
        save_to_qsettings(self.settings, self.config)
        self._sync_ui_from_config()

    def _reset_all_settings(self) -> None:
        self.config.reset_all_defaults()
        save_to_qsettings(self.settings, self.config)
        self.logger.info("Tüm ayarlar varsayılana döndürüldü.")
        self._sync_ui_from_config()

    def open_preflight_dialog(self) -> None:
        dialog = PreflightDialog(self.logger, parent=self)
        dialog.exec()
        self.refresh_environment()

    def _open_game_log(self) -> None:
        key = self.config.selected_game_key()
        game_dir, _ = self.config.resolve_game_dir(key, libraries=self.report.libraries)
        prefix_dir, _ = self.config.resolve_prefix_dir(key, game_dir)
        if prefix_dir is None:
            self.logger.warning("Prefix klasörü bulunamadığı için oyun logu açılamadı.")
            return
        game_log, _ = game_log_locations(prefix_dir, key)
        target = game_log if game_log.exists() else game_log.parent
        if target.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))
        else:
            self.logger.warning("Oyun logu henüz oluşmamış: %s", game_log)

    def _open_tmp_logs(self) -> None:
        key = self.config.selected_game_key()
        game_dir, _ = self.config.resolve_game_dir(key, libraries=self.report.libraries)
        prefix_dir, _ = self.config.resolve_prefix_dir(key, game_dir)
        if prefix_dir is None:
            self.logger.warning("Prefix klasörü bulunamadığı için TMP log klasörü açılamadı.")
            return
        _, tmp_dir = game_log_locations(prefix_dir, key)
        if tmp_dir.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(tmp_dir)))
        else:
            self.logger.warning("TruckersMP log klasörü henüz oluşmamış: %s", tmp_dir)

    def _make_process(self, done_msg: str) -> QProcess:
        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        proc.readyReadStandardOutput.connect(lambda p=proc: self._handle_process_output(p))
        proc.finished.connect(
            lambda code, _status, msg=done_msg: self.logger.info("%s (kod %d).", msg, code)
        )
        proc.errorOccurred.connect(self._handle_process_error)
        return proc

    def _handle_process_output(self, proc: QProcess) -> None:
        chunk = bytes(proc.readAllStandardOutput()).decode(errors="replace").rstrip()
        if not chunk:
            return
        for line in chunk.splitlines():
            self.logger.info("[truckersmp-cli] %s", line)

    def _handle_process_error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self.logger.error(
                "truckersmp-cli başlatılamadı. 'Sistem kontrolü' ekranından kurulumu doğrula."
            )
            self.start_btn.setEnabled(True)

    def run_action(self, proc: QProcess, action: str) -> None:
        if proc.state() != QProcess.ProcessState.NotRunning:
            self.logger.warning("İşlem zaten çalışıyor, yeni istek yoksayıldı.")
            return

        cli_path = find_truckersmp_cli()
        if cli_path is None:
            self.logger.error(
                "truckersmp-cli bulunamadı. 'Sistem kontrolü' penceresinden PyPI kurulumunu yap."
            )
            return

        libs = self.report.libraries
        game_name = self.config.selected_game
        game_key = self.config.selected_game_key()
        gs = self.config.game_settings(game_key)

        game_dir, _ = self.config.resolve_game_dir(game_key, libraries=libs)
        if game_dir is None or not game_dir.is_dir():
            self.logger.error(
                "%s bulunamadı (%s). Steam'den kur veya Ayarlar sekmesinden oyun klasörünü kontrol et.",
                game_name,
                game_dir or "yol yok",
            )
            return

        # KURAL: Oyun surumu TruckersMP'nin desteklediginden yeniyse baslatmadan once uyar
        if action == "start" and self.config.multiplayer and self._latest_snapshot and self._latest_snapshot.truckersmp:
            installed_ver = (
                self._latest_snapshot.installed_ets2_version
                if game_key == "ets2"
                else self._latest_snapshot.installed_ats_version
            )
            supported_ver = (
                self._latest_snapshot.truckersmp.ets2_supported
                if game_key == "ets2"
                else self._latest_snapshot.truckersmp.ats_supported
            )
            if is_version_newer(installed_ver, supported_ver):
                branch = suggested_temporary_branch(supported_ver) or "temporary_X_Y"
                reply = QMessageBox.warning(
                    self,
                    "Oyun Sürümü Uyumsuzluğu",
                    f"Kurulu {game_name} sürümü ({installed_ver}), TruckersMP'nin şu an desteklediği "
                    f"sürümden ({supported_ver}) daha yeni.\n\n"
                    f"Çok oyunculu açılmayabilir. Steam → Kütüphane → {game_name} → Özellikler → "
                    f"Betalar bölümünden '{branch}' dalına düşürmen önerilir.\n\n"
                    "Yine de başlatmak istiyor musun?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Cancel,
                )
                if reply != QMessageBox.StandardButton.Yes:
                    self.logger.warning(
                        "Başlatma kullanıcı tarafından iptal edildi (kurulu %s > desteklenen %s).",
                        installed_ver,
                        supported_ver,
                    )
                    return

        prefix_dir, _ = self.config.resolve_prefix_dir(game_key, game_dir)
        if prefix_dir is None:
            self.logger.error("Prefix klasörü hesaplanamadı.")
            return

        proton_dir, _ = self.config.resolve_proton_dir(protons=self.report.protons, libraries=libs)
        proton_in_steam = is_path_in_steam_library(proton_dir, libraries=libs)
        runtime_dir: Path | None = None

        if self.config.runner == "proton":
            if proton_dir is None or not (proton_dir / "proton").exists():
                self.logger.error("Proton bulunamadı. Steam'den %s kur veya Ayarlar'dan seç.", DEFAULT_PROTON)
                return
            if not self.config.flatpak_steam and not self.config.disable_steamruntime:
                req_appid, rt_folder, runtime_dir, _ = self.config.resolve_runtime_dir(proton_dir, libraries=libs)
                if runtime_dir is None or not runtime_dir.is_dir():
                    detail = rt_folder or (f"appid {req_appid}" if req_appid else "bilinmeyen runtime")
                    self.logger.error(
                        "%s için Steam Linux Runtime (%s) bulunamadı. Steam > Araçlar bölümünden kur veya Ayarlar'dan seç.",
                        proton_dir.name,
                        detail,
                    )
                    return

        mod_dir, mod_is_manual = self.config.resolve_mod_dir()
        game_opts = gs.game_options.strip()
        pass_opts = game_opts if game_opts and game_opts != DEFAULT_GAME_OPTIONS else None

        cmd = build_launch_command(
            cli_path=cli_path,
            game_name=game_name,
            game_dir=game_dir,
            proton_dir=proton_dir,
            runtime_dir=runtime_dir,
            render=self.config.render_backend,
            action=action,
            prefix_dir=prefix_dir,
            mod_dir=mod_dir if mod_is_manual else None,
            game_options=pass_opts,
            multiplayer=self.config.multiplayer,
            runner=self.config.runner,
            flatpak_steam=self.config.flatpak_steam,
            native_steam_dir=self.config.native_steam_dir,
            disable_steamruntime=self.config.disable_steamruntime,
            disable_proton_overlay=self.config.disable_proton_overlay,
            use_wined3d=self.config.use_wined3d,
            activate_native_d3dcompiler_47=self.config.activate_native_d3dcompiler_47,
            discord_rich_presence=self.config.discord_rich_presence,
            wine_desktop=self.config.wine_desktop,
            wine_steam_dir=self.config.wine_steam_dir,
            check_windows_steam=self.config.check_windows_steam,
            verbose_level=self.config.verbose_level,
            cli_logfile=self.config.cli_logfile,
            cli_configfile=self.config.cli_configfile,
            steam_account=self.config.steam_account,
            download_throttle=self.config.download_throttle,
            proton_appid=self.config.proton_appid,
            skip_update_proton=self.config.skip_update_proton,
            proton_in_steam_library=proton_in_steam,
            do_not_backup_libraryfolders_vdf=self.config.do_not_backup_libraryfolders_vdf,
        )
        self.logger.info("Çalıştırılıyor: %s", " ".join(cmd))
        proc.start(cmd[0], cmd[1:])
