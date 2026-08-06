#!/usr/bin/env python3
"""Record SHA-256 provenance for MFLUX-managed SeedVR2 Hugging Face cache assets.

Does not download models. Run after at least one successful SeedVR2 inference
so the HF hub cache is populated.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path


DEFAULT_REPO_DIR = "models--numz--SeedVR2_comfyUI"
DEFAULT_HUB = Path.home() / ".cache" / "huggingface" / "hub"


def _sha256_file(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def record_provenance(
    *,
    hub_root: Path,
    repo_dir_name: str,
    mflux_version: str | None,
) -> dict:
    root = hub_root / repo_dir_name
    if not root.is_dir():
        raise FileNotFoundError(
            f"Hugging Face cache directory not found: {root}. "
            "Run a SeedVR2 smoke first so MFLUX can download assets."
        )
    ref_path = root / "refs" / "main"
    if not ref_path.is_file():
        raise FileNotFoundError(f"Missing ref file: {ref_path}")
    revision = ref_path.read_text(encoding="utf-8").strip()
    snap = root / "snapshots" / revision
    if not snap.is_dir():
        raise FileNotFoundError(f"Missing snapshot directory: {snap}")

    files: list[dict] = []
    tree = hashlib.sha256()
    for path in sorted(snap.iterdir()):
        if path.name.startswith("."):
            continue
        resolved = path.resolve()
        if not resolved.is_file():
            continue
        digest = _sha256_file(resolved)
        size = resolved.stat().st_size
        files.append(
            {
                "logical_path": path.name,
                "resolved_path": str(resolved),
                "size_bytes": size,
                "sha256": digest,
                "blob_name_matches_sha256": resolved.name == digest,
            }
        )
        tree.update(path.name.encode())
        tree.update(digest.encode())

    if not files:
        raise RuntimeError(f"No model files found under {snap}")

    return {
        "schema_version": 1,
        "recorded_at": datetime.now(UTC).isoformat(),
        "hub_repo": "numz/SeedVR2_comfyUI",
        "hub_cache_root": str(root),
        "ref": "main",
        "revision": revision,
        "mflux_package": mflux_version,
        "note": (
            "Assets managed by MFLUX/Hugging Face during SeedVR2 runs. "
            "Licences must be reviewed separately; Upscale Lab does not "
            "redistribute these weights."
        ),
        "files": files,
        "tree_sha256": tree.hexdigest(),
        "total_bytes": sum(item["size_bytes"] for item in files),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--hub-root",
        type=Path,
        default=DEFAULT_HUB,
        help="Hugging Face hub cache root",
    )
    parser.add_argument(
        "--repo-dir",
        default=DEFAULT_REPO_DIR,
        help="Directory name under the hub root",
    )
    parser.add_argument(
        "--mflux-version",
        default=None,
        help="Optional mflux package version to record",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="JSON path for the provenance receipt",
    )
    args = parser.parse_args()

    mflux_version = args.mflux_version
    if mflux_version is None:
        try:
            import importlib.metadata

            mflux_version = importlib.metadata.version("mflux")
        except Exception:
            mflux_version = None

    report = record_provenance(
        hub_root=args.hub_root.expanduser().resolve(),
        repo_dir_name=args.repo_dir,
        mflux_version=mflux_version,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {args.output}")
    print(f"revision   {report['revision']}")
    print(f"files      {len(report['files'])}")
    print(f"total_GB   {report['total_bytes'] / 1e9:.3f}")
    print(f"tree_sha256 {report['tree_sha256']}")
    for item in report["files"]:
        print(
            f"  {item['logical_path']}: "
            f"{item['size_bytes'] / 1e9:.3f} GB  {item['sha256']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
