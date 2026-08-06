#!/usr/bin/env python3
"""Download (optional) and import FUNSD scans into corpus/scanned-forms-v1."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

# Allow running without install
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from raster_upscale.corpus.scanned_forms import (  # noqa: E402
    FUNSD_DEFAULT_URL,
    generate_scanned_forms_corpus,
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_funsd(cache_dir: Path, *, url: str = FUNSD_DEFAULT_URL) -> Path:
    cache_dir = cache_dir.resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)
    zip_path = cache_dir / "funsd.zip"
    extract_root = cache_dir / "funsd"
    # Accept a flat unzip into cache_dir/dataset/ (common if unzipped by hand)
    flat_marker = cache_dir / "dataset" / "training_data" / "images"
    if flat_marker.is_dir() and not (extract_root / "dataset").exists():
        return cache_dir
    if not zip_path.is_file():
        print(f"Downloading FUNSD → {zip_path}")
        urllib.request.urlretrieve(url, zip_path)  # noqa: S310 intentional fetch
    print(f"FUNSD zip SHA-256: {_sha256(zip_path)}")
    marker = extract_root / "dataset" / "training_data" / "images"
    if not marker.is_dir():
        if extract_root.exists():
            shutil.rmtree(extract_root)
        extract_root.mkdir(parents=True, exist_ok=True)
        print(f"Extracting {zip_path} …")
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(extract_root)
    return extract_root


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "corpus" / "scanned-forms-v1",
    )
    parser.add_argument(
        "--cache",
        type=Path,
        default=ROOT / ".cache" / "external-datasets",
        help="Where to store funsd.zip / extracted tree",
    )
    parser.add_argument("--funsd-root", type=Path, default=None, help="Existing FUNSD extract")
    parser.add_argument("--limit", type=int, default=12, help="Number of FUNSD pages")
    parser.add_argument("--scale", type=int, action="append", default=[], help="Repeatable")
    parser.add_argument("--jpeg", type=int, action="append", default=[], help="Repeatable")
    parser.add_argument("--seed", type=int, default=20260805)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--no-download", action="store_true")
    args = parser.parse_args()

    if args.funsd_root:
        funsd_root = args.funsd_root.resolve()
    elif args.no_download:
        funsd_root = (args.cache / "funsd").resolve()
        if not funsd_root.exists():
            print(f"FUNSD not found at {funsd_root}; omit --no-download", file=sys.stderr)
            return 2
    else:
        funsd_root = ensure_funsd(args.cache)

    scales = tuple(args.scale) if args.scale else (2, 4)
    jpeg = tuple(args.jpeg) if args.jpeg else (50,)
    manifest, path, provenance = generate_scanned_forms_corpus(
        args.output,
        funsd_root=funsd_root,
        limit=args.limit,
        scales=scales,
        jpeg_qualities=jpeg,
        seed=args.seed,
        overwrite=args.overwrite,
    )
    print(f"Corpus:  {manifest.id}")
    print(f"Cases:   {len(manifest.cases)}")
    print(f"Pages:   {provenance['pages_selected']}")
    print(f"Manifest:{path}")
    print(f"Provenance: {path.parent / 'PROVENANCE.json'}")
    print(f"License: {path.parent / 'LICENSE_NOTE.txt'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
