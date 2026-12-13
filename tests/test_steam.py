"""Steam kutuphane kesfi ve Proton-runtime eslestirme birim testleri."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from truckersmp_launcher.steam import (
    discover_games,
    discover_libraries,
    discover_protons,
    find_app_dir,
    match_runtime,
    parse_libraryfolders_vdf,
    prefix_dir_for_game,
    read_required_runtime_appid,
)


class TestLibraryDiscovery(unittest.TestCase):
    def test_discovers_main_and_secondary_disk_libraries_deduplicated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            steam_root = root / ".local" / "share" / "Steam"
            main_apps = steam_root / "steamapps"
            main_apps.mkdir(parents=True)

            second_lib = root / "secondary_disk" / "SteamLibrary"
            second_apps = second_lib / "steamapps"
            second_apps.mkdir(parents=True)

            missing_lib = root / "unmounted_disk" / "SteamLibrary"

            symlink_lib = root / "link_to_second"
            symlink_lib.symlink_to(second_lib)

            vdf = main_apps / "libraryfolders.vdf"
            vdf.write_text(
                f'''"libraryfolders"
{{
    "0"
    {{
        "path"        "{steam_root}"
    }}
    "1"
    {{
        "path"        "{second_lib}"
    }}
    "2"
    {{
        "path"        "{symlink_lib}"
    }}
    "3"
    {{
        "path"        "{missing_lib}"
    }}
}}
''',
                encoding="utf-8",
            )

            libs = discover_libraries(steam_root=steam_root)
            self.assertEqual(libs, [main_apps.resolve(), second_apps.resolve()])

    def test_missing_vdf_returns_only_main_library(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            steam_root = Path(tmp) / "Steam"
            main_apps = steam_root / "steamapps"
            main_apps.mkdir(parents=True)

            libs = discover_libraries(steam_root=steam_root)
            self.assertEqual(libs, [main_apps.resolve()])

    def test_parse_vdf_handles_missing_file(self) -> None:
        self.assertEqual(parse_libraryfolders_vdf(Path("/nonexistent/libraryfolders.vdf")), [])

    def test_find_app_dir_and_discover_games_on_secondary_library(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lib1 = root / "lib1" / "steamapps"
            lib2 = root / "lib2" / "steamapps"
            (lib1 / "common").mkdir(parents=True)
            ets2_dir = lib2 / "common" / "Euro Truck Simulator 2"
            ets2_dir.mkdir(parents=True)

            found = find_app_dir("Euro Truck Simulator 2", libraries=[lib1, lib2])
            self.assertEqual(found, ets2_dir)

            games = discover_games(libraries=[lib1, lib2])
            self.assertEqual(games, {"Euro Truck Simulator 2": ets2_dir})
            self.assertEqual(
                prefix_dir_for_game(ets2_dir, "227300"),
                lib2 / "compatdata" / "227300",
            )


class TestProtonRuntimeMatching(unittest.TestCase):
    def _create_proton(self, lib: Path, name: str, req_appid: str | None, with_exec: bool = True) -> Path:
        pdir = lib / "common" / name
        pdir.mkdir(parents=True)
        if with_exec:
            (pdir / "proton").write_text("#!/bin/sh\n", encoding="utf-8")
        if req_appid is not None:
            (pdir / "toolmanifest.vdf").write_text(
                f'"manifest"\n{{\n  "require_tool_appid" "{req_appid}"\n}}\n',
                encoding="utf-8",
            )
        return pdir

    def test_matches_sniper_and_runtime4_across_libraries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lib1 = root / "main" / "steamapps"
            lib2 = root / "disk2" / "steamapps"

            p10 = self._create_proton(lib1, "Proton 10.0", "1628350")
            p11 = self._create_proton(lib2, "Proton 11.0", "4183110")
            # Missing proton executable should be ignored
            self._create_proton(lib1, "Proton Broken", "1628350", with_exec=False)

            sniper = lib1 / "common" / "SteamLinuxRuntime_sniper"
            sniper.mkdir(parents=True)
            rt4 = lib2 / "common" / "SteamLinuxRuntime_4"
            rt4.mkdir(parents=True)

            protons = discover_protons(libraries=[lib1, lib2])
            by_name = {p.name: p for p in protons}
            self.assertEqual(set(by_name.keys()), {"Proton 10.0", "Proton 11.0"})

            self.assertEqual(by_name["Proton 10.0"].path, p10.resolve())
            self.assertEqual(by_name["Proton 10.0"].required_runtime_appid, "1628350")
            self.assertEqual(by_name["Proton 10.0"].runtime_folder, "SteamLinuxRuntime_sniper")
            self.assertEqual(by_name["Proton 10.0"].runtime_path, sniper)

            self.assertEqual(by_name["Proton 11.0"].path, p11.resolve())
            self.assertEqual(by_name["Proton 11.0"].required_runtime_appid, "4183110")
            self.assertEqual(by_name["Proton 11.0"].runtime_folder, "SteamLinuxRuntime_4")
            self.assertEqual(by_name["Proton 11.0"].runtime_path, rt4)

    def test_unknown_runtime_appid_or_missing_runtime_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lib = root / "main" / "steamapps"
            p_missing_rt = self._create_proton(lib, "Proton 10.0", "1628350")
            p_unknown = self._create_proton(lib, "Proton Custom", "9999999")
            p_no_manifest = self._create_proton(lib, "Proton NoManifest", None)

            self.assertEqual(
                match_runtime(p_missing_rt, libraries=[lib]),
                ("1628350", "SteamLinuxRuntime_sniper", None),
            )
            self.assertEqual(
                match_runtime(p_unknown, libraries=[lib]),
                ("9999999", None, None),
            )
            self.assertEqual(read_required_runtime_appid(p_no_manifest), None)
            self.assertEqual(
                match_runtime(p_no_manifest, libraries=[lib]),
                (None, None, None),
            )


if __name__ == "__main__":
    unittest.main()
