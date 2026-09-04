"""Cross-check frozen commercial receipts for both local sessions and evidence ZIPs."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from typing import Any

from raster_upscale.benchmark.import_session import (
    CommercialChallengeDocument,
    CommercialImportReceipt,
)
from raster_upscale.benchmark.schema import BenchmarkSessionRecord
from raster_upscale.corpus.schema import CorpusManifest
from raster_upscale.runs.schema import RunRecord


def _source_hash(section: dict[str, Any] | None) -> str | None:
    source = (section or {}).get("source")
    if not isinstance(source, dict):
        return None
    value = source.get("sha256")
    return value if isinstance(value, str) else None


def verify_commercial_snapshot(
    session: BenchmarkSessionRecord,
    *,
    read_bytes: Callable[[str], bytes],
    file_sha256: Callable[[str], str],
) -> None:
    """Verify snapshot links without depending on historical absolute source paths."""
    has_snapshot = any(key.startswith("commercial_snapshot:") for key in session.artifacts)
    if not has_snapshot and "commercial_snapshot" not in session.model_session:
        # AE5.0 receipts did not include original files. Do not invent them for old evidence.
        return
    if session.model_session.get("commercial_snapshot") != "verified-v1":
        raise ValueError("commercial snapshot version is missing or unsupported")
    try:
        receipt = CommercialImportReceipt.model_validate_json(
            read_bytes(session.artifacts["commercial_import_receipt"])
        )
        challenge = CommercialChallengeDocument.model_validate_json(
            read_bytes("challenge/challenge.json")
        )
        corpus = CorpusManifest.model_validate_json(read_bytes("challenge/protocol/corpus.json"))
        declared = set(session.artifacts.values())

        def require_hash(relative: str, expected: str) -> None:
            if relative not in declared:
                raise ValueError(f"commercial snapshot artifact is undeclared: {relative}")
            if file_sha256(relative) != expected:
                raise ValueError(f"commercial snapshot SHA-256 mismatch: {relative}")

        require_hash("challenge/challenge.json", receipt.challenge_sha256)
        require_hash(session.artifacts["commercial_challenge"], receipt.challenge_sha256)
        require_hash("challenge/protocol/corpus.json", receipt.corpus_sha256)
        expected_id = hashlib.sha256(
            f"{challenge.corpus_sha256}:{','.join(case.case_id for case in challenge.cases)}".encode()
        ).hexdigest()
        if (
            receipt.challenge_id != challenge.challenge_id
            or challenge.challenge_id != expected_id
            or receipt.corpus_id != corpus.id
            or challenge.corpus_id != corpus.id
            or receipt.corpus_sha256 != challenge.corpus_sha256
            or receipt.corpus_sha256 != session.corpus_sha256
        ):
            raise ValueError("commercial snapshot identities disagree")
        outputs = {output.case_id: output for output in receipt.outputs}
        cases = {case.id: case for case in corpus.cases}
        results = {result.case_id: result for result in session.results}
        expected_cases = {case.case_id for case in challenge.cases}
        if (
            set(outputs) != expected_cases
            or set(cases) != expected_cases
            or set(results) != expected_cases
            or set(session.selected_cases) != expected_cases
            or len(corpus.cases) != len(expected_cases)
            or len(session.results) != len(expected_cases)
        ):
            raise ValueError("commercial snapshot cases disagree")
        provenance = {
            **receipt.metadata.parameters,
            "commercial_challenge_id": receipt.challenge_id,
            "commercial_challenge_sha256": receipt.challenge_sha256,
            "commercial_preset": receipt.metadata.preset,
            "commercial_execution_mode": receipt.metadata.execution_mode,
            "commercial_output_color_space": receipt.metadata.output_color_space,
        }
        if any(session.parameters.get(key) != value for key, value in provenance.items()):
            raise ValueError("commercial snapshot metadata disagrees with session")
        application = {
            "application": receipt.metadata.application,
            "application_version": receipt.metadata.application_version,
            "model_name": receipt.metadata.model_name,
        }
        if any(session.parameters.get(key) != value for key, value in application.items()):
            raise ValueError("commercial snapshot application disagrees with session")
        external_application = {
            "external_application": receipt.metadata.application,
            "external_application_version": receipt.metadata.application_version,
            "external_model": receipt.metadata.model_name,
        }
        for item in challenge.cases:
            case = cases[item.case_id]
            output = outputs[item.case_id]
            require_hash(f"challenge/inputs/{item.input_file}", case.input_sha256)
            require_hash(f"challenge/protocol/{case.input_path}", case.input_sha256)
            require_hash(f"challenge/protocol/{case.reference_path}", case.reference_sha256)
            require_hash(f"challenge/outputs/{output.output_file}", output.sha256)
            run = RunRecord.model_validate_json(
                read_bytes(f"{results[item.case_id].run_directory}/run.json")
            )
            if (
                run.adapter_metrics.get("external_result_source_sha256") != output.sha256
                or _source_hash(run.input) != case.input_sha256
                or _source_hash(run.reference) != case.reference_sha256
                or (output.width, output.height) != (case.reference_width, case.reference_height)
                or any(
                    run.context.get(key) != value
                    for key, value in external_application.items()
                )
                or any(
                    run.request.parameters.get(key) != value for key, value in provenance.items()
                )
            ):
                raise ValueError(f"commercial snapshot disagrees with imported run: {item.case_id}")
    except KeyError as exc:
        raise ValueError(f"commercial snapshot is incomplete: {exc}") from exc
