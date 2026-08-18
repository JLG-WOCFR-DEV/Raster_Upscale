from __future__ import annotations

import json
import shutil
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from raster_upscale.bundles.archive import verify_session_bundle
from raster_upscale.image.io import sha256_file
from raster_upscale.storage import write_json_atomic, write_text_atomic

FORBIDDEN_TRANSFER_NAMES = frozenset({"answer-key.json", "answer_key.json"})
_REDACTED_HOST_PROCESSOR = "[redacted]"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TransferFileRecord(StrictModel):
    path: str
    role: Literal[
        "evidence-bundle",
        "evaluator-package",
        "hardware-receipt",
        "machine-summary",
        "instructions",
        "manifest",
    ]
    size_bytes: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def validate_path(self) -> TransferFileRecord:
        if "\\" in self.path or self.path.startswith("/") or PureWindowsPath(self.path).is_absolute():
            raise ValueError("transfer file paths must be portable relative POSIX paths")
        name = Path(self.path).name.lower()
        if name in FORBIDDEN_TRANSFER_NAMES:
            raise ValueError(f"transfer pack cannot include {name}")
        return self


class TransferManifestRecord(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["rtx-transfer-pack"] = "rtx-transfer-pack"
    created_at: datetime
    protocol: Literal["rtx-4080-transfer-v1"] = "rtx-4080-transfer-v1"
    winner: None = None
    common_cases: list[str] = Field(min_length=1)
    mac_gate_closed: Literal[False] = False
    files: list[TransferFileRecord] = Field(min_length=1)
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_manifest(self) -> TransferManifestRecord:
        if self.created_at.utcoffset() is None:
            raise ValueError("transfer manifest created_at must be timezone-aware")
        names = [Path(item.path).name.lower() for item in self.files]
        if any(name in FORBIDDEN_TRANSFER_NAMES for name in names):
            raise ValueError("transfer manifest lists a forbidden answer key")
        roles = {item.role for item in self.files}
        if "evidence-bundle" not in roles or "evaluator-package" not in roles:
            raise ValueError("transfer pack requires evidence bundles and an evaluator package")
        return self


def redact_hardware_receipt_for_transfer(receipt: dict[str, Any]) -> dict[str, Any]:
    """Keep the scientific receipt, drop host processor text, do not re-hash it."""
    payload = json.loads(json.dumps(receipt))
    host = payload.get("host")
    redactions: list[str] = []
    if isinstance(host, dict) and host.get("processor"):
        host["processor"] = _REDACTED_HOST_PROCESSOR
        redactions.append("host.processor")
    return {
        "schema_version": 1,
        "document_type": "transfer-hardware-receipt",
        "source_receipt_sha256": payload.get("receipt_sha256"),
        "source_document_type": payload.get("document_type"),
        "redactions": redactions,
        "receipt": payload,
    }


def assert_evaluator_package_is_blind(path: Path) -> None:
    with zipfile.ZipFile(path) as archive:
        members = {Path(name).name.lower() for name in archive.namelist()}
    leaked = sorted(members & FORBIDDEN_TRANSFER_NAMES)
    if leaked:
        raise ValueError("evaluator package contains " + ", ".join(leaked))


def build_rtx_transfer_pack(
    *,
    destination: Path,
    full_frame_bundle: Path,
    tiled_bundle: Path,
    evaluator_package: Path,
    hardware_receipt: Path | None = None,
    machine_summary: Path | None = None,
    common_cases: list[str] | None = None,
    verify_bundles: bool = True,
) -> TransferManifestRecord:
    """Assemble a Mac-bound pack without answer keys or a declared winner."""
    destination = destination.expanduser().resolve()
    if destination.exists() and any(destination.iterdir()):
        raise FileExistsError(f"transfer destination is not empty: {destination}")
    destination.mkdir(parents=True, exist_ok=True)

    if verify_bundles:
        verify_session_bundle(full_frame_bundle)
        verify_session_bundle(tiled_bundle)
    assert_evaluator_package_is_blind(evaluator_package)

    files: list[TransferFileRecord] = []
    files.append(
        _copy_file(
            full_frame_bundle,
            destination / "evidence" / "realplksr-full-frame.zip",
            pack_root=destination,
            role="evidence-bundle",
        )
    )
    files.append(
        _copy_file(
            tiled_bundle,
            destination / "evidence" / "realplksr-tiled.zip",
            pack_root=destination,
            role="evidence-bundle",
        )
    )
    files.append(
        _copy_file(
            evaluator_package,
            destination / "evaluations" / "evaluator-package.zip",
            pack_root=destination,
            role="evaluator-package",
        )
    )
    if hardware_receipt is not None:
        receipt = json.loads(hardware_receipt.read_text(encoding="utf-8"))
        redacted = redact_hardware_receipt_for_transfer(receipt)
        receipt_path = destination / "receipts" / "hardware-receipt.redacted.json"
        write_json_atomic(receipt_path, redacted)
        files.append(_record_file(receipt_path, pack_root=destination, role="hardware-receipt"))
    if machine_summary is not None:
        files.append(
            _copy_file(
                machine_summary,
                destination / "measurements" / "machine-summary.json",
                pack_root=destination,
                role="machine-summary",
            )
        )

    cases = list(common_cases or ["technical-seams"])
    write_text_atomic(destination / "README_MAC.md", _macos_readme(cases))
    files.append(_record_file(destination / "README_MAC.md", pack_root=destination, role="instructions"))

    manifest = TransferManifestRecord(
        created_at=datetime.now(UTC),
        common_cases=cases,
        files=files,
        limitations=[
            "Verification on the same Windows PC does not close the macOS gate.",
            "Do not open answer-key.json before votes are exported.",
            "No engine is declared a winner.",
            "Repeated-measurement p50/p95 are smoke timings, not an S10 Pareto.",
        ],
    )
    write_json_atomic(
        destination / "transfer-manifest.json",
        manifest.model_dump(mode="json"),
    )
    _refuse_forbidden_files(destination)
    return manifest


def _copy_file(
    source: Path,
    destination: Path,
    *,
    pack_root: Path,
    role: str,
) -> TransferFileRecord:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return _record_file(destination, pack_root=pack_root, role=role)


def _record_file(path: Path, *, pack_root: Path, role: str) -> TransferFileRecord:
    return TransferFileRecord(
        path=path.relative_to(pack_root).as_posix(),
        role=role,  # type: ignore[arg-type]
        size_bytes=path.stat().st_size,
        sha256=sha256_file(path),
    )


def _refuse_forbidden_files(root: Path) -> None:
    leaked = [
        path
        for path in root.rglob("*")
        if path.is_file() and path.name.lower() in FORBIDDEN_TRANSFER_NAMES
    ]
    if leaked:
        raise ValueError(
            "transfer pack contains forbidden answer-key files: "
            + ", ".join(path.as_posix() for path in leaked)
        )


def _macos_readme(common_cases: list[str]) -> str:
    cases = " ".join(common_cases)
    return f"""# Raster_Upscale · RTX 4080 transfer pack

This pack is for the Mac lab. It is not a winner and not an S10 Pareto.

## Do first

1. Copy this folder to the Mac. Do not copy `answer-key.json`.
2. Verify both evidence ZIPs. A Windows verify does not close this gate.

```bash
raster-upscale bundle verify evidence/realplksr-full-frame.zip
raster-upscale bundle verify evidence/realplksr-tiled.zip
```

3. Extract if you need the sessions:

```bash
raster-upscale bundle extract --bundle evidence/realplksr-full-frame.zip --output imported/realplksr-full-frame
raster-upscale bundle extract --bundle evidence/realplksr-tiled.zip --output imported/realplksr-tiled
```

4. Vote the blind A/B **before** any answer key exists on that machine.

```bash
mkdir -p evaluations/rtx-4080/realplksr-full-vs-tiled
unzip evaluations/evaluator-package.zip -d evaluations/rtx-4080/realplksr-full-vs-tiled
# open index.html, vote, export votes JSON
```

Common case for a later CUDA↔MLX comparison: `{cases}`.
Do not declare a winner from this pack.
"""
