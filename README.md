# TruckersMP Launcher (Linux)

[`truckersmp-cli`](https://github.com/truckersmp-cli/truckersmp-cli) aracını backend olarak kullanan, Linux + native Steam + Proton için PySide6 masaüstü başlatıcısı.

> **Kaynak ve Lisans:** Bu uygulama `truckersmp-cli`'yi kopyalamaz veya fork'lamaz; yalnızca sistemde kurulu `truckersmp-cli` komutunu backend olarak çağırır.
> - **TruckersMP Launcher:** MIT License ([LICENSE](LICENSE))
> - **truckersmp-cli:** MIT License (`© 2017 lhark`, https://github.com/truckersmp-cli/truckersmp-cli)

## Özellikler
- **Ana Ekran:** ETS2 / ATS (Çok Oyunculu & Tek Oyunculu), Proton (`Proton 10.0` varsayılan), Grafik (`dx11` varsayılan), Başlat (`start`), Kapat (`kill`), canlı log çıktısı ve Launcher / Oyun / TMP log kısayolları.
- **Ayarlar:** ETS2 ve ATS için ayrı oyun ve prefix klasörü, oyun parametreleri, ortak mod klasörü, Proton, Steam Linux Runtime ve grafik modu — otomatik keşif, elle düzenleme ve **Varsayılana Dön**.
- **Gelişmiş & Üçüncü Parti Programlar:** Yorumları ve bilinmeyen ayarları koruyan, yazmadan önce otomatik `.bak` yedeği alan `truckersmp-cli.conf` yöneticisi (TrucksBook, Trucky şablonları dahil), Discord Rich Presence, Wine/Flatpak Steam seçenekleri, Steam Proton için kilitli `--skip-update-proton` koruması ve pip/pipx/venv kurulumunda devre dışı `--self-update`.
- **Güncellemeler:** Açılışta arayüzü dondurmadan arka planda kontrol (internet yoksa sessizce geçer, onay olmadan kurmaz); Oyun, TruckersMP mod dosyaları, `truckersmp-cli` ve Launcher (GitHub Releases) ayrı ayrı gösterilir. Kurulu oyun sürümü TruckersMP'nin desteklediğinden yeniyse başlatmadan önce uyarır. Steam kütüphanesindeki oyun klasöründe SteamCMD kapalıdır (yerine Steam Betalar rehberi gösterilir).
- **İlk Açılış Kontrolü:** Steam, oyun, Proton, Steam Linux Runtime ve `truckersmp-cli` kontrolü; `truckersmp-cli` eksikse PyPI'dan izole kurulum (`pipx` veya `venv`).
- **Kalıcı Loglama:** `~/.local/state/truckersmp-launcher/launcher.log` (rotasyonlu).

---

## Kurulum

### Fedora (RPM — Önerilen, Test Edildi)
```bash
./packaging/build-rpm.sh
sudo dnf install build/rpmbuild/RPMS/noarch/truckersmp-launcher-0.1.0-1.*.noarch.rpm
```
Kaldırmak için:
```bash
sudo dnf remove truckersmp-launcher
```

### Debian 13 (Trixie) / Ubuntu 26.04+ (DEB — Debian 13 Distrobox'ta derlendi, kuruldu ve doğrulandı)
> **Not:** Debian 13 (`trixie`) üzerinde Distrobox içinde `.deb` derleme, kurulum, `truckersmp-launcher --version` ve PySide6 offscreen açılış testi doğrulandı. **Ubuntu** üzerinde canlı test edilmedi.
> Debian 13 (Trixie) ve Ubuntu 26.04+ depolarında PySide6 parçalı paketler halindedir: `python3-pyside6.qtcore`, `python3-pyside6.qtgui`, `python3-pyside6.qtwidgets`.
> **Ubuntu 24.04 LTS (`noble`)** resmi depolarında `python3-pyside6.*` bulunmadığından Ubuntu 24.04 için aşağıdaki `pipx` yöntemi önerilir.

```bash
./packaging/build-deb.sh
sudo apt install ./build/deb/truckersmp-launcher_0.1.0-1_all.deb
```

### Arch Linux (PKGBUILD / AUR — Arch Distrobox'ta derlendi, kuruldu ve doğrulandı)
> **Not:** Arch Linux üzerinde Distrobox içinde `.pkg.tar.zst` derleme (`makepkg`), kurulum (`pacman -U`), `truckersmp-launcher --version` ve PySide6 offscreen açılış testi doğrulandı. Canlı masaüstü/oyun açılışı Arch üzerinde test edilmedi.

```bash
./packaging/build-arch.sh
sudo pacman -U ./build/arch/truckersmp-launcher-0.1.0-1-any.pkg.tar.zst
```

### Tüm Dağıtımlar (`pipx`)
```bash
pipx install .
truckersmp-launcher --install-desktop
```

---

## Test Edilmemiş Özellikler ve Ortamlar
Aşağıdaki öğeler canlı çalıştırılarak **test edilmedi**:
- **Wine modu (`-w`)** ve Windows Steam akışı
- **Flatpak Steam (`-f`)**
- **Ubuntu 24.04 / 26.04** native ortamında canlı kurulum/çalıştırma
- **Debian / Arch** üzerinde canlı masaüstü/oyun başlatma (yalnızca Distrobox içinde build, kurulum, offscreen Qt açılışı ve kaldırma doğrulandı)
- **SteamCMD ile ayrı klasörde gerçek oyun `update`/`downgrade` indirmesi**
- **American Truck Simulator (`ats` / `atsmp`)** canlı başlatma (bu makinede ATS kurulu değil)

## Geliştirme ve Testler
```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
desktop-file-validate data/truckersmp-launcher.desktop
```
