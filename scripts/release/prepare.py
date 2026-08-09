#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from raster_upscale.release import prepare_release, validate_release_identity


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate and finalize immutable release files.")
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--tag", required=True)
    parser.add_argument("--commit")
    parser.add_argument("--dist", type=Path)
    args = parser.parse_args()

    root = args.project_root.resolve()
    version = validate_release_identity(root, tag=args.tag)
    if args.dist is None:
        print(f"release identity verified: {args.tag} -> {version}")
        return
    commit = args.commit or subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    outputs = prepare_release(
        root,
        dist_directory=args.dist,
        tag=args.tag,
        commit=commit,
    )
    for path in (outputs.checksums, outputs.manifest, outputs.validation_report):
        print(path)


if __name__ == "__main__":
    main()
