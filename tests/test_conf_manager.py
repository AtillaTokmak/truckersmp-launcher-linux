"""truckersmp-cli.conf yorum koruma, yedek alma ve ucuncu parti program yonetimi testleri."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from truckersmp_launcher.conf_manager import (
    ThirdPartyProgram,
    delete_thirdparty_program,
    read_thirdparty_programs,
    trucksbook_template,
    trucky_template,
    upsert_thirdparty_program,
)

SAMPLE_CONF = """# Ust seviye kullanici yorumu
[DEFAULT]
; Noktali virgul yorumu
rendering-backend = dx11
custom-unknown-setting = keep-me

[ets2mp]
# Kullanici notu
without-rich-presence = false

[thirdparty.ets2mp.trucksbook]
# TrucksBook ayari
executable = C:\\Program Files (x86)\\TrucksBook Client\\TB Client.exe
wait = 30
extra-unknown-key = untouched
"""


class TestConfManager(unittest.TestCase):
    def test_preserves_comments_unknown_keys_and_creates_backup_on_upsert(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            conf = Path(tmp) / "truckersmp-cli.conf"
            conf.write_text(SAMPLE_CONF, encoding="utf-8")

            # Mevcut TrucksBook kaydini guncelle
            updated = ThirdPartyProgram(
                name="trucksbook",
                scope="ets2mp",
                executable=r"C:\Tools\TB Client.exe",
                wait=45,
                wants_rich_presence=True,
            )
            bak = upsert_thirdparty_program(conf, updated)
            self.assertIsNotNone(bak)
            self.assertTrue(bak.is_file())
            self.assertEqual(bak.read_text(encoding="utf-8"), SAMPLE_CONF)

            new_text = conf.read_text(encoding="utf-8")
            self.assertIn("# Ust seviye kullanici yorumu", new_text)
            self.assertIn("; Noktali virgul yorumu", new_text)
            self.assertIn("custom-unknown-setting = keep-me", new_text)
            self.assertIn("# Kullanici notu", new_text)
            self.assertIn("# TrucksBook ayari", new_text)
            self.assertIn("extra-unknown-key = untouched", new_text)
            self.assertIn(r"executable = C:\Tools\TB Client.exe", new_text)
            self.assertIn("wait = 45", new_text)
            self.assertIn("wants-rich-presence = true", new_text)

            progs = read_thirdparty_programs(conf)
            self.assertEqual(len(progs), 1)
            self.assertEqual(progs[0], updated)

    def test_add_rename_and_delete_thirdparty_program(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            conf = Path(tmp) / "truckersmp-cli.conf"
            conf.write_text(SAMPLE_CONF, encoding="utf-8")

            trucky = trucky_template()
            upsert_thirdparty_program(conf, trucky)
            progs = read_thirdparty_programs(conf)
            self.assertEqual([p.section_name for p in progs], ["thirdparty.ets2mp.trucksbook", "thirdparty.trucky"])

            # Yeniden kapsam degistir
            trucky_ets2 = ThirdPartyProgram(
                name="trucky",
                scope="ets2mp",
                executable=trucky.executable,
                wait=20,
                wants_rich_presence=False,
            )
            upsert_thirdparty_program(conf, trucky_ets2, old_section_name="thirdparty.trucky")
            progs = read_thirdparty_programs(conf)
            self.assertEqual([p.section_name for p in progs], ["thirdparty.ets2mp.trucksbook", "thirdparty.ets2mp.trucky"])

            # Sil ve diger bolumlerin + yorumlarin korundugunu dogrula
            bak = delete_thirdparty_program(conf, "thirdparty.ets2mp.trucky")
            self.assertIsNotNone(bak)
            text = conf.read_text(encoding="utf-8")
            self.assertNotIn("[thirdparty.ets2mp.trucky]", text)
            self.assertIn("# Ust seviye kullanici yorumu", text)
            self.assertIn("[thirdparty.ets2mp.trucksbook]", text)

    def test_templates_are_valid(self) -> None:
        self.assertEqual(trucksbook_template().section_name, "thirdparty.ets2mp.trucksbook")
        self.assertEqual(trucky_template().section_name, "thirdparty.trucky")


if __name__ == "__main__":
    unittest.main()
