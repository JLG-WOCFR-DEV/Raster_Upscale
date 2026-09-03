#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

prepend_local_pythons() {
  local install_root dir
  install_root="${HOME}/.local/share/mise/installs/python"
  [[ -d "$install_root" ]] || return 0
  for dir in "$install_root"/3.13*/bin "$install_root"/3.12*/bin "$install_root"/3.11*/bin; do
    [[ -d "$dir" ]] || continue
    PATH="$dir:$PATH"
  done
}

pick_python() {
  local candidate version
  for candidate in python3.13 python3.12 python3.11 python3; do
    command -v "$candidate" >/dev/null 2>&1 || continue
    version="$("$candidate" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")' 2>/dev/null)" || continue
    case "$version" in
      3.11 | 3.12 | 3.13)
        command -v "$candidate"
        return 0
        ;;
    esac
  done
  echo "Raster_Upscale requires Python 3.11, 3.12, or 3.13." >&2
  if command -v python3 >/dev/null 2>&1; then
    echo "This host's python3 is: $(python3 --version 2>&1)" >&2
  else
    echo "python3 was not found on PATH." >&2
  fi
  return 1
}

prepend_local_pythons
PYTHON="$(pick_python)"
"$PYTHON" -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
raster-upscale doctor
raster-upscale models validate
pytest -ra \
  --allow-skip 'tests/test_face_metrics.py::*' \
  --allow-skip 'tests/test_spandrel_tiled_inference.py::test_spandrel_context_tiling_reconstructs_local_scale_model' \
  --allow-skip 'tests/test_bundles.py::test_bundle_creation_rejects_declared_source_symlink' \
  --allow-skip 'tests/test_bundles.py::test_bundle_creation_rejects_symlink_destination' \
  --allow-skip 'tests/test_worker_compatibility.py::*'
