"""Guncelleme surum karsilastirma, PE surum okuma ve gercek terminal baslatici testleri."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from truckersmp_launcher.terminal import build_terminal_command, find_terminal_emulator
from truckersmp_launcher.updates import (
    LauncherReleaseInfo,
    TruckersMPVersionInfo,
    UpdateSnapshot,
    is_version_newer,
    parse_version_tuple,
    read_installed_game_version,
    suggested_temporary_branch,
)


class TestUpdates(unittest.TestCase):
    def test_version_parsing_and_comparison(self) -> None:
        self.assertEqual(parse_version_tuple("1.62.3.3s"), (1, 62, 3, 3))
        self.assertEqual(parse_version_tuple("v0.11.0"), (0, 11, 0))
        self.assertTrue(is_version_newer("1.63.0.0", "1.62.3.3s"))
        self.assertFalse(is_version_newer("1.62.3.3", "1.62.3.3s"))
        self.assertFalse(is_version_newer("1.61.2.0", "1.62.3.3s"))
        self.assertFalse(is_version_newer(None, "1.62.3.3s"))
        self.assertEqual(suggested_temporary_branch("1.62.3.3s"), "temporary_1_62")

    def test_read_installed_game_version_from_pe_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            game_dir = Path(tmp) / "Euro Truck Simulator 2"
            exe = game_dir / "bin" / "win_x64" / "eurotrucks2.exe"
            exe.parent.mkdir(parents=True)
            payload = b"\x00\x00" + "FileVersion".encode("utf-16le") + b"\x00\x00" + "1.62.3.3".encode("utf-16le") + b"\x00\x00"
            exe.write_bytes(payload)
            self.assertEqual(read_installed_game_version(game_dir, "ets2"), "1.62.3.3")

    def test_update_snapshot_flags(self) -> None:
        snap = UpdateSnapshot(
            online=True,
            installed_ets2_version="1.63.0.0",
            installed_ats_version="1.62.2.2",
            truckersmp=TruckersMPVersionInfo("0.7.15.3", "1.62.3.3s", "1.62.2.2s"),
            installed_cli_version="0.10.0",
            latest_cli_version="0.11.0",
            launcher_version="0.1.0",
            latest_launcher=LauncherReleaseInfo("0.2.0", "https://example.com/releases/v0.2.0"),
        )
        self.assertTrue(snap.ets2_newer_than_supported)
        self.assertFalse(snap.ats_newer_than_supported)
        self.assertTrue(snap.cli_update_available)
        self.assertTrue(snap.launcher_update_available)
        self.assertTrue(snap.has_any_notice)

        offline = UpdateSnapshot(
            online=False,
            installed_ets2_version="1.62.3.3",
            installed_ats_version=None,
            truckersmp=None,
            installed_cli_version="0.11.0",
            latest_cli_version=None,
            launcher_version="0.1.0",
            latest_launcher=None,
        )
        self.assertFalse(offline.has_any_notice)


class TestTerminalLauncher(unittest.TestCase):
    def test_finds_custom_terminal_or_konsole(self) -> None:
        found = find_terminal_emulator(
            which_func=lambda name: f"/usr/bin/{name}" if name in ("konsole", "xterm") else None,
            env={},
        )
        self.assertEqual(found, ("/usr/bin/konsole", ["-e"]))

        custom = find_terminal_emulator(
            which_func=lambda name: f"/usr/bin/{name}" if name == "kitty" else None,
            env={"TERMINAL": "kitty"},
        )
        self.assertEqual(custom, ("/usr/bin/kitty", ["-e"]))

    def test_builds_interactive_terminal_command(self) -> None:
        cmd = build_terminal_command(
            ["/usr/bin/truckersmp-cli", "update", "ets2mp"],
            which_func=lambda name: "/usr/bin/konsole" if name == "konsole" else None,
            env={},
        )
        self.assertIsNotNone(cmd)
        self.assertEqual(cmd[:4], ["/usr/bin/konsole", "-e", "bash", "-c"])
        self.assertIn("/usr/bin/truckersmp-cli update ets2mp", cmd[4])


if __name__ == "__main__":
    unittest.main()
