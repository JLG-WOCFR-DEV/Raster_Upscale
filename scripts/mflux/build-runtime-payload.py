#!/usr/bin/env python3
"""Construire la roue locale, sans installation éditable ni accès réseau."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--project", type=Path)
    args = parser.parse_args()
    project = args.project or Path(__file__).resolve().parents[2]
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if list(output.glob("*.whl")):
        raise SystemExit("le dossier de payload contient déjà une roue ; choisir un dossier neuf")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "build",
            "--wheel",
            "--no-isolation",
            "--outdir",
            str(output),
            str(project),
        ],
        check=True,
    )
    wheels = list(output.glob("*.whl"))
    if len(wheels) != 1:
        raise SystemExit("une seule roue du cœur est requise")
    wheel = wheels[0]
    with zipfile.ZipFile(wheel) as archive:
        from email.parser import BytesParser

        metadata_files = [
            name
            for name in archive.namelist()
            if name.endswith(".dist-info/METADATA") and name.count("/") == 1
        ]
        if len(metadata_files) != 1:
            raise SystemExit("métadonnées de la roue ambiguës")
        metadata = BytesParser().parsebytes(archive.read(metadata_files[0]))
        if metadata["Name"] != "raster-upscale":
            raise SystemExit("la roue construite n’est pas celle du cœur")
        for module in ("seedvr2", "seedvr2_probe", "seedvr2_lease"):
            if f"raster_upscale/runtimes/{module}.py" not in archive.namelist():
                raise SystemExit(f"module embarqué absent : {module}")
    artifact = {
        "name": "raster-upscale",
        "version": metadata["Version"],
        "filename": wheel.name,
        "size_bytes": wheel.stat().st_size,
        "sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
    }
    receipt = {"schema_version": 1, "core_wheel": artifact}
    (output / "payload.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt), flush=True)


if __name__ == "__main__":
    main()
