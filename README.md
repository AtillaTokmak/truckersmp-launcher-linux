# TruckersMP Launcher (Linux)

A PySide6 desktop launcher for Linux that wraps [`truckersmp-cli`](https://github.com/truckersmp-cli/truckersmp-cli) as its backend, built for native Steam + Proton setups (primarily tested on Fedora KDE).

> **Attribution & License:** This project does **not** copy, vendor, or fork `truckersmp-cli`. It invokes the installed `truckersmp-cli` binary as an external backend.
> - **TruckersMP Launcher:** MIT License ([LICENSE](LICENSE))
> - **truckersmp-cli:** MIT License (`© 2017 lhark`, https://github.com/truckersmp-cli/truckersmp-cli)

---

## Features

- **Main Screen:** Launch and stop Euro Truck Simulator 2 (`ets2mp` / `ets2`) and American Truck Simulator (`atsmp` / `ats`), select Proton (`Proton 10.0` default) and graphics backend (`dx11` default, `gl`, `auto`), view live stdout/stderr output, and quickly open launcher logs, game logs (`game.log.txt`), and TruckersMP logs.
- **Per-Game Settings:** Separate game directory, Proton/Wine prefix directory, and launch options (`-nointro -64bit` default) for ETS2 and ATS, plus shared TruckersMP mod directory, Proton, Steam Linux Runtime, and graphics backend settings. Auto-discovers multi-disk Steam libraries via `libraryfolders.vdf` and matches Proton to its required Steam Linux Runtime via `toolmanifest.vdf` (`require_tool_appid`), with manual overrides and per-field / global reset to defaults.
- **First-Run Preflight Check:** Verifies Steam, ETS2/ATS, Proton, Steam Linux Runtime, and `truckersmp-cli`, with actionable remediation steps and one-click PyPI installation (`pipx` or isolated user `venv`) when `truckersmp-cli` is missing.
- **Advanced Options & Third-Party Apps:**
  - Safe, line-preserving `truckersmp-cli.conf` editor that creates a `.bak` backup before every write and preserves comments and unrecognized sections/keys; manages `[thirdparty.*]` entries with TrucksBook and Trucky templates.
  - Exposes `truckersmp-cli` flags (Discord Rich Presence, Steam Overlay, Steam Runtime, wined3d, native `d3dcompiler_47`, verbosity `-v`/`-vv`, custom logfile/configfile, Wine and Flatpak Steam modes, and SteamCMD options).
  - Safety guards: `--skip-update-proton` is locked enabled when Proton resides in a Steam library; `--self-update` is disabled for `pip`/`pipx`/`venv`/package-managed `truckersmp-cli` installations.
- **Updates Tab & Pre-Launch Version Guard:**
  - Non-blocking background update check (`QThread`) on startup; silently skips when offline and never installs anything without explicit user approval.
  - Displays separate status for the game (reads PE `FileVersion` from `eurotrucks2.exe`/`amtrucks.exe` vs. TruckersMP API `/v2/version`), TruckersMP mod files, `truckersmp-cli` (PyPI), and the launcher itself (GitHub Releases).
  - Warns before launching multiplayer if the installed game version is newer than what TruckersMP currently supports, suggesting the matching `temporary_X_Y` Steam beta branch.
  - Disables SteamCMD `update`/`downgrade` when the game directory is inside a Steam library (showing Steam Beta branch instructions instead); when enabled on a separate launcher-managed directory, prompts for confirmation before closing Steam and runs interactively in a real terminal without ever saving or logging passwords or Steam Guard codes.
- **Persistent Logging & Lightweight CLI:** Rotating logs at `${XDG_STATE_HOME:-~/.local/state}/truckersmp-launcher/launcher.log`. PySide6 is imported lazily in `src/truckersmp_launcher/main.py` only when launching the GUI, so `--version`, `--install-desktop`, and all 30 unit tests run without requiring Qt.

---

## Packaging & Release Policy

- **First public release (`v0.1.0`):** Prebuilt binary packages are published for **Fedora (RPM)**, **Debian 13 (DEB)**, and **Arch Linux (`.pkg.tar.zst`)**.
- **Future releases (after `v0.1.0`):** Only the **Fedora RPM** will be officially built and published by the maintainer. Debian and Arch users can build packages directly from source using the scripts and instructions below. Community contributions, packaging fixes, and third-party maintenance (such as AUR packages) are welcome.

---

## End-User Installation

### Fedora (Official RPM)

Download `truckersmp-launcher-0.1.0-1.fc45.noarch.rpm` from the GitHub Releases page and install with `dnf`:

```bash
sudo dnf install ./truckersmp-launcher-0.1.0-1.fc45.noarch.rpm
```

To remove:

```bash
sudo dnf remove truckersmp-launcher
```

### Debian 13 (Trixie) & Ubuntu 26.04+ (DEB)

> **Ubuntu 24.04 LTS (`noble`) note:** Official Ubuntu 24.04 repositories do not ship `python3-pyside6.*` packages. On Ubuntu 24.04 LTS, use the [`pipx` installation](#universal-installation-pipx) below.

Download `truckersmp-launcher_0.1.0-1_all.deb` from the `v0.1.0` release and install with `apt`:

```bash
sudo apt install ./truckersmp-launcher_0.1.0-1_all.deb
```

To remove:

```bash
sudo apt remove truckersmp-launcher
```

### Arch Linux (`.pkg.tar.zst`)

Download `truckersmp-launcher-0.1.0-1-any.pkg.tar.zst` from the `v0.1.0` release and install with `pacman`:

```bash
sudo pacman -U ./truckersmp-launcher-0.1.0-1-any.pkg.tar.zst
```

To remove:

```bash
sudo pacman -R truckersmp-launcher
```

### Universal Installation (`pipx`)

Works on any Linux distribution (including Ubuntu 24.04 LTS):

```bash
pipx install .
truckersmp-launcher --install-desktop
```

`--install-desktop` installs the user-level `.desktop` entry and SVG icon into `~/.local/share/applications/` and `~/.local/share/icons/hicolor/scalable/apps/`.

---

## Building Packages from Source (Maintainers & Developers)

The repository includes three ready-to-use packaging scripts under `packaging/`:

- `packaging/build-rpm.sh` — builds Fedora `noarch` RPM and SRPM into `build/rpmbuild/`
- `packaging/build-deb.sh` — builds Debian `.deb` into `build/deb/`
- `packaging/build-arch.sh` — builds Arch `.pkg.tar.zst` into `build/arch/`

### 1. Building the Fedora RPM

Install Fedora build dependencies:

```bash
sudo dnf install -y rpm-build python3-devel pyproject-rpm-macros python3-setuptools desktop-file-utils
```

Build the RPM (runs `desktop-file-validate` and all 30 unit tests during `%check`):

```bash
./packaging/build-rpm.sh
```

Output: `build/rpmbuild/RPMS/noarch/truckersmp-launcher-0.1.0-1.<dist>.noarch.rpm`

### 2. Building the Debian DEB Package (Debian 13 / Ubuntu 26.04+)

Install Debian build dependencies:

```bash
sudo apt-get update
sudo apt-get install -y \
  debhelper dh-python pybuild-plugin-pyproject \
  python3-all python3-setuptools \
  python3-pyside6.qtcore python3-pyside6.qtgui python3-pyside6.qtwidgets \
  desktop-file-utils dpkg-dev fakeroot hicolor-icon-theme
```

Build using the repository script:

```bash
./packaging/build-deb.sh
```

Or manually with `dpkg-buildpackage`:

```bash
cp -r packaging/debian debian
dpkg-buildpackage -us -uc -b
```

Output: `build/deb/truckersmp-launcher_0.1.0-1_all.deb`

### 3. Building the Arch Linux Package

Install Arch build dependencies:

```bash
sudo pacman -Syu --needed \
  base-devel python-build python-installer python-setuptools python-wheel \
  pyside6 hicolor-icon-theme desktop-file-utils
```

Build using the repository script:

```bash
./packaging/build-arch.sh
```

Or build and install directly with `makepkg`:

```bash
# After creating build/arch/truckersmp-launcher-0.1.0.tar.gz and copying packaging/arch/PKGBUILD:
cd build/arch
makepkg -si
```

Output: `build/arch/truckersmp-launcher-0.1.0-1-any.pkg.tar.zst`

### 4. Building Debian 13 and Arch Packages from Fedora via Distrobox

If you are on Fedora, you can build both packages cleanly inside Distrobox containers without modifying your host system:

```bash
# Create containers (once)
distrobox create --name debian-build --image docker.io/library/debian:13
distrobox create --name arch-build --image docker.io/library/archlinux:latest

# Install build dependencies inside each container
distrobox enter debian-build -- sudo apt-get update
distrobox enter debian-build -- sudo apt-get install -y \
  debhelper dh-python pybuild-plugin-pyproject python3-all python3-setuptools \
  python3-pyside6.qtcore python3-pyside6.qtgui python3-pyside6.qtwidgets \
  desktop-file-utils dpkg-dev fakeroot hicolor-icon-theme

distrobox enter arch-build -- sudo pacman -Syu --noconfirm \
  base-devel python-build python-installer python-setuptools python-wheel \
  pyside6 hicolor-icon-theme desktop-file-utils

# Build packages (no sudo required)
distrobox enter debian-build -- ./packaging/build-deb.sh
distrobox enter arch-build -- ./packaging/build-arch.sh
```

---

## Testing Status & Known Limitations

### Verified
- **Fedora 45 KDE:** RPM build, `dnf` install/uninstall/reinstall, launching from KDE application menu, configuration persistence, and live **ETS2MP** launch (`Proton 10.0`, `dx11`, native RPM Steam with secondary-disk library).
- **Debian 13 (`debian-build` Distrobox):** `.deb` build (`dpkg-buildpackage`), `30/30` unit tests, `desktop-file-validate`, `apt-get install`, `truckersmp-launcher --version`, PySide6 offscreen GUI startup (`QT_QPA_PLATFORM=offscreen`), and `apt-get remove`.
- **Arch Linux (`arch-build` Distrobox):** `.pkg.tar.zst` build (`makepkg`), `30/30` unit tests, `desktop-file-validate`, `pacman -U`, `truckersmp-launcher --version`, PySide6 offscreen GUI startup (`QT_QPA_PLATFORM=offscreen`), and `pacman -R`.

*(Note: Offscreen GUI startup confirms packaging, imports, and Qt window initialization, and is **not** a substitute for full live desktop/game testing.)*

### Untested / Experimental
The following features and environments have **not** been tested live and should be treated as experimental:
- Live desktop/game launch on **Debian** and **Arch Linux**
- Native installation on **Ubuntu 24.04** and **Ubuntu 26.04**
- **Wine mode** (`-w`) and Windows Steam inside a Wine prefix
- **Flatpak Steam** (`-f`)
- **American Truck Simulator** (`ats` / `atsmp`) live launch
- Live **SteamCMD** game `update`/`downgrade` downloads in a separate non-Steam directory

---

## Troubleshooting

- **`truckersmp-cli` not found:** Open **System Check** (`Sistem kontrolü`) inside the launcher and use the PyPI installer button, or install manually with `pipx install truckersmp-cli`.
- **Game version newer than TruckersMP supports:** For Steam-managed libraries, open Steam → Library → Right-click the game → **Properties → Betas** and select the `temporary_X_Y` branch shown in the launcher warning.
- **Logs:** Launcher logs are stored at `~/.local/state/truckersmp-launcher/launcher.log`. Game and TruckersMP logs can be opened directly from the Main Screen footer buttons.

---

## Running Unit Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
desktop-file-validate data/truckersmp-launcher.desktop
```
