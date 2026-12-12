#!/usr/bin/env bash
set -euo pipefail

./scripts/build-check.sh
./scripts/peer-check.sh

if [ -d .venv ]; then
  . .venv/bin/activate
  python scripts/check-tls-trust.py
  python -m py_compile cf-uploader/*.py
  python -m unittest discover -s tests -p 'test_*.py'
fi

./scripts/security-grep.sh

echo "Smoke tests complete."
