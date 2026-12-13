#!/usr/bin/python3
"""truckersmp-cli için küçük bir Qt arayüzü (Linux + native Steam)."""
import re
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, QSettings
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (QApplication, QComboBox, QFormLayout, QHBoxLayout,
                               QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

GAMES = {"Euro Truck Simulator 2": ("ets2mp", "227300"),
         "American Truck Simulator": ("atsmp", "270880")}
RUNTIMES = {"1391110": "SteamLinuxRuntime_soldier",
            "1628350": "SteamLinuxRuntime_sniper",
            "4183110": "SteamLinuxRuntime_4"}
CLI = shutil.which("truckersmp-cli") or str(Path.home() / ".local/bin/truckersmp-cli")


def libraries():
    """Steam'in bildiği tüm kütüphanelerin steamapps klasörleri."""
    main = Path.home() / ".local/share/Steam/steamapps"
    found = [main]
    vdf = main / "libraryfolders.vdf"
    if vdf.exists():
        for p in re.findall(r'"path"\s+"([^"]+)"', vdf.read_text(errors="ignore")):
            found.append(Path(p) / "steamapps")
    return list(dict.fromkeys(p.resolve() for p in found if p.is_dir()))


def find(name):
    return next((l / "common" / name for l in libraries() if (l / "common" / name).is_dir()), None)


class Launcher(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("TruckersMP")
        self.resize(640, 420)
        self.settings = QSettings("atilla", "tmp-launcher")

        self.game, self.proton, self.render = QComboBox(), QComboBox(), QComboBox()
        self.game.addItems(GAMES)
        for lib in libraries():
            for p in sorted(lib.glob("common/Proton*")):
                if (p / "proton").exists():
                    self.proton.addItem(p.name, str(p))
        self.render.addItems(["dx11", "gl", "auto"])

        form = QFormLayout()
        for label, key, box, default in (("Oyun", "game", self.game, ""),
                                         ("Proton", "proton", self.proton, "Proton 10.0"),
                                         ("Grafik", "render", self.render, "dx11")):
            form.addRow(label, box)
            box.setCurrentText(self.settings.value(key, default))
            box.currentTextChanged.connect(lambda v, k=key: self.settings.setValue(k, v))

        self.start = QPushButton("Oyunu başlat")
        self.stop = QPushButton("Oyunu kapat")
        buttons = QHBoxLayout()
        buttons.addWidget(self.start, 2)
        buttons.addWidget(self.stop, 1)

        self.log = QPlainTextEdit(readOnly=True)
        self.log.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.log.setPlaceholderText("Başlatınca çıktı burada görünür. Önce Steam açık olsun.")

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(buttons)
        layout.addWidget(self.log)

        self.proc = self.make_process("Başlatıcı kapandı")
        self.killer = self.make_process("Kapatma komutu bitti")
        self.proc.started.connect(lambda: self.start.setEnabled(False))
        self.proc.finished.connect(lambda: self.start.setEnabled(True))
        self.start.clicked.connect(lambda: self.run(self.proc, "start"))
        self.stop.clicked.connect(lambda: self.run(self.killer, "kill"))

    def make_process(self, done):
        p = QProcess(self)
        p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        p.readyReadStandardOutput.connect(lambda: self.log.appendPlainText(
            bytes(p.readAllStandardOutput()).decode(errors="replace").rstrip()))
        p.finished.connect(lambda code: self.log.appendPlainText(f"{done} (kod {code})."))
        p.errorOccurred.connect(lambda e: e == QProcess.ProcessError.FailedToStart and
                                self.log.appendPlainText(f"{CLI} çalışmadı. pipx kurulumunu kontrol et."))
        return p

    def run(self, proc, action):
        if proc.state() != QProcess.ProcessState.NotRunning:
            return
        name = self.game.currentText()
        mode, appid = GAMES[name]
        game, proton = find(name), self.proton.currentData()
        if not game:
            return self.log.appendPlainText(f"{name} bulunamadı. Steam'den kur.")
        if not proton:
            return self.log.appendPlainText("Proton bulunamadı. Steam'den Proton 10.0 kur.")
        manifest = Path(proton) / "toolmanifest.vdf"
        text = manifest.read_text(errors="ignore") if manifest.exists() else ""
        match = re.search(r'"require_tool_appid"\s+"(\d+)"', text)
        folder = RUNTIMES.get(match.group(1) if match else "")
        runtime = find(folder) if folder else None
        if not runtime:
            return self.log.appendPlainText("Bu Proton'un Steam Linux Runtime'ı bulunamadı.")
        proc.start(CLI, ["-v", "-r", self.render.currentText(),
                         "--gamedir", str(game),
                         "--prefixdir", str(game.parents[1] / "compatdata" / appid),
                         "--protondir", proton,
                         "--steamruntimedir", str(runtime),
                         action, mode])


def install():
    """Uygulama menüsüne kısayol ekler."""
    target = Path.home() / ".local/share/applications/tmp-launcher.desktop"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("[Desktop Entry]\nType=Application\nName=TruckersMP\n"
                      f'Exec=/usr/bin/python3 "{Path(__file__).resolve()}"\n'
                      "Icon=applications-games\nCategories=Game;\n")
    print(f"Kısayol eklendi: {target}")


if __name__ == "__main__":
    if "--install" in sys.argv:
        install()
    else:
        app = QApplication(sys.argv)
        window = Launcher()
        window.show()
        sys.exit(app.exec())
