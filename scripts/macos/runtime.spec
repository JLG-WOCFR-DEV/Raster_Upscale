"""Console-protocol helper with a macOS code/resources layout, without extraction."""

import json
import os
from pathlib import Path

import raster_upscale
from PyInstaller.utils.hooks import collect_data_files, copy_metadata

project_root = Path(SPECPATH).resolve().parents[1]
source_root = (project_root / "src" / "raster_upscale").resolve()
package_file = Path(raster_upscale.__file__).resolve()
if package_file.parent != source_root:
    raise SystemExit(f"sidecar freeze must use {source_root}, not {package_file}")
delivery = (source_root / "batch" / "delivery.py").read_text(encoding="utf-8")
if "native16 lossless" not in delivery or "gated by S5" in delivery:
    raise SystemExit("sidecar freeze does not contain the current native16 delivery path")
payload_directory = Path(os.environ["RASTER_BUILD_RUNTIME_PAYLOAD"])
payload_receipt = json.loads((payload_directory / "payload.json").read_text())
payload_wheel = payload_directory / payload_receipt["core_wheel"]["filename"]
if not payload_wheel.is_file() or payload_wheel.parent != payload_directory:
    raise SystemExit("standalone SeedVR2 core wheel missing; build the runtime payload first")
payload_target = "raster_upscale/runtime_assets/payload"
analysis = Analysis(
    [str(project_root / "src/raster_upscale/desktop/sidecar.py")],
    pathex=[str(project_root / "src")],
    hiddenimports=[
        "raster_upscale.audition.runner",
        "raster_upscale.audition.crop",
        "raster_upscale.cli_commands.models",
        "raster_upscale.cli_commands.batches",
        "raster_upscale.cli_commands.recipes",
        "raster_upscale.cli_commands.exports",
        "raster_upscale.cli_commands.runtimes",
    ],
    datas=collect_data_files("raster_upscale") + collect_data_files("certifi") + copy_metadata("raster-upscale", recursive=True)
        + [(str(payload_directory / "payload.json"), payload_target), (str(payload_wheel), payload_target)],
    excludes=[
        "torch", "torchvision", "spandrel", "lpips", "DISTS_pytorch",
        "facenet_pytorch", "scipy", "pytest", "coverage",
    ],
    noarchive=False,
    optimize=0,
)
archive = PYZ(analysis.pure)
executable = EXE(
    archive,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="raster-upscale-sidecar",
    # The controller requires real stdin/stdout, even inside a nested .app.
    console=True,
    target_arch=os.environ["RASTER_BUILD_TARGET_ARCH"],
    codesign_identity=None,
)
runtime = BUNDLE(
    executable,
    analysis.binaries,
    analysis.datas,
    name="Raster Runtime.app",
    bundle_identifier="dev.wocfr.raster-upscale-runtime",
    version=os.environ["RASTER_BUILD_CORE_VERSION"],
    info_plist={"LSBackgroundOnly": True, "LSMinimumSystemVersion": "13.0"},
)
