#!/usr/bin/env bash
# One command for Windows users:  wsl -d Ubuntu -- bash /mnt/c/.../COGNIFORCE/check.sh [e2e]
set -e
cd "$(dirname "$0")"
source ~/venvs/tf/bin/activate
pytest tests -q -p no:cacheprovider
if [ "$1" = "e2e" ]; then TF_E2E=1 pytest tests/e2e -q -s -p no:cacheprovider; fi
