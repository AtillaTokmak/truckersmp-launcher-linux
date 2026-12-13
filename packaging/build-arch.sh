#!/usr/bin/bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAME="truckersmp-launcher"
VERSION="0.1.0"
WORK_DIR="${ROOT_DIR}/build/arch"

rm -rf "${WORK_DIR}"
mkdir -p "${WORK_DIR}"

tar --exclude='.git' --exclude='build' --exclude='__pycache__' --exclude='*.pyc' \
    --transform "s,^\.,${NAME}-${VERSION}," \
    -czf "${WORK_DIR}/${NAME}-${VERSION}.tar.gz" \
    -C "${ROOT_DIR}" .

cp "${ROOT_DIR}/packaging/arch/PKGBUILD" "${WORK_DIR}/PKGBUILD"

(
    cd "${WORK_DIR}"
    makepkg -f --noconfirm
)

echo "Arch paketi hazir:"
find "${WORK_DIR}" -maxdepth 1 -name '*.pkg.tar.*' -print
