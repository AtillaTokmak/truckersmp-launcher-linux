#!/usr/bin/bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAME="truckersmp-launcher"
VERSION="0.1.0"
WORK_DIR="${ROOT_DIR}/build/deb"
SRC_DIR="${WORK_DIR}/${NAME}-${VERSION}"

rm -rf "${WORK_DIR}"
mkdir -p "${SRC_DIR}"

tar --exclude='.git' --exclude='build' --exclude='__pycache__' --exclude='*.pyc' \
    -cf - -C "${ROOT_DIR}" . | tar -xf - -C "${SRC_DIR}"

cp -r "${ROOT_DIR}/packaging/debian" "${SRC_DIR}/debian"

(
    cd "${SRC_DIR}"
    dpkg-buildpackage -us -uc -b
)

echo "DEB hazir:"
find "${WORK_DIR}" -maxdepth 1 -name '*.deb' -print
