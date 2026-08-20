from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError
from typer.testing import CliRunner

from raster_upscale.cli import app
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.models.admission import (
    ModelAdmissionAssessment,
    ModelAdmissionReport,
    evaluate_model_admission,
    load_admission_assessment,
)
from raster_upscale.services.models import ModelAdmissionService


def _assessment(model_id: str = "lanczos") -> ModelAdmissionAssessment:
    return ModelAdmissionAssessment.model_validate(
        {
            "model_id": model_id,
            "product_need": {
                "problem": "Provide a deterministic geometry and transport reference.",
                "target_users": ["benchmark authors"],
                "domains": ["archive"],
                "current_gap": "A non-neural control is required for every comparison.",
                "evidence_status": "documented",
            },
            "training_data": {
                "status": "not-applicable",
                "sources": [],
                "rationale": "Lanczos is not learned.",
            },
            "target_platforms": [
                {
                    "platform": "portable-cpu",
                    "provider_id": "pillow-cpu",
                    "device": "cpu",
                    "evidence_status": "contract-tested",
                    "evidence_reference": "tests/test_model_session.py",
                }
            ],
            "resources": {
                "max_disk_bytes": 0,
                "peak_host_ram_bytes": 134217728,
                "peak_vram_bytes": None,
                "largest_tested_pixels": 16777216,
                "evidence_status": "measured",
                "evidence_reference": "large-image-transport-v1",
            },
            "tiling": {
                "strategy": "not-required",
                "max_tested_pixels": None,
                "evidence_status": "not-applicable",
                "protocol": "pillow-full-frame-reference-v1",
            },
            "determinism": {
                "evidence_status": "measured",
                "repeat_count": 3,
                "equality": "hash",
                "protocol": "reference-repeat-v1",
            },
            "hallucination_risk": {
                "level": "not-applicable",
                "evidence_status": "not-applicable",
                "protocol": "deterministic-resampler-not-learned",
                "rationale": "The reference is a fixed separable resampler.",
            },
            "distribution_intent": "local-download-commercial",
        }
    )


def test_reference_model_is_only_eligible_for_human_review() -> None:
    manifest = ManifestRepository().get("lanczos")
    assessment = _assessment()

    report = evaluate_model_admission(
        manifest,
        assessment,
        assessment_sha256="a" * 64,
    )

    assert report.outcome == "eligible-for-human-review"
    assert report.automatic_admission is False
    assert report.blocking_checks == []
    assert all(check.status.value == "passed" for check in report.checks)


def test_checked_in_vosr_assessment_is_research_external_only() -> None:
    root = Path(__file__).resolve().parents[1]
    assessment, assessment_sha256 = load_admission_assessment(
        root / "docs" / "examples" / "vosr-admission-v1.yaml"
    )
    report = evaluate_model_admission(
        ManifestRepository().get("vosr"),
        assessment,
        assessment_sha256=assessment_sha256,
    )
    published = ModelAdmissionReport.model_validate_json(
        (root / "docs" / "examples" / "vosr-admission-report-v1.json").read_text(
            encoding="utf-8"
        )
    )

    assert report.outcome == "research-external-only"
    assert report.automatic_admission is False
    assert "assets.provenance" in report.blocking_checks
    assert "distribution.rights" in report.blocking_checks
    assert report.assessment_sha256 == published.assessment_sha256
    assert report.manifest_sha256 == published.manifest_sha256
    assert report.blocking_checks == published.blocking_checks


def test_checked_in_aurasr_assessment_is_research_external_only() -> None:
    root = Path(__file__).resolve().parents[1]
    assessment, assessment_sha256 = load_admission_assessment(
        root / "docs" / "examples" / "aurasr-admission-v1.yaml"
    )
    report = evaluate_model_admission(
        ManifestRepository().get("aurasr-v2"),
        assessment,
        assessment_sha256=assessment_sha256,
    )
    published = ModelAdmissionReport.model_validate_json(
        (root / "docs" / "examples" / "aurasr-admission-report-v1.json").read_text(
            encoding="utf-8"
        )
    )

    assert report.outcome == "research-external-only"
    assert report.automatic_admission is False
    assert "assets.provenance" in report.blocking_checks
    assert "distribution.rights" in report.blocking_checks
    assert report.assessment_sha256 == published.assessment_sha256
    assert report.manifest_sha256 == published.manifest_sha256
    assert report.blocking_checks == published.blocking_checks


def test_checked_in_realesrgan_control_assessment_is_research_external_only() -> None:
    root = Path(__file__).resolve().parents[1]
    assessment, assessment_sha256 = load_admission_assessment(
        root / "docs" / "examples" / "realesrgan-x4plus-control-admission-v1.yaml"
    )
    report = evaluate_model_admission(
        ManifestRepository().get("realesrgan-x4plus-control"),
        assessment,
        assessment_sha256=assessment_sha256,
    )
    published = ModelAdmissionReport.model_validate_json(
        (
            root
            / "docs"
            / "examples"
            / "realesrgan-x4plus-control-admission-report-v1.json"
        ).read_text(encoding="utf-8")
    )

    assert report.outcome == "research-external-only"
    assert report.automatic_admission is False
    assert "training-data.provenance" in report.blocking_checks
    assert "platforms.providers" in report.blocking_checks
    assert "resources.budget" in report.blocking_checks
    assert "tiling.capacity" in report.blocking_checks
    assert "determinism.evidence" in report.blocking_checks
    assert "hallucination.risk" in report.blocking_checks
    assert "distribution.rights" in report.blocking_checks
    assert report.assessment_sha256 == published.assessment_sha256
    assert report.manifest_sha256 == published.manifest_sha256
    assert report.blocking_checks == published.blocking_checks


def test_checked_in_lanczos_assessment_is_eligible() -> None:
    root = Path(__file__).resolve().parents[1]
    assessment, assessment_sha256 = load_admission_assessment(
        root / "docs" / "examples" / "lanczos-admission-v1.yaml"
    )

    report = evaluate_model_admission(
        ManifestRepository().get("lanczos"),
        assessment,
        assessment_sha256=assessment_sha256,
    )

    assert report.outcome == "eligible-for-human-review"
    assert report.automatic_admission is False


def test_learned_model_with_unknown_data_and_risk_stays_research_only() -> None:
    manifest = ManifestRepository().get("mflux-seedvr2-3b")
    payload = _assessment().model_dump(mode="json")
    payload["model_id"] = manifest.id
    payload["product_need"]["domains"] = ["photo"]
    payload["training_data"] = {
        "status": "undisclosed",
        "sources": [],
        "rationale": "No frozen training-data inventory is attached.",
    }
    payload["target_platforms"] = [
        {
            "platform": "macos-apple-silicon",
            "provider_id": "mlx-metal",
            "device": "mlx",
            "evidence_status": "contract-tested",
            "evidence_reference": "tests/test_mflux_worker.py",
        }
    ]
    payload["resources"].update(
        {
            "max_disk_bytes": 8_000_000_000,
            "peak_vram_bytes": 16_000_000_000,
        }
    )
    payload["tiling"] = {
        "strategy": "vae",
        "max_tested_pixels": 16_777_216,
        "evidence_status": "measured",
        "protocol": "mflux-vae-tiling-v1",
    }
    payload["hallucination_risk"] = {
        "level": "unknown",
        "evidence_status": "unknown",
        "protocol": "not-yet-run",
        "rationale": "S6 is pending.",
    }
    payload["distribution_intent"] = "research-only"

    report = evaluate_model_admission(
        manifest,
        ModelAdmissionAssessment.model_validate(payload),
        assessment_sha256="b" * 64,
    )

    assert report.outcome == "research-external-only"
    assert report.automatic_admission is False
    assert "training-data.provenance" in report.blocking_checks
    assert "hallucination.risk" in report.blocking_checks
    assert "distribution.rights" in report.blocking_checks


def test_report_cannot_hide_a_failed_check() -> None:
    report = evaluate_model_admission(
        ManifestRepository().get("lanczos"),
        _assessment(),
        assessment_sha256="c" * 64,
    ).model_dump(mode="json")
    report["checks"][0]["status"] = "failed"

    with pytest.raises(ValidationError, match="blocking checks disagree"):
        ModelAdmissionReport.model_validate(report)

    report["checks"] = report["checks"][1:]
    report["blocking_checks"] = []
    with pytest.raises(ValidationError, match="every check exactly once"):
        ModelAdmissionReport.model_validate(report)


def test_admission_service_loads_hashes_and_publishes_atomically(tmp_path: Path) -> None:
    assessment_path = tmp_path / "assessment.yaml"
    assessment_path.write_text(
        yaml.safe_dump(_assessment().model_dump(mode="json"), sort_keys=False),
        encoding="utf-8",
    )
    expected_hash = hashlib.sha256(assessment_path.read_bytes()).hexdigest()
    service = ModelAdmissionService()

    report = service.evaluate("lanczos", assessment_path)
    output = service.publish(report, tmp_path / "report.json", overwrite=False)

    assert report.assessment_sha256 == expected_hash
    assert output.is_file()
    with pytest.raises(ValueError, match="already exists"):
        service.publish(report, output, overwrite=False)


def test_admission_assessment_hash_binds_exact_file_bytes(tmp_path: Path) -> None:
    document = yaml.safe_dump(_assessment().model_dump(mode="json"), sort_keys=False)
    lf_path = tmp_path / "lf.yaml"
    crlf_path = tmp_path / "crlf.yaml"
    lf_path.write_bytes(document.replace("\r\n", "\n").encode("utf-8"))
    crlf_path.write_bytes(document.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))

    lf_assessment, lf_hash = load_admission_assessment(lf_path)
    crlf_assessment, crlf_hash = load_admission_assessment(crlf_path)

    assert lf_assessment == crlf_assessment
    assert lf_hash != crlf_hash


def test_admission_loader_rejects_symlink(tmp_path: Path) -> None:
    source = tmp_path / "assessment.yaml"
    source.write_text(
        yaml.safe_dump(_assessment().model_dump(mode="json")),
        encoding="utf-8",
    )
    link = tmp_path / "linked.yaml"
    link.symlink_to(source)

    with pytest.raises(ValueError, match="regular file"):
        load_admission_assessment(link)


def test_models_admission_cli_emits_machine_report(tmp_path: Path) -> None:
    assessment = tmp_path / "assessment.yaml"
    assessment.write_text(
        yaml.safe_dump(_assessment().model_dump(mode="json"), sort_keys=False),
        encoding="utf-8",
    )

    result = CliRunner().invoke(
        app,
        ["models", "admission", "lanczos", "--assessment", str(assessment), "--json"],
    )

    assert result.exit_code == 0
    payload = yaml.safe_load(result.stdout)
    assert payload["command"] == "models.admission"
    assert payload["result"]["report"]["outcome"] == "eligible-for-human-review"
    assert payload["result"]["report"]["automatic_admission"] is False
