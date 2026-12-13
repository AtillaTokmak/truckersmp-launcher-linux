"""Ayarlar veri modeli, ayri ETS2/ATS yollari, varsayilana donme ve Steam yol tespiti testleri."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from truckersmp_launcher.backend import build_launch_command
from truckersmp_launcher.config import DEFAULT_GAME_OPTIONS, LauncherConfig
from truckersmp_launcher.steam import (
    DEFAULT_PROTON,
    DEFAULT_RENDER,
    ProtonInstallation,
    game_log_locations,
    is_path_in_steam_library,
)


class TestLauncherConfig(unittest.TestCase):
    def test_defaults_preserve_proton10_dx11_ets2mp(self) -> None:
        cfg = LauncherConfig()
        self.assertEqual(cfg.selected_game, "Euro Truck Simulator 2")
        self.assertTrue(cfg.multiplayer)
        self.assertEqual(cfg.selected_mode(), "ets2mp")
        self.assertEqual(cfg.render_backend, DEFAULT_RENDER)
        self.assertEqual(cfg.game_settings("ets2").game_options, DEFAULT_GAME_OPTIONS)
        self.assertEqual(cfg.game_settings("ats").game_options, DEFAULT_GAME_OPTIONS)

    def test_separate_ets2_and_ats_overrides_and_reset(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lib = root / "SteamLibrary" / "steamapps"
            ets2_auto = lib / "common" / "Euro Truck Simulator 2"
            ats_auto = lib / "common" / "American Truck Simulator"
            ets2_auto.mkdir(parents=True)
            ats_auto.mkdir(parents=True)

            cfg = LauncherConfig()
            # Otomatik kesif
            self.assertEqual(cfg.resolve_game_dir("ets2", libraries=[lib]), (ets2_auto, False))
            self.assertEqual(cfg.resolve_game_dir("ats", libraries=[lib]), (ats_auto, False))
            self.assertEqual(
                cfg.resolve_prefix_dir("ets2", ets2_auto),
                (lib / "compatdata" / "227300", False),
            )
            self.assertEqual(
                cfg.resolve_prefix_dir("ats", ats_auto),
                (lib / "compatdata" / "270880", False),
            )

            # Elle degistirme (ETS2 ve ATS ayri)
            cfg.game_settings("ets2").game_dir = str(root / "custom_ets2")
            cfg.game_settings("ets2").prefix_dir = str(root / "custom_ets2_pfx")
            cfg.game_settings("ets2").game_options = "-mm_pool_size 600 -nointro -64bit"
            cfg.game_settings("ats").game_dir = str(root / "custom_ats")
            cfg.game_settings("ats").prefix_dir = str(root / "custom_ats_pfx")

            self.assertEqual(cfg.resolve_game_dir("ets2", libraries=[lib]), (root / "custom_ets2", True))
            self.assertEqual(cfg.resolve_game_dir("ats", libraries=[lib]), (root / "custom_ats", True))
            self.assertEqual(cfg.resolve_prefix_dir("ets2", ets2_auto), (root / "custom_ets2_pfx", True))
            self.assertEqual(cfg.resolve_prefix_dir("ats", ats_auto), (root / "custom_ats_pfx", True))

            # Round-trip mapping
            restored = LauncherConfig.from_mapping(cfg.to_dict())
            self.assertEqual(restored.game_settings("ets2").game_dir, str(root / "custom_ets2"))
            self.assertEqual(restored.game_settings("ats").prefix_dir, str(root / "custom_ats_pfx"))

            # Varsayilana don
            restored.reset_all_defaults()
            self.assertEqual(restored.resolve_game_dir("ets2", libraries=[lib]), (ets2_auto, False))
            self.assertEqual(restored.resolve_game_dir("ats", libraries=[lib]), (ats_auto, False))
            self.assertEqual(restored.render_backend, DEFAULT_RENDER)

    def test_resolve_proton_prefers_proton_10_by_default(self) -> None:
        p9 = ProtonInstallation("Proton 9.0", Path("/steam/Proton 9.0"), "1628350", "SteamLinuxRuntime_sniper", None)
        p10 = ProtonInstallation(DEFAULT_PROTON, Path("/steam/Proton 10.0"), "1628350", "SteamLinuxRuntime_sniper", None)
        p11 = ProtonInstallation("Proton 11.0", Path("/steam/Proton 11.0"), "4183110", "SteamLinuxRuntime_4", None)

        cfg = LauncherConfig()
        self.assertEqual(cfg.resolve_proton_dir(protons=[p9, p10, p11]), (p10.path, False))

        cfg.proton_dir = "/custom/Proton-GE"
        self.assertEqual(cfg.resolve_proton_dir(protons=[p9, p10, p11]), (Path("/custom/Proton-GE"), True))

    def test_is_path_in_steam_library(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lib = root / "SteamLibrary" / "steamapps"
            game = lib / "common" / "Euro Truck Simulator 2"
            game.mkdir(parents=True)
            external = root / "LauncherGames" / "ETS2"
            external.mkdir(parents=True)

            self.assertTrue(is_path_in_steam_library(game, libraries=[lib]))
            self.assertFalse(is_path_in_steam_library(external, libraries=[lib]))

    def test_build_launch_command_with_overrides_and_singleplayer(self) -> None:
        cmd = build_launch_command(
            cli_path="/usr/bin/truckersmp-cli",
            game_name="American Truck Simulator",
            game_dir=Path("/games/ATS"),
            proton_dir=Path("/steam/Proton 10.0"),
            runtime_dir=Path("/steam/SteamLinuxRuntime_sniper"),
            render="gl",
            action="start",
            prefix_dir=Path("/prefixes/ats"),
            mod_dir=Path("/mods/tmp"),
            game_options="-nointro",
            multiplayer=False,
        )
        self.assertIn("--prefixdir", cmd)
        self.assertIn("/prefixes/ats", cmd)
        self.assertIn("--moddir", cmd)
        self.assertIn("/mods/tmp", cmd)
        self.assertIn("--game-options=-nointro", cmd)
        self.assertEqual(cmd[-2:], ["start", "ats"])

    def test_game_log_locations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pfx = Path(tmp) / "compatdata" / "227300"
            game_log, tmp_dir = game_log_locations(pfx, "ets2")
            self.assertTrue(str(game_log).endswith("Euro Truck Simulator 2/game.log.txt"))
            self.assertTrue(str(tmp_dir).endswith("ETS2MP/logs"))


if __name__ == "__main__":
    unittest.main()
