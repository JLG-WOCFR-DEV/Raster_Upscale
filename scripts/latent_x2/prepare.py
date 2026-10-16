"""Explicitly acquire the pinned research assets; never invoked during inference."""
from __future__ import annotations

import argparse
import hashlib
import os
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.manifests.schema import ModelAssetSpec
from raster_upscale.workers.sd_latent_x2_persistent import verify_assets


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--download", action="store_true", help="Fetch ~2.32 GB of pinned assets")
    args = parser.parse_args()
    manifest = ManifestRepository([Path(__file__).parent]).get("sd-latent-x2")
    root = args.model_dir.resolve()
    if args.download:
        root.mkdir(parents=True, exist_ok=True)

        def fetch(asset: ModelAssetSpec) -> None:
            # Asset definitions come from the version-controlled, validated manifest.
            name = asset.filename
            if not name:
                raise ValueError("asset filename missing")
            destination = (root / name).resolve()
            if not destination.is_relative_to(root):
                raise ValueError("asset destination escapes model directory")
            if destination.exists():
                return  # Full verification below refuses damaged existing files.
            destination.parent.mkdir(parents=True, exist_ok=True)
            url = f"{asset.source}/resolve/{asset.revision}/{name}"
            digest = hashlib.sha256()
            fd, temporary = tempfile.mkstemp(dir=destination.parent, suffix=".part")
            try:
                with os.fdopen(fd, "wb") as stream, urllib.request.urlopen(url, timeout=120) as response:
                    while block := response.read(1024 * 1024):
                        stream.write(block)
                        digest.update(block)
                if Path(temporary).stat().st_size != asset.size_bytes or digest.hexdigest() != asset.sha256:
                    raise ValueError(f"download integrity mismatch: {name}")
                os.replace(temporary, destination)
                print(f"Verified: {name}", flush=True)
            finally:
                Path(temporary).unlink(missing_ok=True)

        with ThreadPoolExecutor(max_workers=3) as executor:
            list(executor.map(fetch, manifest.assets))
    assets = verify_assets(root, manifest)
    print(f"Verified {len(assets)} assets, {sum(a['size_bytes'] for a in assets)} bytes")


if __name__ == "__main__":
    main()
