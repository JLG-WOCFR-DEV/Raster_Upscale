#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ -n "${RASTER_UPSCALE_PYTHON:-}" ]]; then
  PYTHON="$RASTER_UPSCALE_PYTHON"
elif [[ -x "$ROOT/.venv/bin/python" ]]; then
  PYTHON="$ROOT/.venv/bin/python"
else
  PYTHON="python3"
fi

echo "Local validation: $("$PYTHON" -c 'import platform, sys; print(platform.platform(), sys.version.split()[0])')"

"$PYTHON" -m pip check
"$PYTHON" -m ruff check \
  src tests scripts/metrics scripts/release \
  scripts/export_json_schemas.py scripts/generate_cli_reference.py \
  scripts/generate_cli_help_snapshots.py scripts/generate_roadmap_state.py \
  scripts/mflux/build-runtime-payload.py
"$PYTHON" -m ruff check scripts/evaluate_native_precision.py
"$PYTHON" -m mypy \
  src/raster_upscale/backends \
  src/raster_upscale/contracts \
  src/raster_upscale/desktop \
  src/raster_upscale/runtimes \
  src/raster_upscale/image/png16.py \
  src/raster_upscale/image/native.py \
  src/raster_upscale/image/tiff16.py \
  src/raster_upscale/image/conversion16.py \
  src/raster_upscale/image/precision.py \
  src/raster_upscale/color/linear.py \
  src/raster_upscale/deliveries \
  src/raster_upscale/measurement \
  src/raster_upscale/runs/measurement_validation.py \
  src/raster_upscale/runs/runtime_cache.py \
  src/raster_upscale/runs/schema.py \
  src/raster_upscale/runs/orchestrator.py \
  src/raster_upscale/benchmark/schema.py \
  src/raster_upscale/bundles/archive.py \
  src/raster_upscale/metrics/evaluators.py \
  src/raster_upscale/support \
  src/raster_upscale/workers/protocol.py \
  src/raster_upscale/services

"$PYTHON" scripts/generate_cli_reference.py --check
"$PYTHON" scripts/generate_cli_help_snapshots.py --check
"$PYTHON" scripts/export_json_schemas.py --check
"$PYTHON" scripts/generate_roadmap_state.py --check

APP_ROOT="$ROOT/app"
if ! command -v npm >/dev/null 2>&1; then
  echo "npm is required for the macOS viewer source gate." >&2
  exit 1
fi
if ! command -v cargo >/dev/null 2>&1; then
  echo "Rust/cargo is required for the macOS viewer source gate." >&2
  exit 1
fi
if [[ ! -d "$APP_ROOT/node_modules" ]]; then
  echo "Missing app/node_modules; run: npm --prefix app ci" >&2
  exit 1
fi

npm --prefix "$APP_ROOT" run check
cargo check --locked --manifest-path "$APP_ROOT/src-tauri/Cargo.toml"
cargo test --locked --manifest-path "$APP_ROOT/src-tauri/Cargo.toml"

PYTEST_ARGS=(
  -ra
  --cov=raster_upscale
  --cov-report=term
  --cov-fail-under=67
  --allow-skip "tests/test_face_metrics.py::*"
  --allow-skip "tests/test_spandrel_tiled_inference.py::test_spandrel_context_tiling_reconstructs_local_scale_model"
  --allow-skip "tests/test_bundles.py::test_bundle_creation_rejects_declared_source_symlink"
  --allow-skip "tests/test_bundles.py::test_bundle_creation_rejects_symlink_destination"
  --allow-skip "tests/test_worker_compatibility.py::*"
)

if [[ "$(uname -s)" == "Darwin" ]]; then
  # Default APFS volumes normalize these two Unicode spellings before Python can
  # exercise the application's portable-path collision guard.
  PYTEST_ARGS+=(
    --allow-skip "tests/test_measurement_contract.py::test_source_tree_rejects_portable_casefold_and_unicode_collisions"
  )
fi

"$PYTHON" -m pytest "${PYTEST_ARGS[@]}"

SCOREBOARD_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/raster-upscale-scoreboard.XXXXXX")"
trap 'rm -rf "$SCOREBOARD_ROOT"' EXIT
"$PYTHON" - "$SCOREBOARD_ROOT" <<'PY'
import json
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
for name, judge, pairwise in [
    (
        "ocr-rank.json",
        "paddleocr-cer",
        {
            "a": "lanczos@x",
            "b": "mflux-seedvr2-3b-q8@y",
            "a_wins": 0,
            "b_wins": 2,
            "ties": 0,
            "n": 2,
        },
    ),
    (
        "lpips-rank.json",
        "lpips-dists-ssim-psnr",
        {
            "a": "lanczos@x",
            "b": "mflux-seedvr2-3b-q8@y",
            "a_wins": 0,
            "b_wins": 2,
            "ties": 0,
            "n": 2,
        },
    ),
]:
    (root / name).write_text(
        json.dumps(
            {
                "schema_version": 1,
                "judge": judge,
                "summary": {
                    "ranking": [
                        {
                            "label": "mflux-seedvr2-3b-q8@y",
                            "n": 1,
                            "mean": 0.1,
                        }
                    ],
                    "pairwise": [pairwise],
                },
                "rows": [],
            }
        ),
        encoding="utf-8",
    )
PY
"$PYTHON" scripts/metrics/lab_scoreboard.py \
  --report "$SCOREBOARD_ROOT/ocr-rank.json" \
  --report "$SCOREBOARD_ROOT/lpips-rank.json" \
  --output "$SCOREBOARD_ROOT/board"
test -f "$SCOREBOARD_ROOT/board/scoreboard.md"
test -f "$SCOREBOARD_ROOT/board/scoreboard.json"

echo "Local validation passed."
