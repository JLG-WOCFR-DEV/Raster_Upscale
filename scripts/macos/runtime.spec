"""Console-protocol helper with a macOS code/resources layout, without extraction."""

import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, copy_metadata

project_root = Path(SPECPATH).resolve().parents[1]
analysis = Analysis(
    [str(project_root / "src/raster_upscale/desktop/sidecar.py")],
    pathex=[str(project_root / "src")],
    datas=collect_data_files("raster_upscale") + copy_metadata("raster-upscale", recursive=True),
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
