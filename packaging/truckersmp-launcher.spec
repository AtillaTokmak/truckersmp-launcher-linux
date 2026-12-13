Name:           truckersmp-launcher
Version:        0.1.0
Release:        1%{?dist}
Summary:        Linux (Fedora KDE) icin truckersmp-cli tabanli PySide6 baslatici

License:        MIT
URL:            https://github.com/truckersmp-cli/truckersmp-cli
Source0:        %{name}-%{version}.tar.gz

BuildArch:      noarch

BuildRequires:  python3-devel
BuildRequires:  pyproject-rpm-macros
BuildRequires:  python3-setuptools
BuildRequires:  desktop-file-utils

Requires:       python3-pyside6
Requires:       hicolor-icon-theme
Recommends:     python3-pip
Recommends:     pipx

%description
truckersmp-cli aracini backend olarak kullanan, native Steam ve Proton icin
PySide6 tabanli TruckersMP masaustu baslaticisi. Steam kutuphanelerini ve
Proton-Steam Linux Runtime eslesmelerini otomatik bulur, ilk acilista sistem
kontrolu yapar ve loglari hem arayuzde hem de XDG log dosyasinda tutar.

%prep
%autosetup -n %{name}-%{version}

%build
%pyproject_wheel

%install
%pyproject_install
%pyproject_save_files -l truckersmp_launcher

install -Dpm 0644 data/%{name}.desktop \
    %{buildroot}%{_datadir}/applications/%{name}.desktop
install -Dpm 0644 data/icons/hicolor/scalable/apps/%{name}.svg \
    %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/%{name}.desktop
PYTHONPATH=%{buildroot}%{python3_sitelib} %{python3} -m unittest discover -s tests -v

%files -f %{pyproject_files}
%doc README.md
%{_bindir}/%{name}
%{_datadir}/applications/%{name}.desktop
%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg

%changelog
* Sun Dec 13 2026 TruckersMP Launcher Contributors - 0.1.0-1
- Ilk Fedora KDE RPM surumu
