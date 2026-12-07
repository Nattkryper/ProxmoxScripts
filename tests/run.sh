#!/usr/bin/env bash
set -euo pipefail
CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
find . -path './.git' -prune -o -type f -name '*.sh' -print0 | xargs -0 -r -n1 bash -n
find . -path './.git' -prune -o -type f -name '*.sh' -print0 |
  xargs -0 -r "${SHELLCHECK:-shellcheck}" -x
PYTHONDONTWRITEBYTECODE=1 python3 tests/test_mosquitto.py -v
PYTHONDONTWRITEBYTECODE=1 python3 tests/test_apps.py -v
PYTHONDONTWRITEBYTECODE=1 python3 tests/test_updates.py -v
PYTHONDONTWRITEBYTECODE=1 python3 tests/test_standalone.py -v
PYTHONDONTWRITEBYTECODE=1 python3 tests/test_launcher.py -v
