"""Yorumlari ve bilinmeyen ayarlari koruyarak truckersmp-cli.conf yoneten modul."""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

_SECTION_RE = re.compile(r"^\s*\[([^\]]+)\]\s*(?:[#;].*)?$")
_KV_RE = re.compile(r"^(\s*)([^#;=\s][^=]*?)\s*=\s*(.*?)\s*$")

VALID_SCOPES = ("all", "ets2mp", "ets2", "atsmp", "ats")


def default_truckersmp_conf_path(home: Path | None = None) -> Path:
    """$XDG_CONFIG_HOME/truckersmp-cli/truckersmp-cli.conf yolunu dondurur."""
    env_dir = os.environ.get("XDG_CONFIG_HOME")
    if env_dir and home is None:
        return Path(env_dir) / "truckersmp-cli" / "truckersmp-cli.conf"
    base = home if home is not None else Path.home()
    return base / ".config" / "truckersmp-cli" / "truckersmp-cli.conf"


@dataclass(frozen=True)
class ThirdPartyProgram:
    """[thirdparty.<name>] veya [thirdparty.<gamemode>.<name>] bolumu."""

    name: str
    scope: str  # "all", "ets2mp", "ets2", "atsmp", "ats"
    executable: str
    wait: int = 0
    wants_rich_presence: bool = False

    @property
    def section_name(self) -> str:
        clean_name = self.name.strip()
        if self.scope == "all" or not self.scope:
            return f"thirdparty.{clean_name}"
        return f"thirdparty.{self.scope}.{clean_name}"


def _parse_section_header(section: str) -> tuple[str, str] | None:
    """thirdparty.* basligini (scope, name) olarak ayristirir; degilse None."""
    if not section.startswith("thirdparty."):
        return None
    parts = section.split(".")
    if len(parts) == 2 and parts[1].strip():
        return ("all", parts[1].strip())
    if len(parts) == 3 and parts[1].strip() in VALID_SCOPES[1:] and parts[2].strip():
        return (parts[1].strip(), parts[2].strip())
    return None


def _parse_bool(raw: str) -> bool:
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _split_blocks(text: str) -> list[tuple[str | None, list[str]]]:
    """INI dosyasini (section_name_or_None, lines) bloklarina ayirir; yorum/bos satirlari korur."""
    blocks: list[tuple[str | None, list[str]]] = []
    current_section: str | None = None
    current_lines: list[str] = []

    for line in text.splitlines(keepends=True):
        m = _SECTION_RE.match(line)
        if m:
            if current_lines or current_section is not None:
                blocks.append((current_section, current_lines))
            current_section = m.group(1).strip()
            current_lines = [line]
        else:
            current_lines.append(line)

    if current_lines or current_section is not None:
        blocks.append((current_section, current_lines))
    return blocks


def read_thirdparty_programs(conf_path: Path) -> list[ThirdPartyProgram]:
    """Conf dosyasindaki tum [thirdparty.*] bolumlerini okur."""
    if not conf_path.is_file():
        return []
    text = conf_path.read_text(encoding="utf-8", errors="ignore")
    programs: list[ThirdPartyProgram] = []

    for section, lines in _split_blocks(text):
        if section is None:
            continue
        parsed = _parse_section_header(section)
        if parsed is None:
            continue
        scope, name = parsed
        kv: dict[str, str] = {}
        for line in lines[1:]:
            m = _KV_RE.match(line)
            if m:
                kv[m.group(2).strip().lower()] = m.group(3).strip()
        executable = kv.get("executable", "")
        if not executable:
            continue
        try:
            wait = max(0, int(kv.get("wait", "0")))
        except ValueError:
            wait = 0
        wants_rp = _parse_bool(kv.get("wants-rich-presence", "false"))
        programs.append(
            ThirdPartyProgram(
                name=name,
                scope=scope,
                executable=executable,
                wait=wait,
                wants_rich_presence=wants_rp,
            )
        )
    return programs


def backup_conf_file(conf_path: Path) -> Path | None:
    """Mevcut conf dosyasini yazmadan once .bak olarak yedekler."""
    if not conf_path.is_file():
        return None
    backup_path = conf_path.with_name(conf_path.name + ".bak")
    shutil.copy2(conf_path, backup_path)
    return backup_path


def _update_section_lines(lines: list[str], updates: dict[str, str | None]) -> list[str]:
    """Tek bir bolum icindeki anahtarlari yorumlari ve bilinmeyen anahtarlari koruyarak gunceller."""
    remaining = {k.lower(): (k, v) for k, v in updates.items()}
    new_lines: list[str] = []

    # Baslik satiri
    if lines:
        header = lines[0]
        if not header.endswith("\n"):
            header += "\n"
        new_lines.append(header)

    trailing_blanks: list[str] = []
    body = lines[1:] if len(lines) > 1 else []
    while body and body[-1].strip() == "":
        trailing_blanks.insert(0, body.pop())

    for line in body:
        m = _KV_RE.match(line)
        if m:
            indent, raw_key, _raw_val = m.group(1), m.group(2).strip(), m.group(3)
            lower_key = raw_key.lower()
            if lower_key in remaining:
                key_name, new_val = remaining.pop(lower_key)
                if new_val is not None:
                    new_lines.append(f"{indent}{key_name} = {new_val}\n")
                # new_val is None ise anahtari kaldir
                continue
        new_lines.append(line if line.endswith("\n") else line + "\n")

    for _lower_key, (key_name, new_val) in remaining.items():
        if new_val is not None:
            new_lines.append(f"{key_name} = {new_val}\n")

    new_lines.extend(trailing_blanks)
    return new_lines


def upsert_thirdparty_program(
    conf_path: Path,
    program: ThirdPartyProgram,
    old_section_name: str | None = None,
) -> Path | None:
    """
    Ucuncu parti program bolumunu ekler/gunceller.
    Yazmadan once yedek alir; tum yorumlari ve bilinmeyen bolum/ayarlari korur.
    Yedek dosya yolunu (dosya onceden varsa) dondurur.
    """
    if not program.name.strip():
        raise ValueError("Program adı boş olamaz.")
    if not program.executable.strip():
        raise ValueError("Çalıştırılabilir dosya yolu boş olamaz.")

    conf_path.parent.mkdir(parents=True, exist_ok=True)
    backup_path = backup_conf_file(conf_path)
    original_text = conf_path.read_text(encoding="utf-8") if conf_path.is_file() else ""
    blocks = _split_blocks(original_text)

    target_section = program.section_name
    match_section = old_section_name or target_section
    updates: dict[str, str | None] = {
        "executable": program.executable.strip(),
        "wait": str(max(0, int(program.wait))) if program.wait > 0 else None,
        "wants-rich-presence": "true" if program.wants_rich_presence else None,
    }

    updated = False
    new_blocks: list[tuple[str | None, list[str]]] = []
    for section, lines in blocks:
        if section == match_section and not updated:
            lines_copy = list(lines)
            if target_section != match_section:
                lines_copy[0] = f"[{target_section}]\n"
            new_blocks.append((target_section, _update_section_lines(lines_copy, updates)))
            updated = True
        elif section == target_section and old_section_name and target_section != old_section_name:
            # Yeniden adlandirmada ayni isimde baska bolum varsa tekillestir
            continue
        else:
            new_blocks.append((section, lines))

    if not updated:
        if new_blocks:
            last_lines = new_blocks[-1][1]
            if last_lines and not last_lines[-1].endswith("\n"):
                last_lines[-1] += "\n"
            if last_lines and last_lines[-1].strip() != "":
                last_lines.append("\n")
        fresh_lines = _update_section_lines([f"[{target_section}]\n"], updates)
        new_blocks.append((target_section, fresh_lines))

    output = "".join("".join(lines) for _sec, lines in new_blocks)
    conf_path.write_text(output, encoding="utf-8")
    return backup_path


def delete_thirdparty_program(conf_path: Path, section_name: str) -> Path | None:
    """Belirtilen [thirdparty.*] bolumunu siler; yedek alir ve kalan her seyi korur."""
    if not conf_path.is_file():
        return None
    backup_path = backup_conf_file(conf_path)
    original_text = conf_path.read_text(encoding="utf-8")
    blocks = _split_blocks(original_text)
    remaining = [(sec, lines) for sec, lines in blocks if sec != section_name]
    output = "".join("".join(lines) for _sec, lines in remaining)
    conf_path.write_text(output, encoding="utf-8")
    return backup_path


def trucksbook_template() -> ThirdPartyProgram:
    return ThirdPartyProgram(
        name="trucksbook",
        scope="ets2mp",
        executable=r"C:\Program Files (x86)\TrucksBook Client\TB Client.exe",
        wait=30,
        wants_rich_presence=False,
    )


def trucky_template() -> ThirdPartyProgram:
    return ThirdPartyProgram(
        name="trucky",
        scope="all",
        executable=str(Path.home() / "Downloads" / "trucky" / "trucky.exe"),
        wait=45,
        wants_rich_presence=False,
    )
