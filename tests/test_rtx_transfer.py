from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest
from typer.testing import CliRunner

from raster_upscale.benchmark.runner import BenchmarkRunner
from raster_upscale.bundles.archive import create_session_bundle
from raster_upscale.cli import app
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.evaluation.builder import EvaluationBuilder
from raster_upscale.export.transfer import (
    MacTransferVerificationRecord,
    TransferManifestRecord,
    assert_evaluator_package_is_blind,
    build_rtx_transfer_pack,
    redact_hardware_receipt_for_transfer,
    verify_rtx_transfer_pack,
)


def test_redacted_receipt_drops_processor_without_claiming_a_new_hash() -> None:
    receipt = {
        "document_type": "hardware-receipt",
        "receipt_sha256": "a" * 64,
        "host": {"os": "Windows", "processor": "Intel64 Family 6"},
    }
    redacted = redact_hardware_receipt_for_transfer(receipt)
    assert redacted["document_type"] == "transfer-hardware-receipt"
    assert redacted["source_receipt_sha256"] == "a" * 64
    assert redacted["receipt"]["host"]["processor"] == "[redacted]"
    assert "host.processor" in redacted["redactions"]


def test_blind_evaluator_package_rejects_answer_key(tmp_path: Path) -> None:
    package = tmp_path / "evaluator-package.zip"
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("evaluation.json", "{}")
        archive.writestr("answer-key.json", "{}")
    with pytest.raises(ValueError, match="answer-key"):
        assert_evaluator_package_is_blind(package)


def _two_sessions(tmp_path: Path) -> tuple[Path, Path, Path]:
    _, corpus = generate_smoke_corpus(
        tmp_path / "corpus",
        seed=19,
        cases_per_family=1,
        include_technical=False,
    )
    _, first = BenchmarkRunner().run(
        corpus_manifest=corpus,
        model_id="lanczos",
        output_root=tmp_path / "a",
        device="cpu",
        dtype="uint8",
        seed=1,
        parameters={},
        limit=1,
    )
    _, second = BenchmarkRunner().run(
        corpus_manifest=corpus,
        model_id="lanczos",
        output_root=tmp_path / "b",
        device="cpu",
        dtype="uint8",
        seed=2,
        parameters={},
        limit=1,
    )
    return corpus, first, second


def test_transfer_pack_excludes_answer_key_and_winner(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, first, second = _two_sessions(tmp_path)
    full_zip = tmp_path / "full.zip"
    tiled_zip = tmp_path / "tiled.zip"
    create_session_bundle(session_directory=first, output_path=full_zip, overwrite=True)
    create_session_bundle(session_directory=second, output_path=tiled_zip, overwrite=True)
    evaluation_root = tmp_path / "evaluation"
    EvaluationBuilder().create(
        session_directories=[first, second],
        output_directory=evaluation_root,
    )
    receipt = tmp_path / "receipt.json"
    receipt.write_text(
        json.dumps(
            {
                "document_type": "hardware-receipt",
                "receipt_sha256": "b" * 64,
                "host": {"processor": "keep-me-out"},
            }
        ),
        encoding="utf-8",
    )

    pack = tmp_path / "pack"
    manifest = build_rtx_transfer_pack(
        destination=pack,
        full_frame_bundle=full_zip,
        tiled_bundle=tiled_zip,
        evaluator_package=evaluation_root / "evaluator-package.zip",
        hardware_receipt=receipt,
        common_cases=["clean-photo-01"],
        verify_bundles=True,
    )

    assert manifest.winner is None
    assert manifest.mac_gate_closed is False
    assert "clean-photo-01" in manifest.common_cases
    names = {Path(item.path).name for item in manifest.files}
    assert "answer-key.json" not in names
    assert (evaluation_root / "answer-key.json").is_file()
    assert not (pack / "answer-key.json").exists()
    assert not list(pack.rglob("answer-key.json"))
    stored = TransferManifestRecord.model_validate_json(
        (pack / "transfer-manifest.json").read_text(encoding="utf-8")
    )
    assert stored.winner is None
    redacted = json.loads((pack / "receipts" / "hardware-receipt.redacted.json").read_text())
    assert redacted["receipt"]["host"]["processor"] == "[redacted]"
    readme = (pack / "README_MAC.md").read_text(encoding="utf-8")
    assert "bundle verify" in readme
    assert "winner" not in readme.lower() or "not a winner" in readme.lower()

    monkeypatch.setattr("raster_upscale.export.transfer.platform.system", lambda: "Darwin")
    monkeypatch.setattr("raster_upscale.export.transfer.platform.machine", lambda: "arm64")
    monkeypatch.setattr("raster_upscale.export.transfer.platform.mac_ver", lambda: ("15.6", (), ""))
    verification = verify_rtx_transfer_pack(pack)
    assert isinstance(verification, MacTransferVerificationRecord)
    assert verification.host_system == "Darwin"
    assert verification.host_machine == "arm64"
    assert verification.bundle_verification_completed is True
    assert verification.blind_package_verified is True
    assert verification.votes_completed is False
    assert verification.mac_gate_closed is False
    assert len(verification.evidence_bundles) == 2


def test_transfer_verification_refuses_non_macos(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pack = tmp_path / "pack"
    pack.mkdir()
    monkeypatch.setattr("raster_upscale.export.transfer.platform.system", lambda: "Windows")

    with pytest.raises(ValueError, match="must run on macOS"):
        verify_rtx_transfer_pack(pack)


def test_transfer_verification_cli_reports_missing_pack() -> None:
    result = CliRunner().invoke(
        app,
        ["bundle", "verify-transfer", "/definitely/missing/rtx-transfer"],
    )

    assert result.exit_code == 2
