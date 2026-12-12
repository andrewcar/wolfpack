#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 tools/build_release.py --check
python3 tools/scan.py
python3 tests/desk_check.py
python3 tests/sim_kernel.py
