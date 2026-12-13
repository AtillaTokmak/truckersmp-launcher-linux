#!/usr/bin/bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAME="truckersmp-launcher"
VERSION="0.1.0"
TOPDIR="${ROOT_DIR}/build/rpmbuild"

rm -rf "${TOPDIR}"
mkdir -p "${TOPDIR}"/{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS}

tar --exclude='.git' --exclude='build' --exclude='__pycache__' --exclude='*.pyc' \
    --transform "s,^\.,${NAME}-${VERSION}," \
    -czf "${TOPDIR}/SOURCES/${NAME}-${VERSION}.tar.gz" \
    -C "${ROOT_DIR}" .

cp "${ROOT_DIR}/packaging/${NAME}.spec" "${TOPDIR}/SPECS/"

rpmbuild --define "_topdir ${TOPDIR}" -ba "${TOPDIR}/SPECS/${NAME}.spec"

echo "RPM hazir:"
find "${TOPDIR}/RPMS" "${TOPDIR}/SRPMS" -name '*.rpm' -print
