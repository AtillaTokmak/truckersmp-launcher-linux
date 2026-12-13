"""Backend komut olusturma, CLI kesfi ve on kontrol (preflight) testleri."""

from __future__ import annotations

import os
import stat
import tempfile
import unittest
from pathlib import Path

from truckersmp_launcher.backend import (
    build_install_steps,
    build_launch_command,
    find_truckersmp_cli,
    managed_venv_dir,
)
from truckersmp_launcher.checks import CheckStatus, run_environment_checks


class TestBackend(unittest.TestCase):
    def test_build_launch_command_matches_expected_cli_args(self) -> None:
        game = Path("/mnt/disk/SteamLibrary/steamapps/common/Euro Truck Simulator 2")
        proton = Path("/home/user/.local/share/Steam/steamapps/common/Proton 10.0")
        runtime = Path("/home/user/.local/share/Steam/steamapps/common/SteamLinuxRuntime_sniper")

        cmd = build_launch_command(
            cli_path="/home/user/.local/bin/truckersmp-cli",
            game_name="Euro Truck Simulator 2",
            game_dir=game,
            proton_dir=proton,
            runtime_dir=runtime,
            render="dx11",
            action="start",
        )
        self.assertEqual(
            cmd,
            [
                "/home/user/.local/bin/truckersmp-cli",
                "-v",
                "-r",
                "dx11",
                "--gamedir",
                str(game),
                "--prefixdir",
                "/mnt/disk/SteamLibrary/steamapps/compatdata/227300",
                "--protondir",
                str(proton),
                "--steamruntimedir",
                str(runtime),
                "start",
                "ets2mp",
            ],
        )

    def test_find_truckersmp_cli_falls_back_to_managed_venv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            cli = managed_venv_dir(home=home) / "bin" / "truckersmp-cli"
            cli.parent.mkdir(parents=True)
            cli.write_text("#!/bin/sh\n", encoding="utf-8")
            cli.chmod(cli.stat().st_mode | stat.S_IXUSR)

            found = find_truckersmp_cli(home=home, which_func=lambda _name: None)
            self.assertEqual(found, cli)

    def test_build_install_steps_prefers_pipx_otherwise_venv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            method, steps = build_install_steps(
                home=home,
                which_func=lambda name: "/usr/bin/pipx" if name == "pipx" else None,
            )
            self.assertEqual(method, "pipx")
            self.assertEqual(steps, [["/usr/bin/pipx", "install", "truckersmp-cli"]])

            method2, steps2 = build_install_steps(
                home=home,
                which_func=lambda _name: None,
                python_executable="/usr/bin/python3",
            )
            self.assertEqual(method2, "venv")
            self.assertEqual(len(steps2), 2)
            self.assertEqual(steps2[0][:3], ["/usr/bin/python3", "-m", "venv"])
            self.assertIn("truckersmp-cli", steps2[1])


class TestPreflightChecks(unittest.TestCase):
    def test_reports_all_missing_on_empty_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = run_environment_checks(
                home=Path(tmp),
                cli_finder=lambda: None,
                steam_running_checker=lambda: False,
            )
            self.assertTrue(report.has_missing)
            statuses = {r.key: r.status for r in report.results}
            self.assertEqual(
                statuses,
                {
                    "steam": CheckStatus.MISSING,
                    "game": CheckStatus.MISSING,
                    "proton": CheckStatus.MISSING,
                    "runtime": CheckStatus.MISSING,
                    "truckersmp_cli": CheckStatus.MISSING,
                },
            )
            for item in report.results:
                self.assertTrue(item.remediation)

    def test_reports_all_ok_when_everything_is_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            steam_apps = home / ".local" / "share" / "Steam" / "steamapps"
            (steam_apps / "common" / "Euro Truck Simulator 2").mkdir(parents=True)
            p10 = steam_apps / "common" / "Proton 10.0"
            p10.mkdir(parents=True)
            (p10 / "proton").write_text("#!/bin/sh\n", encoding="utf-8")
            (p10 / "toolmanifest.vdf").write_text('"require_tool_appid" "1628350"\n', encoding="utf-8")
            (steam_apps / "common" / "SteamLinuxRuntime_sniper").mkdir(parents=True)

            cli = home / ".local" / "bin" / "truckersmp-cli"
            cli.parent.mkdir(parents=True)
            cli.write_text("#!/bin/sh\n", encoding="utf-8")
            os.chmod(cli, 0o755)

            report = run_environment_checks(
                home=home,
                cli_finder=lambda: cli,
                steam_running_checker=lambda: True,
            )
            self.assertTrue(report.all_ready)
            self.assertTrue(all(r.status == CheckStatus.OK for r in report.results))


if __name__ == "__main__":
    unittest.main()
