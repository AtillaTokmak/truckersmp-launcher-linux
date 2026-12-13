"""Gelismis secenekler, --skip-update-proton kilidi ve --self-update kurali testleri."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from truckersmp_launcher.backend import build_launch_command, is_cli_package_managed
from truckersmp_launcher.config import LauncherConfig


class TestAdvancedOptions(unittest.TestCase):
    def test_steam_proton_forces_skip_update_proton_and_blocks_proton_appid(self) -> None:
        cmd = build_launch_command(
            cli_path="/home/user/.local/bin/truckersmp-cli",
            game_name="Euro Truck Simulator 2",
            game_dir=Path("/custom/games/ETS2"),
            proton_dir=Path("/home/user/.local/share/Steam/steamapps/common/Proton 10.0"),
            runtime_dir=Path("/home/user/.local/share/Steam/steamapps/common/SteamLinuxRuntime_sniper"),
            render="dx11",
            action="update",
            steam_account="myuser",
            proton_appid="9.0",
            skip_update_proton=False,
            proton_in_steam_library=True,
        )
        self.assertIn("--skip-update-proton", cmd)
        self.assertNotIn("--proton-appid", cmd)
        self.assertIn("--account", cmd)

    def test_advanced_flags_wine_flatpak_discord_verbose(self) -> None:
        cmd_wine = build_launch_command(
            cli_path="/usr/bin/truckersmp-cli",
            game_name="Euro Truck Simulator 2",
            game_dir=Path("/games/ETS2"),
            proton_dir=None,
            runtime_dir=None,
            render="dx11",
            action="start",
            runner="wine",
            wine_steam_dir=r"C:\Steam",
            wine_desktop="1920x1080",
            discord_rich_presence=False,
            verbose_level=2,
            cli_logfile="/tmp/cli.log",
            cli_configfile="/tmp/custom.conf",
        )
        self.assertIn("-vv", cmd_wine)
        self.assertIn("--wine", cmd_wine)
        self.assertIn("--wine-steam-dir", cmd_wine)
        self.assertIn("--wine-desktop", cmd_wine)
        self.assertIn("--without-wine-discord-ipc-bridge", cmd_wine)
        self.assertIn("--logfile", cmd_wine)
        self.assertIn("--configfile", cmd_wine)

        cmd_fp = build_launch_command(
            cli_path="/usr/bin/truckersmp-cli",
            game_name="Euro Truck Simulator 2",
            game_dir=Path("/games/ETS2"),
            proton_dir=Path("/steam/Proton 10.0"),
            runtime_dir=Path("/steam/SteamLinuxRuntime_sniper"),
            render="dx11",
            action="start",
            flatpak_steam=True,
            disable_proton_overlay=True,
            use_wined3d=True,
            activate_native_d3dcompiler_47=True,
        )
        self.assertIn("--flatpak-steam", cmd_fp)
        self.assertNotIn("--steamruntimedir", cmd_fp)
        self.assertIn("--disable-proton-overlay", cmd_fp)
        self.assertIn("--use-wined3d", cmd_fp)
        self.assertIn("--activate-native-d3dcompiler-47", cmd_fp)

    def test_is_cli_package_managed_detection(self) -> None:
        self.assertTrue(is_cli_package_managed("/home/user/.local/bin/truckersmp-cli"))
        self.assertTrue(is_cli_package_managed("/home/user/.local/share/truckersmp-launcher/venv/bin/truckersmp-cli"))
        self.assertTrue(is_cli_package_managed("/usr/bin/truckersmp-cli"))

        with tempfile.TemporaryDirectory() as tmp:
            release_dir = Path(tmp) / "manual-release"
            release_dir.mkdir()
            (release_dir / "RELEASE").write_text("0.11.0\n", encoding="utf-8")
            script = release_dir / "truckersmp-cli"
            script.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
            self.assertFalse(is_cli_package_managed(script))

    def test_advanced_config_roundtrip_and_reset(self) -> None:
        cfg = LauncherConfig(
            runner="wine",
            flatpak_steam=True,
            discord_rich_presence=False,
            verbose_level=2,
            download_throttle=5000,
        )
        restored = LauncherConfig.from_mapping(cfg.to_dict())
        self.assertEqual(restored.runner, "wine")
        self.assertTrue(restored.flatpak_steam)
        self.assertFalse(restored.discord_rich_presence)
        self.assertEqual(restored.verbose_level, 2)
        self.assertEqual(restored.download_throttle, 5000)

        restored.reset_all_defaults()
        self.assertEqual(restored.runner, "proton")
        self.assertFalse(restored.flatpak_steam)
        self.assertTrue(restored.discord_rich_presence)
        self.assertEqual(restored.verbose_level, 1)
        self.assertEqual(restored.download_throttle, -1)


if __name__ == "__main__":
    unittest.main()
