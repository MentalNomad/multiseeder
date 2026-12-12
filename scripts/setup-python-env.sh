#!/usr/bin/env bash
set -euo pipefail

if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
  echo 'ERROR: Python 3.10+ is required for the patched pip bootstrap.' >&2
  exit 1
fi
python3 -m venv .venv
. .venv/bin/activate
python scripts/check-tls-trust.py --system-only

# Python security team's hash-anchored bootstrap: old pip also bundles bad CAs.
if ! python -c 'import pip, sys; from pip._vendor.packaging.version import Version; sys.exit(Version(pip.__version__) < Version("26.2.2"))'; then
  python -m pip --isolated --disable-pip-version-check install --no-deps --no-cache-dir \
    'pip @ https://files.pythonhosted.org/packages/3f/06/3e4420302363fbb71be3c7f35ce042f54bfca330e3e66b3a2e3c4cca579f/pip-26.2.2-py3-none-any.whl#sha256=fd7f4dfa8190e014013b9f08f3e973f4e4c26ffd179a204895533a7254813a70'
fi
python -m pip --isolated install --no-cache-dir --index-url https://pypi.org/simple 'setuptools>=83.0.0'
python -m pip --isolated install --no-cache-dir --index-url https://pypi.org/simple -r cf-uploader/requirements.txt
python -m pip check
python scripts/check-tls-trust.py
