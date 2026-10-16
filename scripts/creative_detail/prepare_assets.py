"""Explicit acquisition of the locked SDXL/Sesqui research assets; never inference."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.manifests.schema import ModelAssetSpec
from raster_upscale.workers.sd_latent_x2_persistent import verify_assets


def download_url(asset: ModelAssetSpec) -> str:
    source = asset.source
    if source == "https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0":
        return f"{source}/resolve/{asset.revision}/{asset.filename}"
    prefix = f"https://raw.githubusercontent.com/LoganBooker/SesquiLSR/{asset.revision}/"
    if source.startswith(prefix) and asset.filename == "sesqui/" + source[len(prefix) :]:
        return source
    raise ValueError(f"unsupported pinned asset source: {asset.id}")


def acquire(asset: ModelAssetSpec, root: Path) -> None:
    if not asset.filename or not asset.size_bytes or not asset.sha256:
        raise ValueError("asset is not fully locked")
    destination = (root / asset.filename).resolve()
    if not destination.is_relative_to(root):
        raise ValueError("asset destination escapes model directory")
    if destination.exists():
        if destination.stat().st_size != asset.size_bytes:
            raise ValueError(f"existing file has wrong size: {asset.filename}")
        return  # All existing and new bytes are hashed by verify_assets below.
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=destination.parent, suffix=".part")
    digest = hashlib.sha256()
    count = 0
    try:
        with (
            os.fdopen(fd, "wb") as stream,
            urllib.request.urlopen(download_url(asset), timeout=120) as response,
        ):
            if not response.url.startswith("https://"):
                raise ValueError("non-HTTPS download redirect")
            while block := response.read(1024 * 1024):
                count += len(block)
                if count > asset.size_bytes:
                    raise ValueError(f"download exceeds locked size: {asset.filename}")
                digest.update(block)
                stream.write(block)
        if count != asset.size_bytes or digest.hexdigest() != asset.sha256:
            raise ValueError(f"download integrity mismatch: {asset.filename}")
        # Hard link is same-filesystem, atomic and refuses an existing destination.
        os.link(temporary, destination)
        print(f"Verified {asset.filename}: {count} bytes", flush=True)
    finally:
        Path(temporary).unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--download", action="store_true", help="Acquire 13.9 GB of pinned assets")
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    if args.receipt.exists():
        parser.error("receipt must be new")
    manifest_path = Path(__file__).with_name("manifest.yaml")
    manifest = ManifestRepository([manifest_path.parent]).get("sdxl-sesqui-x2")
    root = args.model_dir.resolve()
    if args.download:
        root.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(max_workers=2) as executor:
            list(executor.map(lambda asset: acquire(asset, root), manifest.assets))
    verified = verify_assets(root, manifest)
    receipt = {
        "model_id": manifest.id,
        "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        "assets": verified,
        "total_bytes": sum(asset.size_bytes or 0 for asset in manifest.assets),
        "status": "verified-local-bytes",
    }
    args.receipt.parent.mkdir(parents=True, exist_ok=True)
    with args.receipt.open("x") as stream:
        json.dump(receipt, stream, indent=2)
        stream.write("\n")
    print(f"All {len(verified)} assets verified", flush=True)


if __name__ == "__main__":
    main()
