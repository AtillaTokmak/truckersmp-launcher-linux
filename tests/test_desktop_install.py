"""pipx / kullanici kurulumlari icin --install-desktop testi."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from truckersmp_launcher.main import install_user_desktop_entry


class TestDesktopInstall(unittest.TestCase):
    def test_installs_desktop_entry_and_svg_icon_without_hardcoded_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            desktop, icon = install_user_desktop_entry(
                home=home,
                exec_command="/usr/local/bin/truckersmp-launcher",
            )
            self.assertTrue(desktop.is_file())
            self.assertTrue(icon.is_file())
            text = desktop.read_text(encoding="utf-8")
            self.assertIn("Exec=/usr/local/bin/truckersmp-launcher", text)
            self.assertIn("Icon=truckersmp-launcher", text)
            self.assertIn("Categories=Game;", text)


if __name__ == "__main__":
    unittest.main()
