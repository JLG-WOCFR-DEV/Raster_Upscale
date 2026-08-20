#!/usr/bin/env bash
set -euo pipefail
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev,release]"
npm --prefix app ci
raster-upscale doctor
raster-upscale models validate
scripts/check-local.sh
