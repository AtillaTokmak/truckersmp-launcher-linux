"""SteamCMD gibi etkilesimli islemleri gercek bir terminal emulatorde baslatma yardimcisi."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from typing import Callable


def find_terminal_emulator(
    which_func: Callable[[str], str | None] = shutil.which,
    env: dict[str, str] | None = None,
) -> tuple[str, list[str]] | None:
    """
    Sistemde mevcut bir gercek terminal emulatorunu bulur.
    (terminal_yolu, calistirma_bayraklari) dondurur; bulunamazsa None.
    """
    environ = env if env is not None else dict(os.environ)
    candidates: list[tuple[str, list[str]]] = []

    custom = environ.get("TERMINAL", "").strip()
    if custom:
        candidates.append((custom, ["-e"]))

    candidates.extend(
        [
            ("konsole", ["-e"]),
            ("kitty", ["-e"]),
            ("alacritty", ["-e"]),
            ("gnome-terminal", ["--"]),
            ("xfce4-terminal", ["-e"]),
            ("xterm", ["-e"]),
        ]
    )

    for binary, flags in candidates:
        resolved = which_func(binary)
        if resolved:
            return (resolved, flags)
    return None


def build_terminal_command(
    command: list[str],
    which_func: Callable[[str], str | None] = shutil.which,
    env: dict[str, str] | None = None,
) -> list[str] | None:
    """
    Verilen komutu gercek bir terminal icinde (bitince Enter bekleyerek) calistiracak
    tam argv listesini olusturur. Sifre veya Steam Guard kodu asla argumanlara eklenmez.
    """
    term = find_terminal_emulator(which_func=which_func, env=env)
    if term is None:
        return None
    term_bin, flags = term
    quoted = " ".join(shlex.quote(arg) for arg in command)
    shell_script = (
        f"{quoted}\n"
        "status=$?\n"
        "echo ''\n"
        "echo \"İşlem tamamlandı (çıkış kodu: $status).\"\n"
        "read -r -p 'Kapatmak için Enter tuşuna bas...'\n"
        "exit $status\n"
    )
    if os.path.basename(term_bin) == "xfce4-terminal":
        return [term_bin, "-x", "bash", "-c", shell_script]
    return [term_bin, *flags, "bash", "-c", shell_script]


def launch_in_terminal(command: list[str]) -> bool:
    """Komutu gercek bir terminalde baslatir. Baslatilamazsa False dondurur."""
    full_cmd = build_terminal_command(command)
    if full_cmd is None:
        return False
    subprocess.Popen(full_cmd, start_new_session=True)
    return True
