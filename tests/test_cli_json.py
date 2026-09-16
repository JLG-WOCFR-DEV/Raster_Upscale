from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from typer.testing import CliRunner

import raster_upscale.cli as cli_module
from raster_upscale import __version__
from raster_upscale.benchmark.runner import BenchmarkRunner
from raster_upscale.cli import app
from raster_upscale.cli_commands import campaigns as campaign_commands
from raster_upscale.cli_commands import evaluations as evaluation_commands
from raster_upscale.cli_commands import judges as judge_commands
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.jobs.journal import load_job_journal
from raster_upscale.jobs.schema import JobState
from raster_upscale.models.cache import AssetState
from raster_upscale.planning.preflight import (
    PreflightPlan,
    build_benchmark_plan,
)
from raster_upscale.services.models import (
    ManagedAssetStatus,
    ModelAssetFetchContext,
    ModelMutationResult,
    ModelRemovalResult,
)


def _campaign_plan() -> PreflightPlan:
    return PreflightPlan(
        command="campaign.run",
        plan_hash="a" * 64,
        intent={"benchmark_plans": {}},
        checks=[],
        can_execute=True,
        estimated_output_bytes=0,
    )


def _judge_plan() -> PreflightPlan:
    return PreflightPlan(
        command="judge.run",
        plan_hash="c" * 64,
        intent={"protocol_versions": {"job_journal": 1}},
        checks=[],
        can_execute=True,
        estimated_output_bytes=0,
    )


def _payload(result) -> dict:
    assert result.exception is None, result.output
    assert result.stderr == ""
    lines = result.stdout.splitlines()
    assert len(lines) == 1
    return json.loads(lines[0])


def _failure_payload(result, *, exit_code: int) -> dict:
    assert result.exit_code == exit_code
    assert result.stderr == ""
    lines = result.stdout.splitlines()
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload["status"] in {"failed", "partial"}
    return payload


def test_doctor_human_output_prints_receipt_scope() -> None:
    result = CliRunner().invoke(app, ["doctor"], prog_name="raster-upscale")

    assert result.exit_code == 0, result.output
    assert "Hardware receipts" in result.stdout
    assert "inventory" in result.stdout
    assert "inventory ·" in result.stdout


def test_doctor_require_cuda_fails_after_emitting_diagnostic(
    monkeypatch,
) -> None:
    report = cli_module.inspect_environment()
    report.accelerators.cuda_available = False
    report.accelerators.cuda_device_count = 0
    report.accelerators.cuda_devices = []
    monkeypatch.setattr(cli_module, "inspect_environment", lambda: report)

    result = CliRunner().invoke(app, ["doctor", "--json", "--require-cuda"])

    assert result.exit_code == 2
    assert json.loads(result.stdout)["accelerators"]["cuda_available"] is False
    assert "CUDA is required but unavailable" in result.stderr


def test_version_and_models_have_stable_machine_envelopes(tmp_path: Path) -> None:
    runner = CliRunner()
    human_version = runner.invoke(app, ["version"])
    assert human_version.exit_code == 0
    assert human_version.stdout == f"{__version__}\n"
    version = _payload(runner.invoke(app, ["version", "--json"]))
    assert version == {
        "schema_version": 1,
        "command": "version",
        "status": "succeeded",
        "result": {"version": __version__},
        "warnings": [],
        "error": None,
    }

    models = _payload(runner.invoke(app, ["models", "list", "--json"]))
    assert models["command"] == "models.list"
    assert models["status"] == "succeeded"
    assert models["result"]["count"] == len(models["result"]["models"])
    assert {item["id"] for item in models["result"]["models"]} >= {
        "lanczos",
        "pisasr",
        "realplksr-nomos-webphoto-4x",
    }
    lanczos = next(item for item in models["result"]["models"] if item["id"] == "lanczos")
    assert lanczos["display_name"] == "Lanczos reference"
    assert lanczos["runtime_contract"]["framework"] == "pillow"
    assert lanczos["runtime_contract"]["providers"][0]["id"] == "pillow-cpu"
    assert "general" in lanczos["model_contract"]["domains"]
    assert lanczos["readiness"]["schema_version"] == 1
    assert lanczos["readiness"]["runtime_ready"] is True
    assert lanczos["readiness"]["licenses"]["data"] == []

    shown = _payload(runner.invoke(app, ["models", "show", "lanczos", "--json"]))
    assert shown["command"] == "models.show"
    assert shown["result"]["model"]["id"] == "lanczos"
    assert shown["result"]["readiness"]["runtime_ready"] is True

    verification_result = runner.invoke(
        app,
        [
            "models",
            "verify",
            "lanczos",
            "--cache-dir",
            str(tmp_path / "models"),
            "--json",
        ],
    )
    verification = _failure_payload(verification_result, exit_code=1)
    assert verification["command"] == "models.verify"
    assert verification["status"] == "partial"
    assert verification["error"] is None
    assert verification["result"]["model_id"] == "lanczos"
    assert verification["result"]["valid"] is False
    assert verification["result"]["statuses"][0]["state"] == "unmanaged"

    local_asset = tmp_path / "asset.safetensors"
    local_asset.write_bytes(b"fixture")
    installed_path = tmp_path / "cache" / "model.safetensors"
    with patch(
        "raster_upscale.cli_commands.models.ModelAssetService.install_asset",
        return_value=ModelMutationResult(
            path=installed_path,
            status=ManagedAssetStatus(
                model_id="mflux-seedvr2-3b",
                asset_id="seedvr2-transformer",
                state=AssetState.VALID,
                path=installed_path,
                expected_sha256="a" * 64,
                actual_sha256="a" * 64,
                expected_size_bytes=7,
                actual_size_bytes=7,
                reason=None,
            ),
        ),
    ):
        installation = _payload(
            runner.invoke(
                app,
                [
                    "models",
                    "install-asset",
                    "mflux-seedvr2-3b",
                    "seedvr2-transformer",
                    "--file",
                    str(local_asset),
                    "--accept-license",
                    "Apache-2.0",
                    "--json",
                ],
            )
        )
    assert installation["command"] == "models.install-asset"
    assert installation["result"]["asset_id"] == "seedvr2-transformer"
    assert installation["result"]["status"]["state"] == "valid"

    def fetch_asset(*_args, **kwargs):
        kwargs["progress"](3, 7)
        kwargs["progress"](7, 7)
        return ModelMutationResult(
            path=installed_path,
            status=ManagedAssetStatus(
                model_id="mflux-seedvr2-3b",
                asset_id="seedvr2-transformer",
                state=AssetState.VALID,
                path=installed_path,
                expected_sha256="a" * 64,
                actual_sha256="a" * 64,
                expected_size_bytes=7,
                actual_size_bytes=7,
                reason=None,
            ),
        )

    with (
        patch(
            "raster_upscale.cli_commands.models.ModelAssetService.fetch_asset_context",
            return_value=ModelAssetFetchContext(
                model_id="mflux-seedvr2-3b",
                asset_id="seedvr2-transformer",
                source="https://example.invalid/asset.safetensors",
                cache=tmp_path / "cache",
                size_bytes=7,
                license="Apache-2.0",
            ),
        ),
        patch(
            "raster_upscale.cli_commands.models.ModelAssetService.fetch_asset",
            side_effect=fetch_asset,
        ),
    ):
        download_result = runner.invoke(
            app,
            [
                "models",
                "fetch-asset",
                "mflux-seedvr2-3b",
                "seedvr2-transformer",
                "--accept-license",
                "Apache-2.0",
                "--json",
                "--progress",
                "jsonl",
            ],
        )
    assert download_result.exit_code == 0, download_result.output
    download = json.loads(download_result.stdout)
    assert download["command"] == "models.fetch-asset"
    assert download["result"]["asset_id"] == "seedvr2-transformer"
    progress_events = [json.loads(line) for line in download_result.stderr.splitlines()]
    assert [event["event"] for event in progress_events] == [
        "started",
        "progress",
        "progress",
        "progress",
    ]
    assert progress_events[-1]["progress"]["current"] == 7

    with patch(
        "raster_upscale.cli_commands.models.ModelAssetService.install",
        return_value=ModelMutationResult(
            path=installed_path,
            status=ManagedAssetStatus(
                model_id="realplksr-nomos-webphoto-4x",
                asset_id="checkpoint",
                state=AssetState.VALID,
                path=installed_path,
                expected_sha256="b" * 64,
                actual_sha256="b" * 64,
                expected_size_bytes=7,
                actual_size_bytes=7,
                reason=None,
            ),
        ),
    ):
        checkpoint_installation = _payload(
            runner.invoke(
                app,
                [
                    "models",
                    "install",
                    "realplksr-nomos-webphoto-4x",
                    "--file",
                    str(local_asset),
                    "--accept-license",
                    "CC-BY-4.0",
                    "--json",
                ],
            )
        )
    assert checkpoint_installation["command"] == "models.install"
    assert checkpoint_installation["result"]["asset_id"] == "checkpoint"

    removed_path = tmp_path / "cache" / "realplksr-nomos-webphoto-4x"
    with patch(
        "raster_upscale.cli_commands.models.ModelAssetService.remove",
        return_value=ModelRemovalResult(path=removed_path, removed=True),
    ):
        removal = _payload(
            runner.invoke(
                app,
                [
                    "models",
                    "remove",
                    "realplksr-nomos-webphoto-4x",
                    "--yes",
                    "--json",
                ],
            )
        )
    assert removal["command"] == "models.remove"
    assert removal["result"] == {
        "model_id": "realplksr-nomos-webphoto-4x",
        "path": str(removed_path),
        "removed": True,
    }

    refused_removal = _failure_payload(
        runner.invoke(
            app,
            ["models", "remove", "realplksr-nomos-webphoto-4x", "--json"],
        ),
        exit_code=2,
    )
    assert refused_removal["command"] == "models.remove"
    assert refused_removal["error"]["code"] == "models.remove-confirmation-required"

    backends = _payload(runner.invoke(app, ["models", "backends", "--json"]))
    assert backends["command"] == "models.backends"
    assert backends["result"]["catalog"]["bakeoff"]["status"] == "pending-hardware"
    assert backends["result"]["probe"]["selection"] is None
    assert backends["result"]["probe"]["environment_sha256"]

    evaluators = _payload(runner.invoke(app, ["judge", "evaluators", "--json"]))
    assert evaluators["command"] == "judge.evaluators"
    assert evaluators["result"]["snapshot"]["catalog_sha256"]
    assert not any(
        item["status"] == "human-calibrated"
        for item in evaluators["result"]["catalog"]["evaluators"]
    )


def test_commercial_challenge_export_has_a_machine_envelope(tmp_path: Path) -> None:
    smoke, corpus = generate_smoke_corpus(
        tmp_path / "smoke", cases_per_family=1, include_technical=False, overwrite=True
    )
    output = tmp_path / "challenge"

    payload = _payload(
        CliRunner().invoke(
            app,
            [
                "export",
                "commercial-challenge",
                "--corpus",
                str(corpus),
                "--output",
                str(output),
                "--case",
                smoke.cases[0].id,
                "--json",
            ],
        )
    )

    assert payload["command"] == "export.commercial-challenge"
    assert payload["status"] == "succeeded"
    assert payload["result"]["path"] == str(output)
    assert payload["result"]["manifest_path"] == str(output / "challenge.json")
    assert payload["result"]["case_count"] == 1
    assert payload["result"]["corpus_id"] == smoke.id
    assert payload["result"]["conflict_action"] == "use"
    assert payload["result"]["skipped"] is False


def test_commercial_challenge_import_has_a_machine_envelope(tmp_path: Path) -> None:
    smoke, corpus = generate_smoke_corpus(
        tmp_path / "smoke", cases_per_family=1, include_technical=False, overwrite=True
    )
    challenge = tmp_path / "challenge"
    runner = CliRunner()
    export_result = runner.invoke(
        app,
        [
            "export",
            "commercial-challenge",
            "--corpus",
            str(corpus),
            "--output",
            str(challenge),
            "--case",
            smoke.cases[0].id,
            "--json",
        ],
    )
    assert export_result.exit_code == 0, export_result.output
    case = smoke.cases[0]
    shutil.copy2(case.resolve_reference(corpus), challenge / "outputs" / f"{case.id}.png")

    payload = _payload(
        runner.invoke(
            app,
            [
                "import-challenge",
                "--challenge",
                str(challenge),
                "--application",
                "Topaz Gigapixel",
                "--application-version",
                "9.0.1",
                "--model-name",
                "Standard",
                "--preset",
                "Recover v2",
                "--execution-mode",
                "local",
                "--output-color-space",
                "sRGB IEC61966-2.1",
                "--output-root",
                str(tmp_path / "benchmarks"),
                "--json",
            ],
        )
    )

    assert payload["command"] == "import-challenge"
    assert payload["status"] == "succeeded"
    assert payload["result"]["challenge_id"]
    assert payload["result"]["application"] == "Topaz Gigapixel"
    assert payload["result"]["execution_mode"] == "local"
    assert payload["result"]["succeeded"] == 1
    assert payload["result"]["failed"] == 0
    assert Path(payload["result"]["receipt_path"]).is_file()


def test_run_and_benchmark_json_do_not_mix_human_output(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    Image.new("RGB", (8, 6), (10, 20, 30)).save(source)
    runner = CliRunner()
    run_args = [
        "run",
        "--model",
        "lanczos",
        "--input",
        str(source),
        "--scale",
        "2",
        "--output-root",
        str(tmp_path / "runs"),
        "--no-report",
        "--json",
    ]
    dry_run = _payload(runner.invoke(app, [*run_args, "--dry-run"]))
    assert dry_run["result"]["dry_run"] is True
    assert dry_run["result"]["plan"]["can_execute"] is True
    assert not (tmp_path / "runs").exists()
    run = _payload(runner.invoke(app, run_args))
    assert run["command"] == "run"
    assert run["result"]["status"] == "succeeded"
    assert Path(run["result"]["output"]).is_file()
    assert run["result"]["report"] is None
    assert run["result"]["plan_hash"] == dry_run["result"]["plan"]["plan_hash"]
    run_record = json.loads(
        Path(run["result"]["run_directory"], "run.json").read_text(encoding="utf-8")
    )
    assert run_record["context"]["preflight_plan_hash"] == run["result"]["plan_hash"]
    run_job = load_job_journal(Path(run["result"]["job_journal"]))
    assert run_job.state is JobState.SUCCEEDED
    assert run_record["context"]["job"]["fingerprint"] == run_job.fingerprint.value

    _, corpus_path = generate_smoke_corpus(tmp_path / "corpus", seed=3, cases_per_family=1)
    benchmark = _payload(
        runner.invoke(
            app,
            [
                "benchmark",
                "run",
                "--corpus",
                str(corpus_path),
                "--model",
                "lanczos",
                "--device",
                "cpu",
                "--dtype",
                "uint8",
                "--limit",
                "1",
                "--output-root",
                str(tmp_path / "benchmarks"),
                "--json",
            ],
        )
    )
    assert benchmark["command"] == "benchmark.run"
    assert benchmark["result"]["succeeded"] == 1
    assert benchmark["result"]["failed"] == 0
    assert Path(benchmark["result"]["artifacts"]["report"]).is_file()
    session_record = json.loads(
        Path(benchmark["result"]["session_directory"], "session.json").read_text(encoding="utf-8")
    )
    assert (
        session_record["model_session"]["preflight_plan_hash"] == benchmark["result"]["plan_hash"]
    )
    benchmark_job = load_job_journal(Path(benchmark["result"]["job_journal"]))
    assert benchmark_job.state is JobState.SUCCEEDED
    assert session_record["model_session"]["job"]["fingerprint"] == (
        benchmark_job.fingerprint.value
    )
    terminal_resume = _failure_payload(
        runner.invoke(
            app,
            [
                "benchmark",
                "run",
                "--corpus",
                str(corpus_path),
                "--model",
                "lanczos",
                "--device",
                "cpu",
                "--dtype",
                "uint8",
                "--limit",
                "1",
                "--output-root",
                str(tmp_path / "benchmarks"),
                "--resume",
                benchmark["result"]["session_directory"],
                "--dry-run",
                "--json",
            ],
        ),
        exit_code=2,
    )
    assert terminal_resume["error"]["code"] == "benchmark.configuration"
    assert "cannot be resumed" in terminal_resume["error"]["message"]


def test_batch_cli_dry_run_and_machine_result_are_stable(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    (inputs / "nested").mkdir(parents=True)
    Image.new("RGB", (8, 6), (10, 20, 30)).save(inputs / "a.png")
    Image.new("RGB", (5, 7), (40, 50, 60)).save(inputs / "nested" / "b.jpg")
    evidence = tmp_path / "batch-runs"
    outputs = tmp_path / "outputs"
    arguments = [
        "batch",
        "run",
        str(inputs),
        "--model",
        "lanczos",
        "--device",
        "cpu",
        "--dtype",
        "uint8",
        "--scale",
        "2",
        "--preserve-tree",
        "--output-format",
        "jpeg",
        "--quality",
        "90",
        "--output-root",
        str(evidence),
        "--output-dir",
        str(outputs),
        "--json",
    ]
    runner = CliRunner()

    dry_run = _payload(runner.invoke(app, [*arguments, "--dry-run"]))

    assert dry_run["command"] == "batch.run"
    assert dry_run["result"]["dry_run"] is True
    assert dry_run["result"]["plan"]["intent"]["pipeline"]["inference_lanes"] == 1
    assert dry_run["result"]["plan"]["intent"]["delivery"]["format"] == "jpeg"
    assert not evidence.exists()
    assert not outputs.exists()

    result = _payload(runner.invoke(app, arguments))

    assert result["command"] == "batch.run"
    assert result["result"]["plan_hash"] == dry_run["result"]["plan"]["plan_hash"]
    assert result["result"]["succeeded"] == 2
    assert result["result"]["failed"] == 0
    assert result["result"]["skipped"] == 0
    batch_directory = Path(result["result"]["batch_directory"])
    record = json.loads((batch_directory / "batch.json").read_text(encoding="utf-8"))
    assert record["document_type"] == "user-batch"
    assert record["schema_version"] == 7
    assert record["delivery_spec"]["quality"] == 90
    assert record["model_session"]["reuse_count"] == 2
    assert (outputs / "a-upscaled.jpg").is_file()
    assert (outputs / "nested" / "b-upscaled.jpg").is_file()
    assert all(Path(path).is_file() for path in result["result"]["outputs"])
    assert load_job_journal(batch_directory / "job.json").state is JobState.SUCCEEDED

    terminal_resume = _failure_payload(
        runner.invoke(
            app,
            [*arguments, "--resume", str(batch_directory), "--dry-run"],
        ),
        exit_code=2,
    )
    assert terminal_resume["error"]["code"] == "batch.configuration"
    assert "cannot be resumed" in terminal_resume["error"]["message"]


def test_rejected_batch_preflight_emits_one_subprocess_envelope_and_exits_two(
    tmp_path: Path,
) -> None:
    source = tmp_path / "input.png"
    Image.new("RGB", (8, 6), (25, 75, 125)).save(source)
    evidence = tmp_path / "proofs"
    outputs = tmp_path / "outputs"

    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "raster_upscale",
            "batch",
            "run",
            str(source),
            "--model",
            "lanczos",
            "--device",
            "cuda",
            "--dtype",
            "uint8",
            "--scale",
            "2",
            "--output-root",
            str(evidence),
            "--output-dir",
            str(outputs),
            "--json",
            "--progress",
            "off",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    assert completed.returncode == 2, completed.stderr
    assert len(lines) == 1, completed.stdout
    envelope = json.loads(lines[0])
    assert envelope["command"] == "batch.run"
    assert envelope["status"] == "failed"
    assert envelope["error"]["code"] == "preflight.failed"
    failed_checks = envelope["error"]["details"]["failed_checks"]
    assert any(check["code"] == "runtime.device" for check in failed_checks)
    assert any("cuda" in check["detail"] for check in failed_checks)
    assert not evidence.exists()
    assert not outputs.exists()


def test_batch_cli_item_param_does_not_change_plan_hash(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    checker = Image.new("RGB", (8, 6), (10, 20, 30))
    for x in range(8):
        for y in range(6):
            if (x + y) % 2 == 0:
                checker.putpixel((x, y), (220, 30, 40))
    checker.save(inputs / "a.png")
    checker.save(inputs / "b.png")
    evidence = tmp_path / "batch-runs"
    outputs = tmp_path / "outputs"
    arguments = [
        "batch",
        "run",
        str(inputs),
        "--model",
        "lanczos",
        "--device",
        "cpu",
        "--dtype",
        "uint8",
        "--scale",
        "2",
        "--output-root",
        str(evidence),
        "--output-dir",
        str(outputs),
        "--json",
    ]
    runner = CliRunner()
    overlay = ["--item-param", "item-000002:sharpening=0.5"]

    dry_plain = _payload(runner.invoke(app, [*arguments, "--dry-run"]))
    dry_overlay = _payload(runner.invoke(app, [*arguments, *overlay, "--dry-run"]))
    assert dry_plain["result"]["plan"]["plan_hash"] == dry_overlay["result"]["plan"]["plan_hash"]
    assert not evidence.exists()

    unknown = _failure_payload(
        runner.invoke(app, [*arguments, "--item-param", "item-000009:sharpening=0.5", "--json"]),
        exit_code=2,
    )
    assert "unknown batch item ids" in unknown["error"]["message"]
    assert not evidence.exists()

    result = _payload(runner.invoke(app, [*arguments, *overlay]))
    assert result["result"]["plan_hash"] == dry_plain["result"]["plan"]["plan_hash"]
    assert result["result"]["succeeded"] == 2
    record = json.loads(
        (Path(result["result"]["batch_directory"]) / "batch.json").read_text(encoding="utf-8")
    )
    assert record["items"][0]["execution"]["source"] == "inherit"
    assert record["items"][1]["execution"]["source"] == "override"
    assert record["items"][1]["execution"]["parameters"]["sharpening"] == 0.5
    first = Path(record["items"][0]["delivered_output"]).read_bytes()
    second = Path(record["items"][1]["delivered_output"]).read_bytes()
    assert first != second


def test_batch_cli_item_geometry_does_not_change_plan_hash(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    Image.new("RGB", (8, 6), (10, 20, 30)).save(inputs / "a.png")
    Image.new("RGB", (8, 6), (40, 50, 60)).save(inputs / "b.png")
    evidence = tmp_path / "batch-runs"
    outputs = tmp_path / "outputs"
    arguments = [
        "batch",
        "run",
        str(inputs),
        "--model",
        "lanczos",
        "--device",
        "cpu",
        "--dtype",
        "uint8",
        "--scale",
        "2",
        "--output-root",
        str(evidence),
        "--output-dir",
        str(outputs),
        "--json",
    ]
    runner = CliRunner()
    overlay = ["--item-geometry", "item-000002:scale=4"]

    dry_plain = _payload(runner.invoke(app, [*arguments, "--dry-run"]))
    dry_overlay = _payload(runner.invoke(app, [*arguments, *overlay, "--dry-run"]))
    assert dry_plain["result"]["plan"]["plan_hash"] == dry_overlay["result"]["plan"]["plan_hash"]
    assert not evidence.exists()

    unknown = _failure_payload(
        runner.invoke(app, [*arguments, "--item-geometry", "item-000009:scale=4", "--json"]),
        exit_code=2,
    )
    assert "unknown batch item ids" in unknown["error"]["message"]
    assert not evidence.exists()

    result = _payload(runner.invoke(app, [*arguments, *overlay]))
    assert result["result"]["plan_hash"] == dry_plain["result"]["plan"]["plan_hash"]
    assert result["result"]["succeeded"] == 2
    record = json.loads(
        (Path(result["result"]["batch_directory"]) / "batch.json").read_text(encoding="utf-8")
    )
    assert record["items"][0]["execution"]["source"] == "inherit"
    assert record["items"][1]["execution"]["source"] == "override"
    assert record["items"][1]["execution"]["geometry_request"]["scale"] == 4.0
    with Image.open(record["items"][0]["delivered_output"]) as first:
        assert first.size == (16, 12)
    with Image.open(record["items"][1]["delivered_output"]) as second:
        assert second.size == (32, 24)


def test_batch_cli_item_format_does_not_change_plan_hash(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    Image.new("RGB", (8, 6), (10, 20, 30)).save(inputs / "a.png")
    Image.new("RGB", (8, 6), (40, 50, 60)).save(inputs / "b.png")
    evidence = tmp_path / "batch-runs"
    outputs = tmp_path / "outputs"
    arguments = [
        "batch",
        "run",
        str(inputs),
        "--model",
        "lanczos",
        "--device",
        "cpu",
        "--dtype",
        "uint8",
        "--scale",
        "2",
        "--output-root",
        str(evidence),
        "--output-dir",
        str(outputs),
        "--json",
    ]
    runner = CliRunner()
    overlay = ["--item-format", "item-000002:format=jpeg"]

    dry_plain = _payload(runner.invoke(app, [*arguments, "--dry-run"]))
    dry_overlay = _payload(runner.invoke(app, [*arguments, *overlay, "--dry-run"]))
    assert dry_plain["result"]["plan"]["plan_hash"] == dry_overlay["result"]["plan"]["plan_hash"]
    assert not evidence.exists()

    unknown = _failure_payload(
        runner.invoke(app, [*arguments, "--item-format", "item-000009:format=jpeg", "--json"]),
        exit_code=2,
    )
    assert "unknown batch item ids" in unknown["error"]["message"]
    assert not evidence.exists()

    result = _payload(runner.invoke(app, [*arguments, *overlay]))
    assert result["result"]["plan_hash"] == dry_plain["result"]["plan"]["plan_hash"]
    assert result["result"]["succeeded"] == 2
    record = json.loads(
        (Path(result["result"]["batch_directory"]) / "batch.json").read_text(encoding="utf-8")
    )
    assert record["items"][0]["execution"]["source"] == "inherit"
    assert record["items"][1]["execution"]["source"] == "override"
    assert record["items"][1]["execution"]["delivery_spec"]["format"] == "jpeg"
    assert Path(record["items"][1]["delivered_output"]).suffix == ".jpg"


def test_batch_cli_resumes_item_format_overlay_without_repeating_the_flag(
    tmp_path: Path,
) -> None:
    from raster_upscale.batch.delivery import resolve_delivery_spec
    from raster_upscale.batch.geometry import build_geometry_request
    from raster_upscale.batch.runner import BatchRunner
    from raster_upscale.batch.schema import DeliveryFormat
    from raster_upscale.conflicts import ConflictPolicy
    from raster_upscale.jobs.cancellation import PauseToken
    from raster_upscale.planning import build_batch_plan
    from raster_upscale.recipes.repository import resolve_recipe
    from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent

    inputs = tmp_path / "inputs"
    inputs.mkdir()
    Image.new("RGB", (8, 6), (10, 20, 30)).save(inputs / "a.png")
    Image.new("RGB", (8, 6), (40, 50, 60)).save(inputs / "b.png")
    evidence = tmp_path / "batch-runs"
    outputs = tmp_path / "outputs"
    plan = build_batch_plan(
        input_specifications=[str(inputs)],
        model_id="lanczos",
        output_root=evidence,
        output_directory=outputs,
        geometry_request=build_geometry_request(
            scale=2,
            width=None,
            height=None,
            long_edge=None,
            megapixels=None,
            physical_width=None,
            physical_height=None,
            physical_unit=None,
            ppi=None,
            restore_1x=False,
        ),
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        model_path=None,
        preserve_tree=False,
        name_suffix="-upscaled",
        conflict_policy=ConflictPolicy.FAIL,
        continue_on_error=True,
        delivery_spec=resolve_delivery_spec(
            output_format=DeliveryFormat.PNG,
            quality=None,
            bit_depth=8,
        ),
        recipe=resolve_recipe(
            model_id="lanczos",
            intent=UpscaleIntent.RESTORE,
            domain=RecipeDomain.PHOTO,
            parameters={},
        ),
    )
    pause = PauseToken()

    def on_progress(update) -> None:
        if update.phase == "batch-files" and update.current == 1:
            pause.pause("pause after first durable item", source="test")

    paused, batch_directory = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
        progress=on_progress,
        pause=pause,
        item_format_overrides={"item-000001": {"format": DeliveryFormat.JPEG}},
    )
    first_output = paused.items[0].delivered_output
    assert Path(first_output).suffix == ".jpg"

    result = _payload(
        CliRunner().invoke(
            app,
            [
                "batch",
                "run",
                str(inputs),
                "--model",
                "lanczos",
                "--device",
                "cpu",
                "--dtype",
                "uint8",
                "--scale",
                "2",
                "--output-root",
                str(evidence),
                "--output-dir",
                str(outputs),
                "--resume",
                str(batch_directory),
                "--json",
            ],
        )
    )
    assert result["result"]["plan_hash"] == plan.plan_hash
    assert result["result"]["resumed"] is True
    assert result["result"]["succeeded"] == 2
    assert Path(result["result"]["outputs"][0]).suffix in {".jpg", ".png"}
    record = json.loads((batch_directory / "batch.json").read_text(encoding="utf-8"))
    assert record["items"][0]["delivered_output"] == first_output
    assert Path(record["items"][1]["delivered_output"]).suffix == ".png"


def test_batch_cli_item_model_is_recorded_without_changing_plan_hash(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    Image.new("RGB", (8, 6), (10, 20, 30)).save(inputs / "a.png")
    Image.new("RGB", (8, 6), (40, 50, 60)).save(inputs / "b.png")
    evidence = tmp_path / "batch-runs"
    outputs = tmp_path / "outputs"
    arguments = [
        "batch",
        "run",
        str(inputs),
        "--model",
        "lanczos",
        "--device",
        "cpu",
        "--dtype",
        "uint8",
        "--scale",
        "2",
        "--output-root",
        str(evidence),
        "--output-dir",
        str(outputs),
        "--json",
    ]
    runner = CliRunner()
    overlay = ["--item-model", "item-000002:model=mflux-seedvr2-3b"]

    dry_plain = _payload(runner.invoke(app, [*arguments, "--dry-run"]))
    dry_overlay = _payload(runner.invoke(app, [*arguments, *overlay, "--dry-run"]))
    assert dry_plain["result"]["plan"]["plan_hash"] == dry_overlay["result"]["plan"]["plan_hash"]
    assert not evidence.exists()
    assert dry_overlay["result"]["effective_items"][1]["model_id"] == "mflux-seedvr2-3b"
    assert dry_overlay["result"]["plan"]["intent"]["model_id"] == "lanczos"

    unknown = _failure_payload(
        runner.invoke(
            app, [*arguments, "--item-model", "item-000009:model=mflux-seedvr2-3b", "--json"]
        ),
        exit_code=2,
    )
    assert "unknown batch item ids" in unknown["error"]["message"]
    assert not evidence.exists()


def test_batch_cli_physical_target_records_pixels_and_verified_ppi(tmp_path: Path) -> None:
    source = tmp_path / "input.png"
    Image.new("RGB", (40, 20), (10, 20, 30)).save(source)
    evidence = tmp_path / "batch-runs"
    outputs = tmp_path / "outputs"
    result = _payload(
        CliRunner().invoke(
            app,
            [
                "batch",
                "run",
                str(source),
                "--model",
                "lanczos",
                "--device",
                "cpu",
                "--dtype",
                "uint8",
                "--physical-width",
                "2.54",
                "--physical-unit",
                "cm",
                "--ppi",
                "100",
                "--output-root",
                str(evidence),
                "--output-dir",
                str(outputs),
                "--json",
            ],
        )
    )

    record = json.loads(
        (Path(result["result"]["batch_directory"]) / "batch.json").read_text(encoding="utf-8")
    )
    item = record["items"][0]
    assert record["geometry_request"]["mode"] == "physical"
    assert (item["input"]["target_width"], item["input"]["target_height"]) == (100, 50)
    assert item["delivery"]["requested_resolution_ppi"] == 100
    assert abs(item["delivery"]["output_resolution_ppi"] - 100) < 0.02
    with Image.open(item["delivered_output"]) as delivered:
        assert delivered.size == (100, 50)
        assert abs(delivered.info["dpi"][0] - 100) < 0.02


def test_batch_cli_rejects_ambiguous_geometry_targets(tmp_path: Path) -> None:
    source = tmp_path / "input.png"
    Image.new("RGB", (8, 6), (10, 20, 30)).save(source)

    payload = _failure_payload(
        CliRunner().invoke(
            app,
            [
                "batch",
                "run",
                str(source),
                "--model",
                "lanczos",
                "--scale",
                "2",
                "--long-edge",
                "100",
                "--json",
            ],
        ),
        exit_code=2,
    )

    assert payload["error"]["code"] == "batch.configuration"
    assert "exactly one geometry target" in payload["error"]["message"]


def test_benchmark_cli_resumes_and_reruns_failed_cases(tmp_path: Path) -> None:
    _, corpus_path = generate_smoke_corpus(
        tmp_path / "resume-corpus",
        seed=31,
        cases_per_family=1,
        include_technical=False,
    )
    output_root = tmp_path / "resume-benchmarks"
    plan = build_benchmark_plan(
        corpus_manifest=corpus_path,
        model_id="lanczos",
        output_root=output_root,
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        model_path=None,
        families=None,
        case_ids=None,
        limit=1,
        continue_on_error=True,
    )
    with patch(
        "raster_upscale.benchmark.runner.attach_roi_artifacts",
        side_effect=ValueError("first attempt failed"),
    ):
        _, session_directory = BenchmarkRunner().run(
            corpus_manifest=corpus_path,
            model_id="lanczos",
            output_root=output_root,
            device="cpu",
            dtype="uint8",
            seed=42,
            parameters={},
            limit=1,
            preflight_plan_hash=plan.plan_hash,
            job_fingerprint=build_job_fingerprint(plan),
        )

    resumed = _payload(
        CliRunner().invoke(
            app,
            [
                "benchmark",
                "run",
                "--corpus",
                str(corpus_path),
                "--model",
                "lanczos",
                "--device",
                "cpu",
                "--dtype",
                "uint8",
                "--limit",
                "1",
                "--output-root",
                str(output_root),
                "--resume",
                str(session_directory),
                "--rerun-failed",
                "--json",
            ],
        )
    )

    assert resumed["result"]["resumed"] is True
    assert resumed["result"]["attempts"] == 2
    assert resumed["result"]["succeeded"] == 1
    assert resumed["result"]["failed"] == 0
    assert load_job_journal(session_directory / "job.json").state is JobState.SUCCEEDED


def test_campaign_cli_resumes_partial_job_and_child_session(tmp_path: Path) -> None:
    _, corpus_path = generate_smoke_corpus(
        tmp_path / "campaign-resume-corpus",
        seed=32,
        cases_per_family=1,
        include_technical=False,
    )
    campaign_path = tmp_path / "campaign-resume.json"
    campaign_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "id": "resume-campaign",
                "title": "Resume campaign",
                "corpus": str(corpus_path),
                "benchmarks": [
                    {
                        "id": "lanczos-cpu",
                        "model": "lanczos",
                        "device": "cpu",
                        "dtype": "uint8",
                        "output_root": str(tmp_path / "campaign-resume-benchmarks"),
                        "limit": 1,
                    }
                ],
                "evaluation_output": str(tmp_path / "campaign-resume-evaluations"),
            }
        ),
        encoding="utf-8",
    )
    base_args = [
        "campaign",
        "run",
        str(campaign_path),
        "--skip-judges",
        "--json",
    ]
    runner = CliRunner()
    with patch(
        "raster_upscale.benchmark.runner.attach_roi_artifacts",
        side_effect=ValueError("transient campaign failure"),
    ):
        first_result = runner.invoke(app, base_args)
    assert first_result.exit_code == 1, first_result.output
    first = json.loads(first_result.stdout)
    assert first["status"] == "partial"
    job_path = Path(first["result"]["benchmarks"]["job_journal"])
    assert load_job_journal(job_path).state is JobState.PARTIAL

    resumed = _payload(
        runner.invoke(
            app,
            [
                *base_args,
                "--resume",
                str(job_path),
                "--rerun-failed",
            ],
        )
    )

    benchmarks = resumed["result"]["benchmarks"]
    assert benchmarks["resumed"] is True
    assert benchmarks["attempts"] == 2
    assert benchmarks["benchmarks"]["lanczos-cpu"]["failed"] == 0
    assert load_job_journal(job_path).state is JobState.SUCCEEDED


def test_judge_cli_resumes_partial_job_and_passes_prior_results(
    tmp_path: Path,
    monkeypatch,
) -> None:
    import raster_upscale.campaign.judge_runner as judge_module

    session = tmp_path / "judge-resume-session"
    session.mkdir()
    (session / "session.json").write_text("{}", encoding="utf-8")
    output = tmp_path / "judge-resume-output"
    monkeypatch.setattr(judge_commands, "build_judge_plan", lambda **_kwargs: _judge_plan())
    calls: list[dict] = []

    def fake_run_judges(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            return {
                "judges": {
                    "lpips": {
                        "ok": False,
                        "exit_code": 1,
                        "output_dir": str(output / "lpips"),
                    }
                },
                "all_ok": False,
                "output": str(output),
            }
        return {
            "judges": {
                "lpips": {
                    "ok": True,
                    "exit_code": 0,
                    "output_dir": str(output / "lpips"),
                }
            },
            "all_ok": True,
            "output": str(output),
        }

    monkeypatch.setattr(judge_module, "run_judges", fake_run_judges)
    base_args = [
        "judge",
        "run",
        "--session",
        str(session),
        "--output",
        str(output),
        "--lpips",
        "--no-scoreboard",
        "--no-matrix-slice",
        "--no-summary",
        "--json",
    ]
    runner = CliRunner()
    first_result = runner.invoke(app, base_args)
    assert first_result.exit_code == 1, first_result.output
    first = json.loads(first_result.stdout)
    job_path = Path(first["result"]["job_journal"])

    resumed = _payload(
        runner.invoke(
            app,
            [*base_args, "--resume", str(job_path), "--rerun-failed"],
        )
    )

    assert calls[1]["resume_results"]["lpips"]["ok"] is False
    assert calls[1]["rerun_failed"] is True
    assert resumed["result"]["resumed"] is True
    assert resumed["result"]["attempts"] == 2
    assert load_job_journal(job_path).state is JobState.SUCCEEDED


def test_explicit_plain_progress_keeps_json_stdout_clean(tmp_path: Path) -> None:
    source = tmp_path / "progress-source.png"
    Image.new("RGB", (6, 4), (10, 20, 30)).save(source)

    result = CliRunner().invoke(
        app,
        [
            "run",
            "--model",
            "lanczos",
            "--input",
            str(source),
            "--scale",
            "2",
            "--output-root",
            str(tmp_path / "progress-runs"),
            "--no-report",
            "--json",
            "--progress",
            "plain",
        ],
    )

    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["command"] == "run"
    assert "[prepare]" in result.stderr
    assert "[finalize]" in result.stderr


def test_evaluation_campaign_and_judge_json_envelopes(
    tmp_path: Path,
    monkeypatch,
) -> None:
    import raster_upscale.campaign.judge_runner as judge_module
    import raster_upscale.campaign.runner as campaign_module

    evaluation = tmp_path / "evaluation"
    evaluation.mkdir()
    vote = tmp_path / "vote.json"
    vote.write_text("{}", encoding="utf-8")
    destination = tmp_path / "summary"
    destination.mkdir()
    monkeypatch.setattr(
        evaluation_commands,
        "summarize_submissions",
        lambda **_kwargs: (
            {"evaluation_id": "eval-fixture", "submission_count": 2},
            destination,
        ),
    )
    runner = CliRunner()
    summarized = _payload(
        runner.invoke(
            app,
            [
                "evaluation",
                "summarize",
                "--evaluation",
                str(evaluation),
                "--votes",
                str(vote),
                "--json",
            ],
        )
    )
    assert summarized["command"] == "evaluation.summarize"
    assert summarized["result"]["submission_count"] == 2

    campaign_path = tmp_path / "campaign.yaml"
    campaign_path.write_text("schema_version: 1\n", encoding="utf-8")
    bench_report = {
        "benchmarks": {
            "baseline": {
                "ok": True,
                "failed": 0,
                "succeeded": 1,
                "session_path": str(tmp_path / "session"),
            }
        }
    }
    monkeypatch.setattr(
        campaign_module,
        "run_campaign_benchmarks",
        lambda *_args, **_kwargs: bench_report,
    )
    monkeypatch.setattr(
        campaign_commands, "build_campaign_plan", lambda *_args, **_kwargs: _campaign_plan()
    )
    campaign = _payload(
        runner.invoke(
            app,
            ["campaign", "run", str(campaign_path), "--skip-judges", "--json"],
        )
    )
    assert campaign["command"] == "campaign.run"
    assert campaign["result"] == {"benchmarks": bench_report, "judges": None}
    campaign_job = load_job_journal(Path(campaign["result"]["benchmarks"]["job_journal"]))
    assert campaign_job.state is JobState.SUCCEEDED

    campaign_judge_report = {
        "all_ok": True,
        "judges": {"lpips": {"ok": True, "output_dir": str(tmp_path / "rank")}},
        "summary_path": str(tmp_path / "SUMMARY.md"),
    }
    monkeypatch.setattr(
        campaign_module,
        "run_campaign_judges",
        lambda *_args, **_kwargs: campaign_judge_report,
    )
    monkeypatch.setattr(
        campaign_commands,
        "build_campaign_judge_plan",
        lambda *_args, **_kwargs: PreflightPlan(
            command="campaign.judge",
            plan_hash="d" * 64,
            intent={
                "job_root": str(tmp_path / "campaign-judge-jobs"),
                "session_map": {"baseline": str(tmp_path / "session")},
                "judges": ["lpips"],
                "protocol_versions": {"job_journal": 1},
            },
            checks=[],
            can_execute=True,
            estimated_output_bytes=0,
        ),
    )
    campaign_judged = _payload(
        runner.invoke(app, ["campaign", "judge", str(campaign_path), "--json"])
    )
    assert campaign_judged["command"] == "campaign.judge"
    assert (
        load_job_journal(Path(campaign_judged["result"]["job_journal"])).state is JobState.SUCCEEDED
    )

    session = tmp_path / "session"
    session.mkdir()
    judge_report = {
        "all_ok": True,
        "judges": {"lpips": {"ok": True, "output_dir": str(tmp_path / "lpips")}},
    }
    monkeypatch.setattr(
        judge_module,
        "run_judges",
        lambda **_kwargs: judge_report,
    )
    monkeypatch.setattr(judge_commands, "build_judge_plan", lambda **_kwargs: _judge_plan())
    judged = _payload(
        runner.invoke(
            app,
            [
                "judge",
                "run",
                "--session",
                str(session),
                "--lpips",
                "--json",
            ],
        )
    )
    assert judged["command"] == "judge.run"
    assert judged["result"] == judge_report


def test_json_failures_use_structured_errors_and_exit_taxonomy(
    tmp_path: Path,
    monkeypatch,
) -> None:
    import raster_upscale.campaign.runner as campaign_module
    from raster_upscale.campaign.io import CampaignError

    runner = CliRunner()
    missing = _failure_payload(
        runner.invoke(app, ["models", "show", "does-not-exist", "--json"]),
        exit_code=2,
    )
    assert missing["error"]["code"] == "models.not-found"

    source = tmp_path / "source.png"
    Image.new("RGB", (4, 4)).save(source)
    bad_run = _failure_payload(
        runner.invoke(
            app,
            [
                "run",
                "--model",
                "does-not-exist",
                "--input",
                str(source),
                "--json",
            ],
        ),
        exit_code=2,
    )
    assert bad_run["error"]["code"] == "run.configuration"

    evaluation = tmp_path / "evaluation"
    evaluation.mkdir()
    vote = tmp_path / "vote.json"
    vote.write_text("{}", encoding="utf-8")

    def fail_summary(**_kwargs):
        raise ValueError("bad votes")

    monkeypatch.setattr(evaluation_commands, "summarize_submissions", fail_summary)
    bad_evaluation = _failure_payload(
        runner.invoke(
            app,
            [
                "evaluation",
                "summarize",
                "--evaluation",
                str(evaluation),
                "--votes",
                str(vote),
                "--json",
            ],
        ),
        exit_code=2,
    )
    assert bad_evaluation["error"]["code"] == "evaluation.configuration"

    campaign_path = tmp_path / "campaign.yaml"
    campaign_path.write_text("schema_version: 1\n", encoding="utf-8")

    def fail_campaign(*_args, **_kwargs):
        raise CampaignError("invalid campaign")

    monkeypatch.setattr(campaign_module, "run_campaign_benchmarks", fail_campaign)
    monkeypatch.setattr(
        campaign_commands, "build_campaign_plan", lambda *_args, **_kwargs: _campaign_plan()
    )
    bad_campaign = _failure_payload(
        runner.invoke(app, ["campaign", "run", str(campaign_path), "--json"]),
        exit_code=2,
    )
    assert bad_campaign["error"]["code"] == "campaign.configuration"

    session = tmp_path / "session"
    session.mkdir()
    bad_judge = _failure_payload(
        runner.invoke(
            app,
            [
                "judge",
                "run",
                "--session",
                str(session),
                "--no-scoreboard",
                "--no-matrix-slice",
                "--no-summary",
                "--json",
            ],
        ),
        exit_code=2,
    )
    assert bad_judge["error"]["code"] == "judge.selection"


def test_partial_machine_results_exit_one_without_failed_envelope(
    tmp_path: Path,
    monkeypatch,
) -> None:
    import raster_upscale.campaign.judge_runner as judge_module
    import raster_upscale.campaign.runner as campaign_module

    campaign_path = tmp_path / "campaign.yaml"
    campaign_path.write_text("schema_version: 1\n", encoding="utf-8")
    monkeypatch.setattr(
        campaign_module,
        "run_campaign_benchmarks",
        lambda *_args, **_kwargs: {
            "benchmarks": {
                "broken": {
                    "ok": False,
                    "failed": 1,
                    "succeeded": 0,
                    "error": "fixture",
                }
            }
        },
    )
    monkeypatch.setattr(
        campaign_commands, "build_campaign_plan", lambda *_args, **_kwargs: _campaign_plan()
    )
    runner = CliRunner()
    campaign = _failure_payload(
        runner.invoke(
            app,
            ["campaign", "run", str(campaign_path), "--skip-judges", "--json"],
        ),
        exit_code=1,
    )
    assert campaign["status"] == "partial"
    assert campaign["error"] is None
    assert (
        load_job_journal(Path(campaign["result"]["benchmarks"]["job_journal"])).state
        is JobState.PARTIAL
    )

    session = tmp_path / "session"
    session.mkdir()
    monkeypatch.setattr(
        judge_module,
        "run_judges",
        lambda **_kwargs: {
            "all_ok": False,
            "judges": {"lpips": {"ok": False, "output_dir": None}},
        },
    )
    monkeypatch.setattr(judge_commands, "build_judge_plan", lambda **_kwargs: _judge_plan())
    judged = _failure_payload(
        runner.invoke(
            app,
            ["judge", "run", "--session", str(session), "--lpips", "--json"],
        ),
        exit_code=1,
    )
    assert judged["status"] == "partial"
    assert judged["error"] is None
