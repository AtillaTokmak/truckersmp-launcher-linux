# TruckersMP Launcher (Fedora KDE)

`truckersmp-cli` aracını backend olarak kullanan, Linux + native RPM Steam için PySide6 masaüstü başlatıcısı.

## Özellikler
- Steam `libraryfolders.vdf` üzerinden çoklu disk / harici Steam kütüphanesi keşfi
- Proton sürümlerini ve `toolmanifest.vdf` (`require_tool_appid`) üzerinden eşleşen Steam Linux Runtime'ı otomatik bulma
- İlk açılışta sistem hazırlık kontrolü (Steam, ETS2/ATS, Proton, Steam Linux Runtime, `truckersmp-cli`) ve eksik bileşenler için Türkçe yönlendirme
- `truckersmp-cli` eksikse PyPI üzerinden tek tıkla izole kullanıcı ortamına (`pipx` veya `venv`) kurulum
- Arayüzde canlı çıktı/hata görünümü ve `~/.local/state/truckersmp-launcher/launcher.log` dosyasına kalıcı rotasyonlu loglama
- Fedora KDE için `.desktop` dosyası, SVG ikon ve `dnf` ile kurulup kaldırılabilen `noarch` RPM paketi

## Testleri Çalıştırma
```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## RPM Build
```bash
rpmbuild -ba packaging/truckersmp-launcher.spec
```
