"""Gelismis sekmesi ve Ucuncu Parti Programlar (truckersmp-cli.conf) arayuz bilesenleri."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .backend import is_cli_package_managed
from .conf_manager import (
    ThirdPartyProgram,
    VALID_SCOPES,
    default_truckersmp_conf_path,
    delete_thirdparty_program,
    read_thirdparty_programs,
    trucksbook_template,
    trucky_template,
    upsert_thirdparty_program,
)
from .config import LauncherConfig


class ThirdPartyProgramDialog(QDialog):
    """[thirdparty.*] program ekleme/duzenleme penceresi."""

    def __init__(
        self,
        program: ThirdPartyProgram | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Üçüncü Parti Program")
        self.resize(520, 260)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.name_edit = QLineEdit(program.name if program else "")
        self.name_edit.setPlaceholderText("örn. trucksbook, trucky")

        self.scope_combo = QComboBox()
        scope_labels = {
            "all": "Tüm oyun modları (all)",
            "ets2mp": "Yalnızca ETS2 MP (ets2mp)",
            "ets2": "Yalnızca ETS2 SP (ets2)",
            "atsmp": "Yalnızca ATS MP (atsmp)",
            "ats": "Yalnızca ATS SP (ats)",
        }
        for key in VALID_SCOPES:
            self.scope_combo.addItem(scope_labels[key], key)
        if program:
            idx = self.scope_combo.findData(program.scope)
            if idx >= 0:
                self.scope_combo.setCurrentIndex(idx)

        exe_row = QHBoxLayout()
        self.exe_edit = QLineEdit(program.executable if program else "")
        self.exe_edit.setPlaceholderText(r"/yol/program.exe veya C:\Program Files (x86)\...\app.exe")
        browse_btn = QPushButton("Gözat")
        browse_btn.clicked.connect(self._browse_exe)
        exe_row.addWidget(self.exe_edit, 1)
        exe_row.addWidget(browse_btn)

        self.wait_spin = QSpinBox()
        self.wait_spin.setRange(0, 600)
        self.wait_spin.setSuffix(" sn")
        self.wait_spin.setValue(program.wait if program else 0)

        self.rp_check = QCheckBox("Discord Rich Presence istiyor (wants-rich-presence)")
        self.rp_check.setChecked(program.wants_rich_presence if program else False)

        form.addRow("Program adı", self.name_edit)
        form.addRow("Kapsam", self.scope_combo)
        form.addRow("Çalıştırılabilir (.exe)", exe_row)
        form.addRow("Başlatma beklemesi", self.wait_spin)
        form.addRow("", self.rp_check)
        layout.addLayout(form)

        note = QLabel(
            "Not: Yol Unix mutlak yolu (/home/...), $XDG_DATA_HOME/truckersmp-cli/ "
            "göreli yolu veya prefix içi Windows yolu (C:\\...) olabilir."
        )
        note.setWordWrap(True)
        layout.addWidget(note)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel_btn = QPushButton("İptal")
        save_btn = QPushButton("Kaydet")
        save_btn.setDefault(True)
        cancel_btn.clicked.connect(self.reject)
        save_btn.clicked.connect(self._validate_and_accept)
        btns.addWidget(cancel_btn)
        btns.addWidget(save_btn)
        layout.addLayout(btns)

    def _browse_exe(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self, "Çalıştırılabilir Dosyayı Seç", str(Path.home())
        )
        if chosen:
            self.exe_edit.setText(chosen)

    def _validate_and_accept(self) -> None:
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "Eksik Bilgi", "Program adı boş olamaz.")
            return
        if "." in self.name_edit.text().strip():
            QMessageBox.warning(self, "Geçersiz Ad", "Program adında nokta (.) kullanılamaz.")
            return
        if not self.exe_edit.text().strip():
            QMessageBox.warning(self, "Eksik Bilgi", "Çalıştırılabilir dosya yolu boş olamaz.")
            return
        self.accept()

    def result_program(self) -> ThirdPartyProgram:
        return ThirdPartyProgram(
            name=self.name_edit.text().strip(),
            scope=str(self.scope_combo.currentData()),
            executable=self.exe_edit.text().strip(),
            wait=int(self.wait_spin.value()),
            wants_rich_presence=self.rp_check.isChecked(),
        )


class AdvancedTab(QScrollArea):
    """Gelismis truckersmp-cli secenekleri ve Ucuncu Parti Programlar sekmesi."""

    config_changed = Signal()

    def __init__(self, logger: logging.Logger, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.logger = logger
        self._syncing = False
        self._active_conf_path = default_truckersmp_conf_path()
        self._programs: list[ThirdPartyProgram] = []

        self.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)

        # 1. Ucuncu Parti Programlar (truckersmp-cli.conf)
        tp_box = QGroupBox("Üçüncü Parti Programlar (truckersmp-cli.conf)")
        tp_layout = QVBoxLayout(tp_box)
        self.conf_path_lbl = QLabel()
        self.conf_path_lbl.setWordWrap(True)
        tp_layout.addWidget(self.conf_path_lbl)

        self.tp_list = QListWidget()
        self.tp_list.setMaximumHeight(130)
        tp_layout.addWidget(self.tp_list)

        tp_btns = QHBoxLayout()
        self.tp_add_btn = QPushButton("Ekle")
        self.tp_edit_btn = QPushButton("Düzenle")
        self.tp_del_btn = QPushButton("Sil")
        self.tp_trucksbook_btn = QPushButton("TrucksBook Şablonu")
        self.tp_trucky_btn = QPushButton("Trucky Şablonu")
        for btn in (
            self.tp_add_btn,
            self.tp_edit_btn,
            self.tp_del_btn,
            self.tp_trucksbook_btn,
            self.tp_trucky_btn,
        ):
            tp_btns.addWidget(btn)
        tp_btns.addStretch(1)
        tp_layout.addLayout(tp_btns)
        layout.addWidget(tp_box)

        # 2. Calistirici ve Steam Modu
        runner_box = QGroupBox("Çalıştırıcı ve Steam Modu")
        runner_form = QFormLayout(runner_box)
        self.runner_combo = QComboBox()
        self.runner_combo.addItem("Proton (Önerilen / Native Linux)", "proton")
        self.runner_combo.addItem("Wine (-w) [test edilmedi]", "wine")

        self.flatpak_check = QCheckBox(
            "Flatpak Steam kullan (-f) [test edilmedi — Steam Runtime otomatik kapatılır]"
        )
        self.native_steam_edit = QLineEdit()
        self.native_steam_edit.setPlaceholderText("auto (yalnızca otomatik bulunamazsa doldur)")
        self.wine_steam_edit = QLineEdit()
        self.wine_steam_edit.setPlaceholderText(r"Varsayılan: prefix içi C:\Program Files (x86)\Steam")
        self.wine_desktop_edit = QLineEdit()
        self.wine_desktop_edit.setPlaceholderText("Boş = kapalı (örn. 1920x1080; fare diğer pencerelerde çalışmaz)")
        self.check_win_steam_check = QCheckBox(
            "Proton güncellerken Windows Steam'i de kontrol et (--check-windows-steam)"
        )

        runner_form.addRow("Çalıştırıcı", self.runner_combo)
        runner_form.addRow("", self.flatpak_check)
        runner_form.addRow("Native Steam dizini", self.native_steam_edit)
        runner_form.addRow("Wine Steam dizini", self.wine_steam_edit)
        runner_form.addRow("Wine sanal masaüstü", self.wine_desktop_edit)
        runner_form.addRow("", self.check_win_steam_check)
        layout.addWidget(runner_box)

        # 3. Proton, Grafik ve Discord
        pg_box = QGroupBox("Proton, Grafik ve Discord")
        pg_layout = QVBoxLayout(pg_box)
        self.discord_rp_check = QCheckBox("Discord Rich Presence etkin (kapatılırsa --without-wine-discord-ipc-bridge)")
        self.disable_rt_check = QCheckBox("Steam Runtime'ı devre dışı bırak (--disable-steamruntime) [modern Proton'da riskli]")
        self.disable_overlay_check = QCheckBox("Proton Steam Overlay'i kapat (--disable-proton-overlay)")
        self.use_wined3d_check = QCheckBox("DXVK yerine OpenGL tabanlı wined3d kullan (--use-wined3d)")
        self.d3dcompiler_check = QCheckBox("Native 64-bit d3dcompiler_47.dll zorla (--activate-native-d3dcompiler-47)")
        for cb in (
            self.discord_rp_check,
            self.disable_rt_check,
            self.disable_overlay_check,
            self.use_wined3d_check,
            self.d3dcompiler_check,
        ):
            pg_layout.addWidget(cb)
        layout.addWidget(pg_box)

        # 4. Loglama ve Konfigurasyon
        log_box = QGroupBox("Loglama ve Konfigürasyon")
        log_form = QFormLayout(log_box)
        self.verbose_combo = QComboBox()
        self.verbose_combo.addItem("Sadece hatalar (yok)", 0)
        self.verbose_combo.addItem("Bilgi (-v) [Varsayılan]", 1)
        self.verbose_combo.addItem("Hata ayıklama (-vv)", 2)
        self.cli_logfile_edit = QLineEdit()
        self.cli_logfile_edit.setPlaceholderText("Boş = yalnızca uygulama logu (--logfile)")
        self.cli_configfile_edit = QLineEdit()
        self.cli_configfile_edit.setPlaceholderText(f"Varsayılan: {default_truckersmp_conf_path()}")

        log_form.addRow("Çıktı ayrıntısı", self.verbose_combo)
        log_form.addRow("CLI log dosyası (-l)", self.cli_logfile_edit)
        log_form.addRow("Alternatif conf (-c)", self.cli_configfile_edit)
        layout.addWidget(log_box)

        # 5. SteamCMD Gelismis & --self-update
        sc_box = QGroupBox("SteamCMD Gelişmiş Seçenekleri ve --self-update")
        sc_form = QFormLayout(sc_box)
        self.account_edit = QLineEdit()
        self.account_edit.setPlaceholderText("Yalnızca Steam kullanıcı adı (şifre/Guard ASLA kaydedilmez)")
        self.throttle_spin = QSpinBox()
        self.throttle_spin.setRange(-1, 1_000_000)
        self.throttle_spin.setSpecialValueText("Sınırsız (-1)")
        self.throttle_spin.setSuffix(" KiB/s")
        self.proton_appid_edit = QLineEdit()
        self.proton_appid_edit.setPlaceholderText("Boş = CLI varsayılanı (örn. 10.0 veya 3658110)")
        self.skip_proton_check = QCheckBox(
            "SteamCMD sırasında Proton/Runtime güncellemesini atla (--skip-update-proton)"
        )
        self.skip_proton_note = QLabel()
        self.skip_proton_note.setWordWrap(True)
        self.no_vdf_backup_check = QCheckBox(
            "libraryfolders.vdf yedeği alma (--do-not-backup-libraryfolders-vdf) [önerilmez]"
        )

        self_upd_row = QHBoxLayout()
        self.self_update_btn = QPushButton("truckersmp-cli --self-update")
        self.self_update_note = QLabel()
        self.self_update_note.setWordWrap(True)
        self_upd_row.addWidget(self.self_update_btn)
        self_upd_row.addWidget(self.self_update_note, 1)

        sc_form.addRow("Steam kullanıcı adı (-n)", self.account_edit)
        sc_form.addRow("İndirme hız sınırı", self.throttle_spin)
        sc_form.addRow("Proton AppID (-i)", self.proton_appid_edit)
        sc_form.addRow("", self.skip_proton_check)
        sc_form.addRow("", self.skip_proton_note)
        sc_form.addRow("", self.no_vdf_backup_check)
        sc_form.addRow("Kendini güncelleme", self_upd_row)
        layout.addWidget(sc_box)
        layout.addStretch(1)

        self.setWidget(container)

        # Sinyaller
        self.tp_add_btn.clicked.connect(self._add_thirdparty)
        self.tp_edit_btn.clicked.connect(self._edit_thirdparty)
        self.tp_del_btn.clicked.connect(self._delete_thirdparty)
        self.tp_trucksbook_btn.clicked.connect(lambda: self._add_template(trucksbook_template()))
        self.tp_trucky_btn.clicked.connect(lambda: self._add_template(trucky_template()))

        for widget in (
            self.runner_combo,
            self.verbose_combo,
        ):
            widget.currentIndexChanged.connect(self._emit_changed)
        for cb in (
            self.flatpak_check,
            self.check_win_steam_check,
            self.discord_rp_check,
            self.disable_rt_check,
            self.disable_overlay_check,
            self.use_wined3d_check,
            self.d3dcompiler_check,
            self.skip_proton_check,
            self.no_vdf_backup_check,
        ):
            cb.toggled.connect(self._emit_changed)
        for edit in (
            self.native_steam_edit,
            self.wine_steam_edit,
            self.wine_desktop_edit,
            self.cli_logfile_edit,
            self.cli_configfile_edit,
            self.account_edit,
            self.proton_appid_edit,
        ):
            edit.textChanged.connect(self._emit_changed)
        self.throttle_spin.valueChanged.connect(self._emit_changed)

    def _emit_changed(self) -> None:
        if not self._syncing:
            self.config_changed.emit()

    def sync_from_config(
        self,
        config: LauncherConfig,
        *,
        proton_in_steam_library: bool,
        cli_path: Path | None,
    ) -> None:
        self._syncing = True
        try:
            idx = self.runner_combo.findData(config.runner)
            self.runner_combo.setCurrentIndex(idx if idx >= 0 else 0)
            self.flatpak_check.setChecked(config.flatpak_steam)
            self.native_steam_edit.setText(config.native_steam_dir)
            self.wine_steam_edit.setText(config.wine_steam_dir)
            self.wine_desktop_edit.setText(config.wine_desktop)
            self.check_win_steam_check.setChecked(config.check_windows_steam)

            self.discord_rp_check.setChecked(config.discord_rich_presence)
            self.disable_rt_check.setChecked(config.disable_steamruntime or config.flatpak_steam)
            self.disable_rt_check.setEnabled(not config.flatpak_steam)
            self.disable_overlay_check.setChecked(config.disable_proton_overlay)
            self.use_wined3d_check.setChecked(config.use_wined3d)
            self.d3dcompiler_check.setChecked(config.activate_native_d3dcompiler_47)

            v_idx = self.verbose_combo.findData(config.verbose_level)
            self.verbose_combo.setCurrentIndex(v_idx if v_idx >= 0 else 1)
            self.cli_logfile_edit.setText(config.cli_logfile)
            self.cli_configfile_edit.setText(config.cli_configfile)

            self.account_edit.setText(config.steam_account)
            self.throttle_spin.setValue(config.download_throttle)
            self.proton_appid_edit.setText(config.proton_appid)

            # KURAL: Steam Proton klasorunde --skip-update-proton zorunlu ve kapatilamaz
            if proton_in_steam_library:
                self.skip_proton_check.setChecked(True)
                self.skip_proton_check.setEnabled(False)
                self.proton_appid_edit.setEnabled(False)
                self.skip_proton_note.setText(
                    "Kilitli: Seçili Proton klasörü Steam kütüphanesinde olduğu için "
                    "--skip-update-proton zorunludur (Steam'in Proton klasörünü korur)."
                )
            else:
                self.skip_proton_check.setEnabled(True)
                self.skip_proton_check.setChecked(config.skip_update_proton)
                self.proton_appid_edit.setEnabled(True)
                self.skip_proton_note.setText("Özel Proton klasörü: İsteğe bağlı olarak değiştirilebilir.")

            self.no_vdf_backup_check.setChecked(config.do_not_backup_libraryfolders_vdf)

            # KURAL: pip/pipx/venv kurulumunda --self-update tamamen devre disi
            pkg_managed = is_cli_package_managed(cli_path)
            self.self_update_btn.setEnabled(not pkg_managed)
            if pkg_managed:
                self.self_update_note.setText(
                    "Devre dışı: truckersmp-cli pip/pipx/venv/paket yöneticisi ile kurulu "
                    "(--self-update Python paketini bozar; güncelleme için Güncellemeler sekmesini kullan)."
                )
            else:
                self.self_update_note.setText("Manuel GitHub arşivi algılandı.")

            conf_override = config.cli_configfile.strip()
            self._active_conf_path = (
                Path(conf_override).expanduser() if conf_override else default_truckersmp_conf_path()
            )
            self._refresh_thirdparty_list()
        finally:
            self._syncing = False

    def apply_to_config(self, config: LauncherConfig, *, proton_in_steam_library: bool) -> None:
        config.runner = str(self.runner_combo.currentData())
        config.flatpak_steam = self.flatpak_check.isChecked()
        config.native_steam_dir = self.native_steam_edit.text().strip()
        config.wine_steam_dir = self.wine_steam_edit.text().strip()
        config.wine_desktop = self.wine_desktop_edit.text().strip()
        config.check_windows_steam = self.check_win_steam_check.isChecked()

        config.discord_rich_presence = self.discord_rp_check.isChecked()
        config.disable_steamruntime = self.disable_rt_check.isChecked()
        config.disable_proton_overlay = self.disable_overlay_check.isChecked()
        config.use_wined3d = self.use_wined3d_check.isChecked()
        config.activate_native_d3dcompiler_47 = self.d3dcompiler_check.isChecked()

        config.verbose_level = int(self.verbose_combo.currentData())
        config.cli_logfile = self.cli_logfile_edit.text().strip()
        config.cli_configfile = self.cli_configfile_edit.text().strip()

        config.steam_account = self.account_edit.text().strip()
        config.download_throttle = int(self.throttle_spin.value())
        config.proton_appid = self.proton_appid_edit.text().strip()
        config.skip_update_proton = True if proton_in_steam_library else self.skip_proton_check.isChecked()
        config.do_not_backup_libraryfolders_vdf = self.no_vdf_backup_check.isChecked()

    def _refresh_thirdparty_list(self) -> None:
        self.conf_path_lbl.setText(
            f"Konfigürasyon dosyası: <code>{self._active_conf_path}</code> "
            "(yazmadan önce otomatik <code>.bak</code> yedeği alınır; yorumlar ve diğer ayarlar korunur)"
        )
        self._programs = read_thirdparty_programs(self._active_conf_path)
        self.tp_list.clear()
        for prog in self._programs:
            rp_tag = " | Discord RP" if prog.wants_rich_presence else ""
            wait_tag = f" | bekleme {prog.wait}sn" if prog.wait > 0 else ""
            item = QListWidgetItem(f"[{prog.section_name}] {prog.executable}{wait_tag}{rp_tag}")
            self.tp_list.addItem(item)

    def _add_thirdparty(self) -> None:
        dlg = ThirdPartyProgramDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            prog = dlg.result_program()
            bak = upsert_thirdparty_program(self._active_conf_path, prog)
            self.logger.info("Üçüncü parti program kaydedildi: [%s] (yedek: %s)", prog.section_name, bak or "yeni dosya")
            self._refresh_thirdparty_list()

    def _add_template(self, template: ThirdPartyProgram) -> None:
        dlg = ThirdPartyProgramDialog(program=template, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            prog = dlg.result_program()
            bak = upsert_thirdparty_program(self._active_conf_path, prog)
            self.logger.info("Şablondan üçüncü parti program kaydedildi: [%s] (yedek: %s)", prog.section_name, bak or "yeni dosya")
            self._refresh_thirdparty_list()

    def _edit_thirdparty(self) -> None:
        row = self.tp_list.currentRow()
        if row < 0 or row >= len(self._programs):
            return
        current = self._programs[row]
        dlg = ThirdPartyProgramDialog(program=current, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            updated = dlg.result_program()
            bak = upsert_thirdparty_program(
                self._active_conf_path, updated, old_section_name=current.section_name
            )
            self.logger.info("Üçüncü parti program güncellendi: [%s] (yedek: %s)", updated.section_name, bak)
            self._refresh_thirdparty_list()

    def _delete_thirdparty(self) -> None:
        row = self.tp_list.currentRow()
        if row < 0 or row >= len(self._programs):
            return
        current = self._programs[row]
        reply = QMessageBox.question(
            self,
            "Programı Sil",
            f"[{current.section_name}] bölümü truckersmp-cli.conf dosyasından silinsin mi?\n"
            "(Öncesinde .bak yedeği alınır, diğer ayarlar ve yorumlar korunur.)",
        )
        if reply == QMessageBox.StandardButton.Yes:
            bak = delete_thirdparty_program(self._active_conf_path, current.section_name)
            self.logger.info("Üçüncü parti program silindi: [%s] (yedek: %s)", current.section_name, bak)
            self._refresh_thirdparty_list()
