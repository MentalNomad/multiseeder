#!/usr/bin/env bash
set -euo pipefail

make clean
make -j"$(nproc)"

echo
echo "Checking linked libraries:"
ldd ./multiseed || true

echo
echo "Checking hardening indicators:"
readelf -h ./multiseed | grep -E 'Type:.*DYN' || {
  echo "ERROR: binary is not PIE"
  exit 1
}

readelf -l ./multiseed | grep GNU_RELRO >/dev/null || {
  echo "ERROR: RELRO missing"
  exit 1
}

readelf -d ./multiseed | grep BIND_NOW >/dev/null || {
  echo "ERROR: BIND_NOW missing"
  exit 1
}

echo "Build hardening checks passed."
