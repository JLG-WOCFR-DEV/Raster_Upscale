from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import platform
import sys
from contextlib import suppress
from pathlib import Path
from typing import Any

import typer

from raster_upscale import __version__
from raster_upscale.adapters.base import RuntimeContext
from raster_upscale.adapters.registry import AdapterRegistry
from raster_upscale.batch.delivery import resolve_delivery_spec
from raster_upscale.batch.geometry import PhysicalUnit, build_geometry_request
from raster_upscale.batch.runner import BatchRunner
from raster_upscale.batch.schema import BatchItemStatus, BatchRecord, DeliveryFormat
from raster_upscale.benchmark.runner import BenchmarkRunner
from raster_upscale.benchmark.schema import CaseBenchmarkStatus
from raster_upscale.bundles.archive import (
    BundleError,
    audit_benchmark_session,
    create_session_bundle,
    extract_session_bundle,
    verify_session_bundle,
)
from raster_upscale.bundles.schema import BundlePrivacyProfile
from raster_upscale.conflicts import (
    ConflictPolicy,
    normalize_conflict_policy,
    resolve_destination,
)
from raster_upscale.contracts.machine import (
    MachineError,
    MachineResultEnvelope,
    MachineResultStatus,
    write_machine_result,
)
from raster_upscale.corpus.degradation_matrix import (
    DEFAULT_JPEG_QUALITIES,
    DEFAULT_SCALES,
    DEFAULT_SOURCE_CASES,
    generate_degradation_matrix_corpus,
)
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.corpus.repository import CorpusError, load_corpus, validate_corpus_files
from raster_upscale.evaluation.builder import (
    EvaluationBuilder,
    EvaluationError,
    validate_evaluation_directory,
)
from raster_upscale.evaluation.summary import SubmissionError, summarize_submissions
from raster_upscale.jobs.cancellation import (
    CancellationToken,
    JobInterrupted,
    capture_sigint,
)
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.jobs.journal import JobJournal, JobJournalError, load_job_journal
from raster_upscale.jobs.schema import (
    RETRYABLE_JOB_STATES,
    JobFingerprint,
    JobJournalRecord,
    JobState,
)
from raster_upscale.manifests.repository import ManifestError, ManifestRepository
from raster_upscale.models.cache import (
    AssetState,
    ModelAssetError,
    ModelAssetStore,
    default_model_cache,
)
from raster_upscale.models.readiness import (
    inspect_model_readiness,
    inspect_model_storage,
)
from raster_upscale.planning.preflight import (
    PreflightPlan,
    build_batch_plan,
    build_benchmark_plan,
    build_campaign_judge_plan,
    build_campaign_plan,
    build_judge_plan,
    build_run_plan,
)
from raster_upscale.progress import ProgressMode, resolve_plain_progress
from raster_upscale.recipes.repository import load_recipe, resolve_recipe, save_recipe
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent
from raster_upscale.reporting.html import build_report
from raster_upscale.runs.importer import ExternalResultImporter
from raster_upscale.runs.orchestrator import RunExecutionError, RunOrchestrator
from raster_upscale.runs.schema import RunRecord
from raster_upscale.storage import write_json_atomic

app = typer.Typer(no_args_is_help=True, pretty_exceptions_show_locals=False)
models_app = typer.Typer(no_args_is_help=True)
corpus_app = typer.Typer(no_args_is_help=True)
benchmark_app = typer.Typer(no_args_is_help=True)
batch_app = typer.Typer(no_args_is_help=True)
recipe_app = typer.Typer(no_args_is_help=True)
evaluation_app = typer.Typer(no_args_is_help=True)
bundle_app = typer.Typer(no_args_is_help=True)
session_app = typer.Typer(no_args_is_help=True)
campaign_app = typer.Typer(no_args_is_help=True)
judge_app = typer.Typer(no_args_is_help=True)
export_app = typer.Typer(no_args_is_help=True)
app.add_typer(models_app, name="models")
app.add_typer(corpus_app, name="corpus")
app.add_typer(benchmark_app, name="benchmark")
app.add_typer(batch_app, name="batch")
app.add_typer(recipe_app, name="recipe")
app.add_typer(evaluation_app, name="evaluation")
app.add_typer(bundle_app, name="bundle")
app.add_typer(session_app, name="session")
app.add_typer(campaign_app, name="campaign")
app.add_typer(judge_app, name="judge")
app.add_typer(export_app, name="export")


@app.command()
def version(
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Print the Raster_Upscale version."""
    if as_json:
        _emit_machine_result("version", {"version": __version__})
        return
    typer.echo(__version__)


@app.command()
def doctor(
    as_json: bool = typer.Option(False, "--json", help="Emit machine-readable JSON."),
) -> None:
    """Inspect the local Python, accelerators, and automatic-judge readiness."""
    from raster_upscale.debug.judge_readiness import probe_judge_readiness

    result: dict[str, Any] = {
        "raster_upscale": __version__,
        "python": platform.python_version(),
        "executable": sys.executable,
        "os": platform.system(),
        "os_release": platform.release(),
        "machine": platform.machine(),
        "packages": {},
        "accelerators": {},
        "model_cache": str(default_model_cache()),
        "judges": {},
    }
    for package in (
        "Pillow",
        "numpy",
        "torch",
        "spandrel",
        "mlx",
        "mflux",
        "lpips",
        "facenet-pytorch",
        "paddleocr",
    ):
        try:
            result["packages"][package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            result["packages"][package] = None

    if importlib.util.find_spec("torch") is not None:
        import torch

        result["accelerators"]["cuda_available"] = torch.cuda.is_available()
        result["accelerators"]["cuda_device_count"] = torch.cuda.device_count()
        if torch.cuda.is_available():
            result["accelerators"]["cuda_devices"] = [
                torch.cuda.get_device_name(index) for index in range(torch.cuda.device_count())
            ]
        result["accelerators"]["mps_available"] = bool(
            hasattr(torch.backends, "mps") and torch.backends.mps.is_available()
        )
    else:
        result["accelerators"]["cuda_available"] = False
        result["accelerators"]["mps_available"] = False

    result["accelerators"]["mlx_available"] = importlib.util.find_spec("mlx") is not None
    result["judges"] = probe_judge_readiness()

    if as_json:
        typer.echo(json.dumps(result, indent=2, ensure_ascii=False))
        return

    typer.echo(f"Raster_Upscale {result['raster_upscale']}")
    typer.echo(f"Python      {result['python']} · {result['executable']}")
    typer.echo(f"Platform    {result['os']} {result['os_release']} · {result['machine']}")
    typer.echo(f"Model cache {result['model_cache']}")
    typer.echo("Packages")
    for name, value in result["packages"].items():
        typer.echo(f"  {name:<16} {value or 'not installed'}")
    typer.echo("Accelerators")
    for name, value in result["accelerators"].items():
        typer.echo(f"  {name:<20} {value}")
    judges = result["judges"]
    typer.echo(f"Automatic judges  {judges.get('ready_count')}/{judges.get('total')} ready")
    for name, info in (judges.get("judges") or {}).items():
        flag = "ready" if info.get("ready") else "missing"
        typer.echo(f"  {name:<22} {flag:<8} {info.get('detail', '')}")


@models_app.command("list")
def list_models(
    cache_dir: Path | None = typer.Option(None, "--cache-dir"),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """List built-in model slots, runtime availability, and managed assets."""
    repository = ManifestRepository()
    adapters = AdapterRegistry()
    store = ModelAssetStore(cache_dir)
    storage_totals = inspect_model_storage(store)
    runtime = RuntimeContext(device="auto", dtype="auto", run_directory=Path.cwd())
    rows: list[tuple[str, str, str, str, str]] = []
    machine_rows: list[dict[str, Any]] = []
    for model_id, manifest in sorted(repository.all().items()):
        readiness = inspect_model_readiness(
            manifest,
            store=store,
            adapter=adapters.get(manifest.adapter),
            runtime=runtime,
            storage_totals=storage_totals,
        )
        asset = store.inspect(manifest, verify_hash=False)
        if not readiness.assets:
            asset_label = "none"
        elif readiness.verified:
            asset_label = "verified"
        elif readiness.installed:
            asset_label = "installed"
        else:
            asset_label = ",".join(
                dict.fromkeys(item.state.value for item in readiness.assets if item.required)
            )
        rows.append(
            (
                model_id,
                manifest.status.value,
                manifest.runtime.framework,
                asset_label,
                (
                    "ready"
                    if readiness.runtime_ready
                    else ",".join(condition.value for condition in readiness.conditions)
                ),
            )
        )
        machine_rows.append(
            {
                "id": model_id,
                "status": manifest.status.value,
                "adapter": manifest.adapter.value,
                "model_contract": {
                    "family": manifest.model.family,
                    "domains": [domain.value for domain in manifest.model.domains],
                    "native_scales": manifest.model.native_scales,
                    "arbitrary_target_size": manifest.model.arbitrary_target_size,
                    "channels": manifest.model.channels.model_dump(mode="json"),
                    "tiling": manifest.model.tiling.model_dump(mode="json"),
                    "controls": sorted(manifest.model.controls),
                },
                "runtime_contract": manifest.runtime.model_dump(mode="json"),
                "asset_state": asset.state.value,
                "asset_path": str(asset.path) if asset.path else None,
                "runtime_available": readiness.runtime_available,
                "runtime_detail": readiness.runtime_detail,
                "readiness": readiness.model_dump(mode="json"),
            }
        )

    if as_json:
        _emit_machine_result(
            "models.list",
            {"models": machine_rows, "count": len(machine_rows), "cache": str(store.root)},
        )
        return

    header = ("MODEL", "STATUS", "FRAMEWORK", "ASSET", "RUNTIME")
    widths = [max(len(row[index]) for row in rows + [header]) for index in range(len(header))]
    typer.echo("  ".join(value.ljust(widths[index]) for index, value in enumerate(header)))
    typer.echo("  ".join("-" * width for width in widths))
    for row in rows:
        typer.echo("  ".join(value.ljust(widths[index]) for index, value in enumerate(row)))


@models_app.command("validate")
def validate_models() -> None:
    """Validate every built-in model manifest."""
    try:
        manifests = ManifestRepository().all(refresh=True)
    except ManifestError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Validated {len(manifests)} model manifests.")


@models_app.command("show")
def show_model(
    model_id: str = typer.Argument(..., help="Manifest model id."),
    cache_dir: Path | None = typer.Option(None, "--cache-dir"),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Print a model manifest as JSON."""
    try:
        manifest = ManifestRepository().get(model_id)
    except ManifestError as exc:
        _exit_with_error(
            as_json=as_json,
            command="models.show",
            code="models.not-found",
            message=str(exc),
            exit_code=2,
        )
    manifest_payload = manifest.model_dump(mode="json")
    if as_json:
        readiness = inspect_model_readiness(
            manifest,
            store=ModelAssetStore(cache_dir),
            adapter=AdapterRegistry().get(manifest.adapter),
            runtime=RuntimeContext(
                device="auto",
                dtype="auto",
                run_directory=Path.cwd(),
            ),
        )
        _emit_machine_result(
            "models.show",
            {
                "model": manifest_payload,
                "readiness": readiness.model_dump(mode="json"),
            },
        )
        return
    typer.echo(json.dumps(manifest_payload, indent=2, ensure_ascii=False))


@models_app.command("fetch")
def fetch_model(
    model_id: str = typer.Argument(..., help="Manifest model id."),
    accept_license: str | None = typer.Option(
        None,
        "--accept-license",
        help="Exact checkpoint licence identifier from the manifest.",
    ),
    cache_dir: Path | None = typer.Option(None, "--cache-dir"),
    force: bool = typer.Option(False, "--force"),
    resume: bool = typer.Option(
        True,
        "--resume/--restart",
        help="Resume a matching partial download or restart it from byte zero.",
    ),
) -> None:
    """Download one pinned checkpoint and verify its SHA-256 before installation."""
    try:
        manifest = ManifestRepository().get(model_id)
        store = ModelAssetStore(cache_dir)
        typer.echo(f"Source:  {manifest.checkpoint.source if manifest.checkpoint else 'unmanaged'}")
        typer.echo(f"Cache:   {store.root}")
        path = store.fetch(
            manifest,
            accepted_license=accept_license,
            force=force,
            resume=resume,
        )
        status = store.inspect(manifest)
    except (ManifestError, ModelAssetError) as exc:
        typer.echo(f"Model fetch failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Installed: {path}")
    typer.echo(f"SHA-256:  {status.actual_sha256}")


@models_app.command("install")
def install_model(
    model_id: str = typer.Argument(..., help="Manifest model id."),
    file: Path = typer.Option(
        ...,
        "--file",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Checkpoint already downloaded by the user.",
    ),
    accept_license: str | None = typer.Option(None, "--accept-license"),
    cache_dir: Path | None = typer.Option(None, "--cache-dir"),
    force: bool = typer.Option(False, "--force"),
) -> None:
    """Install a local checkpoint only after size and SHA-256 verification."""
    try:
        manifest = ManifestRepository().get(model_id)
        store = ModelAssetStore(cache_dir)
        path = store.install(
            manifest,
            file,
            accepted_license=accept_license,
            force=force,
        )
        status = store.inspect(manifest)
    except (ManifestError, ModelAssetError) as exc:
        typer.echo(f"Model installation failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Installed: {path}")
    typer.echo(f"SHA-256:  {status.actual_sha256}")


@models_app.command("install-asset")
def install_model_asset(
    model_id: str = typer.Argument(..., help="Manifest model id."),
    asset_id: str = typer.Argument(..., help="Declared model asset id."),
    file: Path = typer.Option(
        ...,
        "--file",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
    ),
    accept_license: str | None = typer.Option(None, "--accept-license"),
    cache_dir: Path | None = typer.Option(None, "--cache-dir"),
    force: bool = typer.Option(False, "--force"),
) -> None:
    """Install one declared multi-asset file after integrity verification."""
    try:
        manifest = ManifestRepository().get(model_id)
        store = ModelAssetStore(cache_dir)
        path = store.install_asset(
            manifest,
            asset_id,
            file,
            accepted_license=accept_license,
            force=force,
        )
        status = store.inspect_asset(manifest, asset_id)
    except (ManifestError, ModelAssetError) as exc:
        typer.echo(f"Model asset installation failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Installed: {path}")
    typer.echo(f"SHA-256:  {status.actual_sha256}")


@models_app.command("verify")
def verify_model(
    model_id: str = typer.Argument(..., help="Manifest model id."),
    cache_dir: Path | None = typer.Option(None, "--cache-dir"),
) -> None:
    """Verify the installed checkpoint size and SHA-256."""
    try:
        manifest = ManifestRepository().get(model_id)
        store = ModelAssetStore(cache_dir)
        statuses = store.verify_assets(manifest) if manifest.assets else [store.verify(manifest)]
    except (ManifestError, ModelAssetError) as exc:
        typer.echo(f"Model verification failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    for status in statuses:
        typer.echo(f"State:    {status.state.value}")
        typer.echo(f"Path:     {status.path or 'unmanaged'}")
        typer.echo(f"Expected: {status.expected_sha256 or 'not pinned'}")
        typer.echo(f"Actual:   {status.actual_sha256 or 'not available'}")
        if status.reason:
            typer.echo(f"Reason:   {status.reason}", err=True)
    if not statuses or any(status.state is not AssetState.VALID for status in statuses):
        raise typer.Exit(1)


@models_app.command("path")
def model_path(
    model_id: str = typer.Argument(..., help="Manifest model id."),
    cache_dir: Path | None = typer.Option(None, "--cache-dir"),
) -> None:
    """Print the verified path of an installed managed checkpoint."""
    try:
        manifest = ManifestRepository().get(model_id)
        store = ModelAssetStore(cache_dir)
        path = (
            store.require_asset_directory(manifest) if manifest.assets else store.require(manifest)
        )
    except (ManifestError, ModelAssetError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    typer.echo(str(path))


@models_app.command("remove")
def remove_model(
    model_id: str = typer.Argument(..., help="Manifest model id."),
    cache_dir: Path | None = typer.Option(None, "--cache-dir"),
    yes: bool = typer.Option(False, "--yes", help="Confirm checkpoint deletion."),
) -> None:
    """Delete a managed checkpoint and its local receipt."""
    if not yes:
        typer.echo("Refusing to delete without --yes.", err=True)
        raise typer.Exit(2)
    try:
        manifest = ManifestRepository().get(model_id)
        store = ModelAssetStore(cache_dir)
        path = store.root / manifest.id
        removed = store.remove(manifest)
    except (ManifestError, ModelAssetError) as exc:
        typer.echo(f"Model removal failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Removed: {path}" if removed else f"Already absent: {path}")


@app.command("run")
def run_model(
    model: str = typer.Option(..., "--model", "-m", help="Model manifest id."),
    input_path: Path = typer.Option(
        ..., "--input", "-i", exists=True, file_okay=True, dir_okay=False, readable=True
    ),
    output_root: Path = typer.Option(Path("runs"), "--output-root", "-o"),
    scale: float | None = typer.Option(None, "--scale", min=0.01),
    target_width: int | None = typer.Option(None, "--target-width", min=1),
    target_height: int | None = typer.Option(None, "--target-height", min=1),
    reference: Path | None = typer.Option(
        None,
        "--reference",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Optional target-resolution ground truth image.",
    ),
    device: str = typer.Option("auto", "--device"),
    dtype: str = typer.Option("auto", "--dtype"),
    seed: int | None = typer.Option(42, "--seed"),
    model_path: Path | None = typer.Option(None, "--model-path", exists=True, dir_okay=False),
    param: list[str] | None = typer.Option(
        None,
        "--param",
        help="Repeatable model parameter in key=value form. JSON values are accepted.",
    ),
    report: bool = typer.Option(True, "--report/--no-report"),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate and hash without mutation."),
    progress_mode: ProgressMode = typer.Option(
        ProgressMode.AUTO,
        "--progress",
        case_sensitive=False,
        help="Progress display: auto, plain, or off.",
    ),
) -> None:
    """Execute one reproducible model run."""
    if scale is None and target_width is None and target_height is None:
        scale = 4.0
    try:
        parameters = _parse_parameters(param or [])
        plan = build_run_plan(
            model_id=model,
            source_path=input_path,
            output_root=output_root,
            scale=scale,
            target_width=target_width,
            target_height=target_height,
            device=device,
            dtype=dtype,
            seed=seed,
            parameters=parameters,
            model_path=model_path,
            reference_path=reference,
        )
        if _handle_preflight(plan, as_json=as_json, dry_run=dry_run):
            return
        progress = resolve_plain_progress(
            progress_mode,
            stream=sys.stderr,
            machine_result=as_json,
        )
        cancellation = CancellationToken()
        with capture_sigint(cancellation):
            record, run_directory = RunOrchestrator().run(
                model_id=model,
                source_path=input_path,
                output_root=output_root,
                scale=scale,
                target_width=target_width,
                target_height=target_height,
                device=device,
                dtype=dtype,
                seed=seed,
                parameters=parameters,
                model_path=model_path,
                reference_path=reference,
                context={"preflight_plan_hash": plan.plan_hash},
                generate_report=report,
                job_fingerprint=build_job_fingerprint(plan),
                progress=progress,
                cancellation=cancellation,
            )
    except JobInterrupted as exc:
        _exit_interrupted(as_json=as_json, command="run", interruption=exc)
    except (ManifestError, ValueError) as exc:
        _exit_with_error(
            as_json=as_json,
            command="run",
            code="run.configuration",
            message=str(exc),
            exit_code=2,
        )
    except RunExecutionError as exc:
        _exit_with_error(
            as_json=as_json,
            command="run",
            code="run.execution",
            message=str(exc),
            details={"run_directory": str(exc.run_directory)},
            exit_code=1,
        )

    output_path = run_directory / record.artifacts["output"]
    if as_json:
        result: dict[str, Any] = {
            "run_id": record.run_id,
            "run_directory": str(run_directory),
            "status": record.status.value,
            "output": str(output_path),
            "report": (
                str(run_directory / record.artifacts["report"])
                if "report" in record.artifacts
                else None
            ),
            "quality_metrics": record.quality_metrics,
            "schema_version": record.schema_version,
            "plan_hash": plan.plan_hash,
            "job_journal": str(run_directory / "job.json"),
            "reproducibility_status": record.reproducibility_status,
            "runtime": record.runtime.model_dump(mode="json"),
        }
        _emit_machine_result("run", result)
        return
    typer.echo(f"Run:    {record.run_id}")
    typer.echo(f"Plan:   {plan.plan_hash}")
    typer.echo(f"Output: {output_path}")
    typer.echo(f"Provenance: {record.reproducibility_status}")
    if record.runtime.resolved is not None:
        resolved_runtime = record.runtime.resolved
        typer.echo(
            "Runtime: "
            f"{resolved_runtime.framework} / {resolved_runtime.provider} / "
            f"{resolved_runtime.device} / {resolved_runtime.dtype}"
        )
    else:
        typer.echo("Runtime: unverified")
    if record.quality_metrics:
        typer.echo(
            "Metrics: "
            + ", ".join(f"{key}={value}" for key, value in record.quality_metrics.items())
        )
    if "report" in record.artifacts:
        typer.echo(f"Report: {run_directory / record.artifacts['report']}")


@app.command("import-session")
def import_session_cmd(
    corpus_manifest: Path = typer.Option(
        ...,
        "--corpus",
        exists=True,
        file_okay=True,
        dir_okay=False,
        help="Corpus manifest used to produce the external outputs",
    ),
    results_dir: Path = typer.Option(
        ...,
        "--results",
        exists=True,
        file_okay=False,
        dir_okay=True,
        help="Directory of upscaled images named {case_id}.png",
    ),
    label: str = typer.Option(..., "--label", help="e.g. 'Topaz Photo AI · Standard'"),
    output_root: Path = typer.Option(
        Path("benchmarks/external-imports"),
        "--output-root",
        "-o",
    ),
    application: str | None = typer.Option(None, "--application"),
    application_version: str | None = typer.Option(None, "--application-version"),
    model_name: str | None = typer.Option(None, "--model-name"),
    case: list[str] | None = typer.Option(None, "--case", help="Restrict to case ids"),
    require_all: bool = typer.Option(
        False, "--require-all", help="Fail if any case is missing an output"
    ),
    param: list[str] | None = typer.Option(None, "--param"),
) -> None:
    """Import a folder of commercial upscaler outputs as one benchmark session."""
    from raster_upscale.benchmark.import_session import import_external_session

    try:
        session, session_dir = import_external_session(
            corpus_manifest=corpus_manifest,
            results_dir=results_dir,
            output_root=output_root,
            label=label,
            application=application,
            application_version=application_version,
            model_name=model_name,
            case_ids=case or None,
            parameters=_parse_parameters(param or []),
            require_all=require_all,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        typer.echo(f"Import session failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    ok = sum(1 for r in session.results if r.status is CaseBenchmarkStatus.SUCCEEDED)
    fail = len(session.results) - ok
    typer.echo(f"Session:   {session.session_id}")
    typer.echo(f"Directory: {session_dir}")
    typer.echo(f"Succeeded: {ok}")
    typer.echo(f"Failed:    {fail}")
    typer.echo(f"Model id:  {session.model_id}")
    typer.echo("Next: raster-upscale judge run --session THIS --session LAB_SESSION --lpips --ocr")


@export_app.command("commercial-challenge")
def export_commercial_challenge_cmd(
    corpus: Path = typer.Option(
        Path("corpus/smoke-v0.2/corpus.json"),
        "--corpus",
        exists=True,
        file_okay=True,
        dir_okay=False,
    ),
    output: Path = typer.Option(
        Path("exports/commercial-challenge"),
        "--output",
        "-o",
    ),
    case: list[str] | None = typer.Option(
        None,
        "--case",
        help="Case ids (default: a compact photo+text+portrait set if present)",
    ),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
) -> None:
    """Export corpus inputs for Topaz/Adobe/Upscayl; re-import with import-session."""
    from raster_upscale.benchmark.import_session import export_commercial_challenge
    from raster_upscale.corpus.repository import load_corpus

    case_ids = case
    if not case_ids:
        corpus_obj = load_corpus(corpus)
        preferred = [
            "clean-photo-01",
            "phone-jpeg-01",
            "portrait-01",
            "text-ui-document-01",
            "text-ui-document-02",
            "illustration-01",
            "archive-grain-01",
            "oversharpened-01",
        ]
        available = {c.id for c in corpus_obj.cases}
        case_ids = [c for c in preferred if c in available]
        if not case_ids:
            case_ids = [c.id for c in corpus_obj.cases[:8]]
    try:
        resolution = _resolve_cli_conflict(output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            typer.echo(f"Skipped existing challenge: {resolution.destination}")
            return
        path = export_commercial_challenge(
            corpus_manifest=corpus,
            output_directory=resolution.destination,
            case_ids=case_ids,
            overwrite=resolution.overwrites,
        )
    except (OSError, ValueError) as exc:
        typer.echo(f"Challenge export failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Challenge: {path}")
    typer.echo(f"Inputs:    {path / 'inputs'}")
    typer.echo(f"Outputs →  {path / 'outputs'}  (save {{case_id}}.png here)")
    typer.echo(
        "Then:      raster-upscale import-session --corpus … --results …/outputs --label 'Topaz…'"
    )


@app.command("import-result")
def import_result(
    input_path: Path = typer.Option(
        ..., "--input", "-i", exists=True, file_okay=True, dir_okay=False, readable=True
    ),
    result_path: Path = typer.Option(
        ..., "--result", exists=True, file_okay=True, dir_okay=False, readable=True
    ),
    label: str = typer.Option(..., "--label", help="Display label for the external result."),
    output_root: Path = typer.Option(Path("runs"), "--output-root", "-o"),
    reference: Path | None = typer.Option(
        None,
        "--reference",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
    ),
    application: str | None = typer.Option(None, "--application"),
    application_version: str | None = typer.Option(None, "--application-version"),
    model_name: str | None = typer.Option(None, "--model-name"),
    param: list[str] | None = typer.Option(None, "--param"),
) -> None:
    """Import an output created by Topaz or another external application."""
    try:
        parameters = _parse_parameters(param or [])
        record, run_directory = ExternalResultImporter().import_result(
            source_path=input_path,
            result_path=result_path,
            output_root=output_root,
            label=label,
            reference_path=reference,
            application=application,
            application_version=application_version,
            model_name=model_name,
            parameters=parameters,
        )
    except (OSError, ValueError) as exc:
        typer.echo(f"Import failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Imported run: {record.run_id}")
    typer.echo(f"Report:       {run_directory / record.artifacts['report']}")


@corpus_app.command("generate-smoke")
def generate_smoke(
    output: Path = typer.Option(Path("corpus/smoke-v0.2"), "--output", "-o"),
    seed: int = typer.Option(20260802, "--seed"),
    cases_per_family: int = typer.Option(4, "--cases-per-family", min=1),
    technical: bool = typer.Option(True, "--technical/--no-technical"),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
) -> None:
    """Generate the deterministic synthetic smoke corpus."""
    try:
        resolution = _resolve_cli_conflict(output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            typer.echo(f"Skipped existing corpus: {resolution.destination}")
            return
        manifest, manifest_path = generate_smoke_corpus(
            resolution.destination,
            seed=seed,
            cases_per_family=cases_per_family,
            include_technical=technical,
            overwrite=resolution.overwrites,
        )
    except (OSError, ValueError) as exc:
        typer.echo(f"Corpus generation failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Corpus: {manifest.id}")
    typer.echo(f"Cases:  {len(manifest.cases)}")
    typer.echo(f"Manifest: {manifest_path}")
    typer.echo(f"Gallery:  {manifest_path.parent / 'index.html'}")


@corpus_app.command("import-funsd")
def import_funsd(
    output: Path = typer.Option(Path("corpus/scanned-forms-v1"), "--output", "-o"),
    cache: Path = typer.Option(
        Path(".cache/external-datasets"),
        "--cache",
        help="FUNSD zip / extract cache",
    ),
    funsd_root: Path | None = typer.Option(
        None, "--funsd-root", help="Existing FUNSD extract (skip download)"
    ),
    limit: int = typer.Option(12, "--limit", min=1, help="Number of FUNSD pages"),
    scale: list[int] | None = typer.Option(None, "--scale", help="Repeatable; default 2 4"),
    jpeg: list[int] | None = typer.Option(None, "--jpeg", help="Repeatable; default 50"),
    seed: int = typer.Option(20260805, "--seed"),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
    download: bool = typer.Option(True, "--download/--no-download"),
) -> None:
    """Import FUNSD scanned forms into a lab corpus (research / non-commercial)."""
    from raster_upscale.bundles.archive import extract_untrusted_zip
    from raster_upscale.corpus.scanned_forms import (
        FUNSD_DEFAULT_URL,
        generate_scanned_forms_corpus,
    )

    try:
        resolution = _resolve_cli_conflict(output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            typer.echo(f"Skipped existing corpus: {resolution.destination}")
            return
        root = funsd_root
        if root is None:
            cache = cache.resolve()
            cache.mkdir(parents=True, exist_ok=True)
            zip_path = cache / "funsd.zip"
            extract_root = cache / "funsd"
            if download and not zip_path.is_file():
                import urllib.request

                typer.echo(f"Downloading FUNSD from {FUNSD_DEFAULT_URL}")
                urllib.request.urlretrieve(FUNSD_DEFAULT_URL, zip_path)  # noqa: S310
            if not extract_root.exists() or not any(extract_root.rglob("*.png")):
                if not zip_path.is_file():
                    typer.echo(f"Missing {zip_path}; use --download", err=True)
                    raise typer.Exit(2)
                if extract_root.exists():
                    import shutil

                    shutil.rmtree(extract_root)
                extract_untrusted_zip(zip_path, extract_root)
            root = extract_root
        manifest, manifest_path, provenance = generate_scanned_forms_corpus(
            resolution.destination,
            funsd_root=root,
            limit=limit,
            scales=tuple(scale) if scale else (2, 4),
            jpeg_qualities=tuple(jpeg) if jpeg else (50,),
            seed=seed,
            overwrite=resolution.overwrites,
        )
    except (OSError, ValueError, FileNotFoundError) as exc:
        typer.echo(f"FUNSD import failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Corpus:     {manifest.id}")
    typer.echo(f"Cases:      {len(manifest.cases)}")
    typer.echo(f"Pages:      {provenance['pages_selected']}")
    typer.echo(f"Manifest:   {manifest_path}")
    typer.echo(f"Provenance: {manifest_path.parent / 'PROVENANCE.json'}")
    typer.echo("Licence: research/educational/non-commercial — see LICENSE_NOTE.txt")


@corpus_app.command("import-xfund-fr")
def import_xfund_fr(
    output: Path = typer.Option(Path("corpus/scanned-forms-fr-v1"), "--output", "-o"),
    images_dir: Path = typer.Option(
        Path(".cache/external-datasets/xfund-fr/val"),
        "--images-dir",
        help="Directory of fr_val_*.jpg",
    ),
    annotations: Path = typer.Option(
        Path(".cache/external-datasets/xfund-fr.val.json"),
        "--annotations",
        help="XFUND fr.val.json",
    ),
    limit: int = typer.Option(8, "--limit", min=1),
    scale: list[int] | None = typer.Option(None, "--scale"),
    jpeg: list[int] | None = typer.Option(None, "--jpeg"),
    seed: int = typer.Option(20260805, "--seed"),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
) -> None:
    """Import XFUND French validation forms into a lab corpus (research)."""
    from raster_upscale.corpus.xfund_forms import generate_xfund_fr_corpus

    try:
        resolution = _resolve_cli_conflict(output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            typer.echo(f"Skipped existing corpus: {resolution.destination}")
            return
        manifest, manifest_path, provenance = generate_xfund_fr_corpus(
            resolution.destination,
            images_dir=images_dir,
            annotations_json=annotations,
            limit=limit,
            scales=tuple(scale) if scale else (2, 4),
            jpeg_qualities=tuple(jpeg) if jpeg else (50,),
            seed=seed,
            overwrite=resolution.overwrites,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        typer.echo(f"XFUND-FR import failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Corpus:     {manifest.id}")
    typer.echo(f"Cases:      {len(manifest.cases)}")
    typer.echo(f"Pages:      {provenance['pages_selected']}")
    typer.echo(f"Manifest:   {manifest_path}")
    typer.echo(f"Provenance: {manifest_path.parent / 'PROVENANCE.json'}")


@corpus_app.command("generate-degradation-matrix")
def generate_degradation_matrix(
    output: Path = typer.Option(
        Path("corpus/degradation-matrix-v1"),
        "--output",
        "-o",
    ),
    source_corpus: Path = typer.Option(
        Path("corpus/smoke-v0.2/corpus.json"),
        "--source-corpus",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
    ),
    case: list[str] | None = typer.Option(
        None,
        "--case",
        help="Source case id from the smoke corpus (repeatable). Default: 4 text + 2 portrait.",
    ),
    scale: list[int] | None = typer.Option(
        None, "--scale", help="Downsample factor (repeatable). Default: 2 4."
    ),
    jpeg: list[int] | None = typer.Option(
        None, "--jpeg", help="JPEG quality (repeatable). Default: 30 50 70."
    ),
    seed: int = typer.Option(20260804, "--seed"),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
) -> None:
    """Generate a controlled scale × JPEG degradation matrix corpus."""
    try:
        resolution = _resolve_cli_conflict(output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            typer.echo(f"Skipped existing corpus: {resolution.destination}")
            return
        manifest, manifest_path = generate_degradation_matrix_corpus(
            resolution.destination,
            source_corpus=source_corpus,
            source_case_ids=tuple(case) if case else DEFAULT_SOURCE_CASES,
            scales=tuple(scale) if scale else DEFAULT_SCALES,
            jpeg_qualities=tuple(jpeg) if jpeg else DEFAULT_JPEG_QUALITIES,
            seed=seed,
            overwrite=resolution.overwrites,
        )
    except (OSError, ValueError, CorpusError) as exc:
        typer.echo(f"Degradation matrix generation failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Corpus:   {manifest.id}")
    typer.echo(f"Cases:    {len(manifest.cases)}")
    typer.echo(f"Families: {', '.join(manifest.families)}")
    typer.echo(f"Manifest: {manifest_path}")


@corpus_app.command("validate")
def validate_corpus(
    manifest_path: Path = typer.Argument(
        ..., exists=True, file_okay=True, dir_okay=False, readable=True
    ),
) -> None:
    """Validate corpus schema, file hashes, dimensions and ROIs."""
    try:
        manifest = load_corpus(manifest_path)
        errors = validate_corpus_files(manifest_path.resolve(), manifest)
    except (CorpusError, OSError) as exc:
        typer.echo(f"Corpus validation failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    if errors:
        for error in errors:
            typer.echo(f"- {error}", err=True)
        raise typer.Exit(1)
    typer.echo(f"Validated {len(manifest.cases)} cases in '{manifest.id}'.")


@recipe_app.command("export")
def export_recipe(
    model: str = typer.Option(..., "--model", "-m"),
    intent: UpscaleIntent = typer.Option(
        UpscaleIntent.RESTORE,
        "--intent",
        case_sensitive=False,
    ),
    domain: RecipeDomain = typer.Option(
        RecipeDomain.PHOTO,
        "--domain",
        case_sensitive=False,
    ),
    param: list[str] | None = typer.Option(None, "--param"),
    output: Path = typer.Option(..., "--output", "-o"),
    on_conflict: ConflictPolicy = typer.Option(
        ConflictPolicy.FAIL,
        "--on-conflict",
        case_sensitive=False,
    ),
    dry_run: bool = typer.Option(False, "--dry-run"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Export an explicit, unhashed-by-path processing recipe."""
    try:
        recipe = resolve_recipe(
            model_id=model,
            intent=intent,
            domain=domain,
            parameters=_parse_parameters(param or []),
        )
        resolution = resolve_destination(output, policy=on_conflict)
        destination = resolution.destination.expanduser().resolve()
        if not dry_run and not resolution.skipped:
            save_recipe(destination, recipe)
    except (ManifestError, OSError, ValueError) as exc:
        _exit_with_error(
            as_json=as_json,
            command="recipe.export",
            code="recipe.configuration",
            message=str(exc),
            exit_code=2,
        )
    result = {
        "dry_run": dry_run,
        "skipped": resolution.skipped,
        "path": str(destination),
        "recipe": recipe.model_dump(mode="json"),
    }
    if as_json:
        _emit_machine_result("recipe.export", result)
    else:
        typer.echo(f"Recipe: {recipe.recipe_id}")
        typer.echo(f"Hash:   {recipe.recipe_hash}")
        typer.echo(f"Path:   {destination}")
        if dry_run:
            typer.echo("Dry-run: no file written")
        elif resolution.skipped:
            typer.echo("Skipped: destination already exists")


@recipe_app.command("validate")
def validate_recipe(
    recipe_path: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
    ),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Validate the recipe schema, digest, model manifest, domain and parameters."""
    try:
        recipe = load_recipe(recipe_path)
        resolved = resolve_recipe(
            model_id=recipe.model_id,
            intent=recipe.intent,
            domain=recipe.domain,
            parameters=recipe.parameters,
        )
        if resolved != recipe:
            raise ValueError("recipe differs from the canonical local resolver")
    except (ManifestError, OSError, ValueError) as exc:
        _exit_with_error(
            as_json=as_json,
            command="recipe.validate",
            code="recipe.invalid",
            message=str(exc),
            exit_code=2,
        )
    result = {
        "path": str(recipe_path.expanduser().resolve()),
        "recipe_id": recipe.recipe_id,
        "recipe_hash": recipe.recipe_hash,
        "intent": recipe.intent.value,
        "domain": recipe.domain.value,
        "model_id": recipe.model_id,
        "qualification_status": recipe.qualification_status,
        "recommendation_status": recipe.recommendation_status,
    }
    if as_json:
        _emit_machine_result("recipe.validate", result)
    else:
        typer.echo(f"Validated recipe {recipe.recipe_id} ({recipe.recipe_hash}).")


@batch_app.command("run")
def run_batch(
    input_specifications: list[str] = typer.Argument(
        ...,
        metavar="INPUT...",
        help="Image files, directories, or glob patterns.",
    ),
    model: str | None = typer.Option(None, "--model", "-m", help="Model manifest id."),
    intent: UpscaleIntent | None = typer.Option(
        None,
        "--intent",
        case_sensitive=False,
        help="faithful, restore, or creative-experimental. Default: restore.",
    ),
    domain: RecipeDomain | None = typer.Option(
        None,
        "--domain",
        case_sensitive=False,
        help="Explicit content domain. Default: photo.",
    ),
    recipe_path: Path | None = typer.Option(
        None,
        "--recipe",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Import an exact versioned processing recipe.",
    ),
    output_root: Path = typer.Option(
        Path("batch-runs"),
        "--output-root",
        help="Canonical evidence store containing batch.json and run records.",
    ),
    output_directory: Path = typer.Option(
        Path("outputs"),
        "--output-dir",
        help="Explicit destination for derived delivery files.",
    ),
    scale: float | None = typer.Option(None, "--scale", min=0.01),
    width: int | None = typer.Option(None, "--width", min=1),
    height: int | None = typer.Option(None, "--height", min=1),
    long_edge: int | None = typer.Option(None, "--long-edge", min=1),
    megapixels: float | None = typer.Option(None, "--megapixels", min=0.000001),
    physical_width: float | None = typer.Option(None, "--physical-width", min=0.000001),
    physical_height: float | None = typer.Option(None, "--physical-height", min=0.000001),
    physical_unit: PhysicalUnit | None = typer.Option(
        None,
        "--physical-unit",
        case_sensitive=False,
        help="Physical unit: in, cm, or mm. Default for physical sizing: cm.",
    ),
    ppi: float | None = typer.Option(None, "--ppi", min=0.000001),
    restore_1x: bool = typer.Option(
        False,
        "--restore-1x",
        help="Run restoration at the source pixel dimensions without upscaling.",
    ),
    device: str = typer.Option("auto", "--device"),
    dtype: str = typer.Option("auto", "--dtype"),
    seed: int | None = typer.Option(42, "--seed"),
    model_path: Path | None = typer.Option(None, "--model-path", exists=True, dir_okay=False),
    param: list[str] | None = typer.Option(None, "--param"),
    preserve_tree: bool = typer.Option(
        False,
        "--preserve-tree/--flatten",
        help="Preserve paths relative to each input directory or glob root.",
    ),
    name_suffix: str = typer.Option(
        "-upscaled",
        "--name-suffix",
        help="Suffix inserted before the delivery format extension.",
    ),
    output_format: DeliveryFormat = typer.Option(
        DeliveryFormat.PNG,
        "--output-format",
        case_sensitive=False,
        help="Derived delivery format: png, jpeg, webp, or tiff.",
    ),
    quality: int | None = typer.Option(
        None,
        "--quality",
        min=1,
        max=100,
        help="JPEG/WebP quality; defaults to 95 and is rejected for lossless formats.",
    ),
    bit_depth: int = typer.Option(
        8,
        "--bit-depth",
        help="Delivery bit depth. Only verified 8-bit delivery is currently enabled.",
    ),
    conflict_policy: ConflictPolicy = typer.Option(
        ConflictPolicy.FAIL,
        "--on-conflict",
        case_sensitive=False,
        help="Destination policy: fail, skip, rename, or overwrite.",
    ),
    continue_on_error: bool = typer.Option(
        True,
        "--continue-on-error/--fail-fast",
    ),
    resume: Path | None = typer.Option(
        None,
        "--resume",
        exists=True,
        file_okay=False,
        dir_okay=True,
        readable=True,
        help="Resume a batch evidence directory after exact fingerprint verification.",
    ),
    rerun_failed: bool = typer.Option(False, "--rerun-failed"),
    retry: int = typer.Option(0, "--retry", min=0),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Resolve and hash without mutation."),
    progress_mode: ProgressMode = typer.Option(
        ProgressMode.AUTO,
        "--progress",
        case_sensitive=False,
        help="Progress display: auto, plain, or off.",
    ),
) -> None:
    """Upscale files, directories, or globs with one bounded model session."""
    try:
        parameters = _parse_parameters(param or [])
        geometry_request = build_geometry_request(
            scale=scale,
            width=width,
            height=height,
            long_edge=long_edge,
            megapixels=megapixels,
            physical_width=physical_width,
            physical_height=physical_height,
            physical_unit=physical_unit,
            ppi=ppi,
            restore_1x=restore_1x,
        )
        if recipe_path is not None:
            recipe = load_recipe(recipe_path)
            if model is not None and model != recipe.model_id:
                raise ValueError("--model differs from the imported recipe")
            if intent is not None and intent is not recipe.intent:
                raise ValueError("--intent differs from the imported recipe")
            if domain is not None and domain is not recipe.domain:
                raise ValueError("--domain differs from the imported recipe")
            if param:
                raise ValueError("--param cannot override an imported recipe")
            model = recipe.model_id
            parameters = recipe.parameters
        else:
            if model is None:
                raise ValueError("--model is required unless --recipe is provided")
            recipe = resolve_recipe(
                model_id=model,
                intent=intent or UpscaleIntent.RESTORE,
                domain=domain or RecipeDomain.PHOTO,
                parameters=parameters,
            )
        delivery_spec = resolve_delivery_spec(
            output_format=output_format,
            quality=quality,
            bit_depth=bit_depth,
        )
        frozen_items = None
        if resume is not None:
            frozen_record = BatchRecord.model_validate_json(
                (resume / "batch.json").read_text(encoding="utf-8")
            )
            frozen_items = [
                item.input.model_dump(mode="json") for item in frozen_record.items
            ]
        plan = build_batch_plan(
            input_specifications=input_specifications,
            model_id=model,
            output_root=output_root,
            output_directory=output_directory,
            geometry_request=geometry_request,
            device=device,
            dtype=dtype,
            seed=seed,
            parameters=parameters,
            model_path=model_path,
            preserve_tree=preserve_tree,
            name_suffix=name_suffix,
            conflict_policy=conflict_policy,
            continue_on_error=continue_on_error,
            delivery_spec=delivery_spec,
            recipe=recipe,
            frozen_items=frozen_items,
        )
        fingerprint = build_job_fingerprint(plan)
        if resume is not None:
            if resume.expanduser().resolve().parent != output_root.expanduser().resolve():
                raise ValueError("resume batch parent does not match --output-root")
            _validate_resume_job(resume / "job.json", fingerprint)
        if _handle_preflight(plan, as_json=as_json, dry_run=dry_run):
            return
        progress = resolve_plain_progress(
            progress_mode,
            stream=sys.stderr,
            machine_result=as_json,
        )
        cancellation = CancellationToken()
        with capture_sigint(cancellation):
            record, batch_directory = BatchRunner().run(
                plan=plan,
                job_fingerprint=fingerprint,
                progress=progress,
                cancellation=cancellation,
                resume_batch=resume,
                rerun_failed=rerun_failed,
                retry=retry,
            )
    except JobInterrupted as exc:
        _exit_interrupted(
            as_json=as_json,
            command="batch.run",
            interruption=exc,
        )
    except (JobJournalError, ManifestError, OSError, ValueError) as exc:
        _exit_with_error(
            as_json=as_json,
            command="batch.run",
            code="batch.configuration",
            message=str(exc),
            exit_code=2,
        )
    except (RunExecutionError, RuntimeError) as exc:
        _exit_with_error(
            as_json=as_json,
            command="batch.run",
            code="batch.execution",
            message=str(exc),
            exit_code=1,
        )

    succeeded = sum(item.status is BatchItemStatus.SUCCEEDED for item in record.items)
    failed = sum(item.status is BatchItemStatus.FAILED for item in record.items)
    skipped = sum(item.status is BatchItemStatus.SKIPPED for item in record.items)
    result = {
        "batch_id": record.batch_id,
        "batch_directory": str(batch_directory),
        "job_journal": str(batch_directory / "job.json"),
        "plan_hash": plan.plan_hash,
        "succeeded": succeeded,
        "failed": failed,
        "skipped": skipped,
        "resumed": resume is not None,
        "attempts": len(load_job_journal(batch_directory / "job.json").attempts),
        "delivery_spec": record.delivery_spec.model_dump(mode="json"),
        "geometry_request": record.geometry_request.model_dump(
            mode="json",
            exclude_none=True,
        ),
        "recipe": record.model_session["recipe"],
        "outputs": [
            item.delivered_output
            for item in record.items
            if item.status is BatchItemStatus.SUCCEEDED
        ],
    }
    if as_json:
        _emit_machine_result(
            "batch.run",
            result,
            status=(MachineResultStatus.PARTIAL if failed else MachineResultStatus.SUCCEEDED),
        )
    else:
        typer.echo(f"Batch:     {record.batch_id}")
        typer.echo(f"Evidence:  {batch_directory}")
        typer.echo(f"Output:    {record.output_directory}")
        typer.echo(
            f"Delivery:  {record.delivery_spec.format.value} / "
            f"{record.delivery_spec.bit_depth}-bit"
        )
        typer.echo(
            f"Recipe:    {recipe.recipe_id} / {recipe.intent.value} / {recipe.domain.value}"
        )
        typer.echo(f"Geometry:  {record.geometry_request.mode.value}")
        typer.echo(f"Succeeded: {succeeded}")
        typer.echo(f"Failed:    {failed}")
        typer.echo(f"Skipped:   {skipped}")
    if failed:
        raise typer.Exit(1)


@benchmark_app.command("run")
def run_benchmark(
    corpus_manifest: Path = typer.Option(
        ...,
        "--corpus",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
    ),
    model: str = typer.Option(..., "--model", "-m"),
    output_root: Path = typer.Option(Path("benchmarks"), "--output-root", "-o"),
    device: str = typer.Option("auto", "--device"),
    dtype: str = typer.Option("auto", "--dtype"),
    seed: int | None = typer.Option(42, "--seed"),
    model_path: Path | None = typer.Option(None, "--model-path", exists=True, dir_okay=False),
    family: list[str] | None = typer.Option(
        None, "--family", help="Repeatable family filter. Defaults to every family."
    ),
    case: list[str] | None = typer.Option(
        None, "--case", help="Repeatable exact corpus case id filter."
    ),
    limit: int | None = typer.Option(None, "--limit", min=1),
    param: list[str] | None = typer.Option(None, "--param"),
    continue_on_error: bool = typer.Option(True, "--continue-on-error/--fail-fast"),
    resume: Path | None = typer.Option(
        None,
        "--resume",
        exists=True,
        file_okay=False,
        dir_okay=True,
        readable=True,
        help="Resume this benchmark session after exact fingerprint verification.",
    ),
    rerun_failed: bool = typer.Option(
        False,
        "--rerun-failed",
        help="On resume, run failed cases again instead of retaining their result.",
    ),
    retry: int = typer.Option(
        0,
        "--retry",
        min=0,
        help="Retry failed benchmark cases up to N additional job attempts.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate and hash without mutation."),
    progress_mode: ProgressMode = typer.Option(
        ProgressMode.AUTO,
        "--progress",
        case_sensitive=False,
        help="Progress display: auto, plain, or off.",
    ),
    require_qualified: bool = typer.Option(
        False,
        "--require-qualified",
        help="Fail after model load unless resolved provenance is reproducibility-qualified.",
    ),
) -> None:
    """Run one model over a validated corpus and create an aggregate report."""
    try:
        parameters = _parse_parameters(param or [])
        plan = build_benchmark_plan(
            corpus_manifest=corpus_manifest,
            model_id=model,
            output_root=output_root,
            device=device,
            dtype=dtype,
            seed=seed,
            parameters=parameters,
            model_path=model_path,
            families=family or None,
            case_ids=case or None,
            limit=limit,
            continue_on_error=continue_on_error,
            require_qualified=require_qualified,
        )
        fingerprint = build_job_fingerprint(plan)
        if resume is not None:
            if resume.expanduser().resolve().parent != output_root.expanduser().resolve():
                raise ValueError("resume session parent does not match the benchmark output root")
            _validate_resume_job(resume / "job.json", fingerprint)
        if _handle_preflight(plan, as_json=as_json, dry_run=dry_run):
            return
        progress = resolve_plain_progress(
            progress_mode,
            stream=sys.stderr,
            machine_result=as_json,
        )
        cancellation = CancellationToken()
        with capture_sigint(cancellation):
            session, session_directory = BenchmarkRunner().run(
                corpus_manifest=corpus_manifest,
                model_id=model,
                output_root=output_root,
                device=device,
                dtype=dtype,
                seed=seed,
                parameters=parameters,
                model_path=model_path,
                families=family or None,
                case_ids=case or None,
                limit=limit,
                continue_on_error=continue_on_error,
                preflight_plan_hash=plan.plan_hash,
                require_qualified=require_qualified,
                job_fingerprint=fingerprint,
                progress=progress,
                cancellation=cancellation,
                resume_session=resume,
                rerun_failed=rerun_failed,
                retry=retry,
            )
    except JobInterrupted as exc:
        _exit_interrupted(
            as_json=as_json,
            command="benchmark.run",
            interruption=exc,
        )
    except (CorpusError, JobJournalError, ManifestError, OSError, ValueError) as exc:
        _exit_with_error(
            as_json=as_json,
            command="benchmark.run",
            code="benchmark.configuration",
            message=str(exc),
            exit_code=2,
        )
    except RunExecutionError as exc:
        _exit_with_error(
            as_json=as_json,
            command="benchmark.run",
            code="benchmark.execution",
            message=str(exc),
            details={"run_directory": str(exc.run_directory)},
            exit_code=1,
        )

    succeeded = sum(result.status is CaseBenchmarkStatus.SUCCEEDED for result in session.results)
    failed = len(session.results) - succeeded
    if as_json:
        _emit_machine_result(
            "benchmark.run",
            {
                "session_id": session.session_id,
                "session_directory": str(session_directory),
                "succeeded": succeeded,
                "failed": failed,
                "status": "partial" if failed else "succeeded",
                "artifacts": {
                    name: str(session_directory / relative)
                    for name, relative in session.artifacts.items()
                },
                "schema_version": session.schema_version,
                "plan_hash": plan.plan_hash,
                "job_journal": str(session_directory / "job.json"),
                "reproducibility_status": session.reproducibility_status,
                "runtime": session.runtime.model_dump(mode="json"),
                "resumed": resume is not None,
                "attempts": len(load_job_journal(session_directory / "job.json").attempts),
            },
            status=(MachineResultStatus.PARTIAL if failed else MachineResultStatus.SUCCEEDED),
        )
        return
    typer.echo(f"Session:   {session.session_id}")
    typer.echo(f"Plan:      {plan.plan_hash}")
    typer.echo(f"Resumed:   {'yes' if resume is not None else 'no'}")
    typer.echo(f"Succeeded: {succeeded}")
    typer.echo(f"Failed:    {failed}")
    typer.echo(f"Provenance: {session.reproducibility_status}")
    if session.runtime.resolved is not None:
        typer.echo(
            "Runtime: "
            f"{session.runtime.resolved.framework} / "
            f"{session.runtime.resolved.provider} / "
            f"{session.runtime.resolved.device} / {session.runtime.resolved.dtype}"
        )
    else:
        typer.echo("Runtime: unverified")
    typer.echo(f"Report:    {session_directory / session.artifacts['report']}")
    typer.echo(f"Summary:   {session_directory / session.artifacts['summary']}")
    typer.echo(f"CSV:       {session_directory / session.artifacts['results_csv']}")


@evaluation_app.command("create")
def create_evaluation(
    session: list[Path] = typer.Option(
        ...,
        "--session",
        exists=True,
        file_okay=False,
        dir_okay=True,
        readable=True,
        help="Repeat for each completed benchmark session to compare.",
    ),
    output: Path = typer.Option(Path("evaluations/blind-ab"), "--output", "-o"),
    random_seed: int = typer.Option(20260803, "--seed"),
    locale: str = typer.Option("fr", "--locale", help="Viewer language: fr or en."),
    question: list[str] | None = typer.Option(
        None,
        "--question",
        help="Repeatable question id: fidelity, detail, artifacts, overall.",
    ),
    family: list[str] | None = typer.Option(None, "--family"),
    case: list[str] | None = typer.Option(None, "--case"),
    full: bool = typer.Option(True, "--full/--no-full"),
    rois: bool = typer.Option(True, "--rois/--no-rois"),
    max_pairs_per_case: int | None = typer.Option(
        None,
        "--max-pairs-per-case",
        min=1,
    ),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
) -> None:
    """Create a portable, deterministic blind A/B evaluation from benchmark sessions."""
    try:
        resolution = _resolve_cli_conflict(output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            typer.echo(f"Skipped existing evaluation: {resolution.destination}")
            return
        evaluation, directory = EvaluationBuilder().create(
            session_directories=session,
            output_directory=resolution.destination,
            random_seed=random_seed,
            locale=locale,
            question_ids=question or None,
            families=family or None,
            case_ids=case or None,
            include_full=full,
            include_rois=rois,
            max_pairs_per_case=max_pairs_per_case,
            overwrite=resolution.overwrites,
        )
    except (EvaluationError, OSError, ValueError) as exc:
        typer.echo(f"Evaluation creation failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Evaluation: {evaluation.evaluation_id}")
    typer.echo(f"Items:      {len(evaluation.items)}")
    typer.echo(f"Viewer:     {directory / evaluation.artifacts['viewer']}")
    typer.echo(f"Package:    {directory / evaluation.artifacts['evaluator_package']}")
    typer.echo(f"Answer key: {directory / evaluation.artifacts['answer_key']}")


@evaluation_app.command("validate")
def validate_evaluation(
    directory: Path = typer.Argument(
        ..., exists=True, file_okay=False, dir_okay=True, readable=True
    ),
) -> None:
    """Validate evaluation schemas, candidate mappings, images, hashes, and dimensions."""
    errors = validate_evaluation_directory(directory)
    if errors:
        for error in errors:
            typer.echo(f"- {error}", err=True)
        raise typer.Exit(1)
    typer.echo(f"Evaluation is valid: {directory.resolve()}")


@evaluation_app.command("summarize")
def summarize_evaluation(
    directory: Path = typer.Option(
        ...,
        "--evaluation",
        exists=True,
        file_okay=False,
        dir_okay=True,
        readable=True,
    ),
    votes: list[Path] = typer.Option(
        ...,
        "--votes",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Repeat for every exported evaluator JSON file.",
    ),
    output: Path = typer.Option(Path("evaluation-summary"), "--output", "-o"),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Reveal the answer key and aggregate exported blind-evaluation votes."""
    try:
        resolution = _resolve_cli_conflict(output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            if as_json:
                _emit_machine_result(
                    "evaluation.summarize",
                    {"skipped": True, "destination": str(resolution.destination)},
                )
            else:
                typer.echo(f"Skipped existing summary: {resolution.destination}")
            return
        summary, destination = summarize_submissions(
            evaluation_directory=directory,
            submission_paths=votes,
            output_directory=resolution.destination,
            overwrite=resolution.overwrites,
        )
    except (SubmissionError, OSError, ValueError) as exc:
        _exit_with_error(
            as_json=as_json,
            command="evaluation.summarize",
            code="evaluation.configuration",
            message=str(exc),
            exit_code=2,
        )
    if as_json:
        _emit_machine_result(
            "evaluation.summarize",
            {
                "evaluation_id": summary["evaluation_id"],
                "submission_count": summary["submission_count"],
                "destination": str(destination),
                "artifacts": {
                    "report": str(destination / "evaluation-summary.html"),
                    "json": str(destination / "evaluation-summary.json"),
                    "csv": str(destination / "evaluation-summary.csv"),
                },
            },
        )
        return
    typer.echo(f"Evaluation:  {summary['evaluation_id']}")
    typer.echo(f"Submissions:{summary['submission_count']:>4}")
    typer.echo(f"Report:      {destination / 'evaluation-summary.html'}")
    typer.echo(f"JSON:        {destination / 'evaluation-summary.json'}")
    typer.echo(f"CSV:         {destination / 'evaluation-summary.csv'}")


@bundle_app.command("audit")
def audit_bundle_source(
    session: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True, readable=True),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Audit one benchmark session before transfer or archival."""
    audit = audit_benchmark_session(session)
    if as_json:
        typer.echo(json.dumps(audit.model_dump(mode="json"), indent=2, ensure_ascii=False))
    else:
        typer.echo(f"Session:           {audit.session_id or 'unknown'}")
        typer.echo(f"Successful runs:   {audit.successful_runs}")
        typer.echo(f"Failed runs:       {audit.failed_runs}")
        typer.echo(f"Checked artifacts: {audit.checked_artifacts}")
        for warning in audit.warnings:
            typer.echo(f"Warning: {warning}", err=True)
        for error in audit.errors:
            typer.echo(f"Error: {error}", err=True)
    if audit.errors:
        raise typer.Exit(1)


@bundle_app.command("create")
def create_bundle(
    session: Path = typer.Option(
        ...,
        "--session",
        exists=True,
        file_okay=False,
        dir_okay=True,
        readable=True,
    ),
    output: Path = typer.Option(..., "--output", "-o"),
    privacy: BundlePrivacyProfile = typer.Option(
        BundlePrivacyProfile.STRUCTURED,
        "--privacy",
        help="Privacy profile: strict, structured, or none.",
    ),
    legacy_redact_paths: bool | None = typer.Option(
        None,
        "--redact-paths/--keep-paths",
        hidden=True,
    ),
    allow_incomplete: bool = typer.Option(False, "--allow-incomplete"),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
) -> None:
    """Create a portable benchmark evidence ZIP without model weights."""
    try:
        requested_output = output if output.suffix.lower() == ".zip" else output.with_suffix(".zip")
        resolution = _resolve_cli_conflict(requested_output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            typer.echo(f"Skipped existing bundle: {resolution.destination}")
            return
        manifest, path = create_session_bundle(
            session_directory=session,
            output_path=resolution.destination,
            privacy=privacy,
            redact_structured_paths=legacy_redact_paths,
            allow_incomplete=allow_incomplete,
            overwrite=resolution.overwrites,
        )
    except (BundleError, OSError, ValueError) as exc:
        typer.echo(f"Bundle creation failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Bundle:  {path}")
    typer.echo(f"Session: {manifest.session_id}")
    typer.echo(f"Files:   {len(manifest.files)}")
    typer.echo(f"Privacy: {manifest.privacy_profile.value} v{manifest.privacy_profile_version}")


@bundle_app.command("verify")
def verify_bundle(
    bundle: Path = typer.Argument(..., exists=True, file_okay=True, dir_okay=False, readable=True),
) -> None:
    """Verify archive safety, schema, declared members, sizes, and SHA-256 hashes."""
    try:
        manifest = verify_session_bundle(bundle)
    except (BundleError, OSError, ValueError) as exc:
        typer.echo(f"Bundle verification failed: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"Valid bundle: {manifest.bundle_id}")
    typer.echo(f"Session:      {manifest.session_id}")
    typer.echo(f"Files:        {len(manifest.files)}")


@bundle_app.command("extract")
def extract_bundle(
    bundle: Path = typer.Option(
        ..., "--bundle", exists=True, file_okay=True, dir_okay=False, readable=True
    ),
    output: Path = typer.Option(..., "--output", "-o"),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
) -> None:
    """Verify and safely extract a benchmark evidence bundle."""
    try:
        resolution = _resolve_cli_conflict(output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            typer.echo(f"Skipped existing extraction: {resolution.destination}")
            return
        manifest, destination = extract_session_bundle(
            bundle_path=bundle,
            output_directory=resolution.destination,
            overwrite=resolution.overwrites,
        )
    except (BundleError, OSError, ValueError) as exc:
        typer.echo(f"Bundle extraction failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Extracted: {destination}")
    typer.echo(f"Session:   {manifest.session_id}")


@app.command("report")
def regenerate_report(
    run_directory: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True),
) -> None:
    """Regenerate the standalone report for an existing successful run."""
    record_path = run_directory / "run.json"
    if not record_path.is_file():
        typer.echo(f"Missing {record_path}", err=True)
        raise typer.Exit(2)
    record = RunRecord.model_validate_json(record_path.read_text(encoding="utf-8"))
    if record.status.value != "succeeded":
        typer.echo("Only successful runs can be reported.", err=True)
        raise typer.Exit(2)
    report_path = build_report(run_directory, record)
    record.artifacts["report"] = str(report_path.relative_to(run_directory))
    write_json_atomic(record_path, record.model_dump(mode="json"))
    typer.echo(str(report_path))


@export_app.command("nvidia")
def export_nvidia(
    output: Path = typer.Option(
        Path("exports"),
        "--output",
        "-o",
        help="Parent directory for the pack folder/ZIP",
    ),
    include_corpus: bool = typer.Option(
        True,
        "--corpus/--no-corpus",
        help="Include corpus/smoke-v0.2 if present",
    ),
    include_mac_context: bool = typer.Option(
        True,
        "--mac-context/--no-mac-context",
        help="Include Mac ranking rollup docs for comparison context",
    ),
    make_zip: bool = typer.Option(True, "--zip/--no-zip", help="Also write a .zip archive"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
) -> None:
    """Build a portable NVIDIA RTX pack (RUN_ME.ps1 + START.html button)."""
    from raster_upscale.export.nvidia import build_nvidia_export

    # Prefer repo root = cwd when developing; fall back to package parents
    repo = Path.cwd()
    if not (repo / "src" / "raster_upscale").is_dir():
        repo = Path(__file__).resolve().parents[2]

    try:
        result = build_nvidia_export(
            repo,
            output,
            include_corpus=include_corpus,
            include_mac_context=include_mac_context,
            make_zip=make_zip,
            on_conflict=on_conflict,
        )
    except OSError as exc:
        typer.echo(f"NVIDIA export failed: {exc}", err=True)
        raise typer.Exit(2) from exc

    if result.get("skipped"):
        typer.echo(f"Skipped existing pack: {result['pack_directory']}")
        return
    typer.echo(f"Pack:   {result['pack_directory']}")
    if result.get("zip"):
        typer.echo(f"ZIP:    {result['zip']}")
    typer.echo("Open:   START.html  →  bouton « Export / Test NVIDIA »")
    typer.echo("Or:     powershell -ExecutionPolicy Bypass -File .\\RUN_ME.ps1")
    typer.echo("Docs:   README_NVIDIA.md · docs/nvidia-export.md")


@campaign_app.command("validate")
def campaign_validate(
    campaign: Path = typer.Argument(..., exists=True, file_okay=True, dir_okay=False),
) -> None:
    """Validate a campaign YAML/JSON manifest and corpus path."""
    from raster_upscale.campaign.io import CampaignError
    from raster_upscale.campaign.runner import validate_campaign_file

    try:
        manifest = validate_campaign_file(campaign)
    except (CampaignError, ManifestError, OSError, ValueError) as exc:
        typer.echo(f"Campaign invalid: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Campaign:   {manifest.id}")
    typer.echo(f"Title:      {manifest.title}")
    typer.echo(f"Corpus:     {manifest.corpus}")
    typer.echo(f"Benchmarks: {len(manifest.benchmarks)}")
    typer.echo(f"Judges:     {', '.join(manifest.judges)}")


@campaign_app.command("run")
def campaign_run(
    campaign: Path = typer.Argument(..., exists=True, file_okay=True, dir_okay=False),
    only: list[str] | None = typer.Option(
        None, "--only", help="Run only these benchmark ids (repeatable)"
    ),
    skip_judges: bool = typer.Option(
        False, "--skip-judges", help="Only run benchmarks, do not auto-judge"
    ),
    fail_fast: bool = typer.Option(False, "--fail-fast", help="Stop on first failed run"),
    resume: Path | None = typer.Option(
        None,
        "--resume",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Resume from a campaign job.json after exact fingerprint verification.",
    ),
    rerun_failed: bool = typer.Option(
        False,
        "--rerun-failed",
        help="Run failed campaign benchmarks and failed cases again.",
    ),
    retry: int = typer.Option(
        0,
        "--retry",
        min=0,
        help="Retry failed benchmark cases up to N additional attempts.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate and hash without mutation."),
    progress_mode: ProgressMode = typer.Option(
        ProgressMode.AUTO,
        "--progress",
        case_sensitive=False,
        help="Progress display: auto, plain, or off.",
    ),
) -> None:
    """Run campaign benchmarks (and judges unless --skip-judges)."""
    from raster_upscale.campaign.io import CampaignError
    from raster_upscale.campaign.runner import run_campaign_benchmarks, run_campaign_judges

    job_journal: JobJournal | None = None
    resume_benchmarks: dict[str, Any] | None = None
    resume_judges: dict[str, Any] | None = None
    cancellation = CancellationToken()
    try:
        plan = build_campaign_plan(
            campaign,
            only=only or None,
            skip_judges=skip_judges,
            fail_fast=fail_fast,
        )
        fingerprint = build_job_fingerprint(plan)
        if resume is not None:
            _validate_resume_job(resume, fingerprint)
        if _handle_preflight(plan, as_json=as_json, dry_run=dry_run):
            return
        job_root = Path(plan.intent.get("job_root") or campaign.parent / ".raster-upscale" / "jobs")
        if resume is not None:
            job_journal = JobJournal.open(resume)
            resume_benchmarks = _campaign_resume_benchmarks(job_journal.record)
            resume_judges = _resume_judge_results(job_journal.record)
            job_journal.resume(fingerprint)
        else:
            job_journal = JobJournal.create_in(job_root, fingerprint)
            job_journal.start()
        progress = resolve_plain_progress(
            progress_mode,
            stream=sys.stderr,
            machine_result=as_json,
        )
        with capture_sigint(cancellation):
            bench_report = run_campaign_benchmarks(
                campaign,
                only=only or None,
                continue_on_error=not fail_fast,
                benchmark_plan_hashes=dict(plan.intent["benchmark_plans"]),
                progress=progress,
                operation_id=job_journal.record.job_id,
                cancellation=cancellation,
                resume_benchmarks=resume_benchmarks,
                rerun_failed=rerun_failed,
                retry=retry,
            )
    except JobInterrupted as exc:
        _interrupt_running_job(job_journal, exc)
        _exit_interrupted(
            as_json=as_json,
            command="campaign.run",
            interruption=exc,
        )
    except (CampaignError, JobJournalError, ManifestError, OSError, ValueError) as exc:
        _fail_running_job(
            job_journal,
            exc,
            code="campaign.configuration",
        )
        _exit_with_error(
            as_json=as_json,
            command="campaign.run",
            code="campaign.configuration",
            message=str(exc),
            exit_code=2,
        )
    for bench_id, info in (bench_report.get("benchmarks") or {}).items():
        if as_json:
            continue
        if info.get("ok"):
            typer.echo(
                f"[{bench_id}] session={info.get('session_path')} "
                f"ok={info.get('succeeded')} fail={info.get('failed')}"
            )
        else:
            typer.echo(f"[{bench_id}] FAILED: {info.get('error')}", err=True)
    benchmarks_failed = any(
        not info.get("ok") or bool(info.get("failed"))
        for info in (bench_report.get("benchmarks") or {}).values()
    )
    if skip_judges:
        bench_report["preflight_plan_hash"] = plan.plan_hash
        bench_report["job_journal"] = str(job_journal.path)
        bench_report["resumed"] = resume is not None
        bench_report["attempts"] = len(job_journal.record.attempts)
        campaign_result = {"benchmarks": bench_report, "judges": None}
        if benchmarks_failed:
            job_journal.partial(campaign_result)
        else:
            job_journal.succeed(campaign_result)
        if as_json:
            _emit_machine_result(
                "campaign.run",
                campaign_result,
                status=(
                    MachineResultStatus.PARTIAL
                    if benchmarks_failed
                    else MachineResultStatus.SUCCEEDED
                ),
            )
        if benchmarks_failed:
            raise typer.Exit(1)
        return
    overrides = {
        bench_id: Path(info["session_path"])
        for bench_id, info in (bench_report.get("benchmarks") or {}).items()
        if info.get("ok") and info.get("session_path")
    }
    if not overrides:
        job_journal.partial(
            {"benchmarks": bench_report, "judges": None},
            reason="no successful sessions were available for judges",
        )
        _exit_with_error(
            as_json=as_json,
            command="campaign.run",
            code="campaign.no-successful-sessions",
            message="No successful sessions to judge.",
            details={"benchmarks": bench_report},
            exit_code=1,
        )
    try:
        with capture_sigint(cancellation):
            judge_report = run_campaign_judges(
                campaign,
                session_overrides=overrides,
                cancellation=cancellation,
                resume_results=resume_judges,
                rerun_failed=rerun_failed,
                retry=retry,
            )
    except JobInterrupted as exc:
        _interrupt_running_job(
            job_journal,
            exc,
            details={"benchmarks": bench_report},
        )
        _exit_interrupted(
            as_json=as_json,
            command="campaign.run",
            interruption=exc,
        )
    except CampaignError as exc:
        if job_journal.record.state is JobState.RUNNING:
            job_journal.partial(
                {"benchmarks": bench_report, "judges": None},
                reason=f"judge configuration failed: {exc}",
            )
        _exit_with_error(
            as_json=as_json,
            command="campaign.run",
            code="campaign.judge-configuration",
            message=str(exc),
            exit_code=2,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        if job_journal.record.state is JobState.RUNNING:
            job_journal.partial(
                {"benchmarks": bench_report, "judges": None},
                reason=f"judge execution failed: {type(exc).__name__}: {exc}",
            )
        _exit_with_error(
            as_json=as_json,
            command="campaign.run",
            code="campaign.judge-execution",
            message=str(exc),
            exit_code=1,
        )
    for name, info in (judge_report.get("judges") or {}).items():
        if as_json:
            continue
        status = "ok" if info.get("ok") else "FAIL"
        typer.echo(f"judge {name}: {status} → {info.get('output_dir')}")
    overall_failed = benchmarks_failed or not judge_report.get("all_ok")
    bench_report["job_journal"] = str(job_journal.path)
    bench_report["resumed"] = resume is not None
    bench_report["attempts"] = len(job_journal.record.attempts)
    campaign_result = {"benchmarks": bench_report, "judges": judge_report}
    if overall_failed:
        job_journal.partial(campaign_result)
    else:
        job_journal.succeed(campaign_result)
    if as_json:
        bench_report["preflight_plan_hash"] = plan.plan_hash
        _emit_machine_result(
            "campaign.run",
            campaign_result,
            status=(
                MachineResultStatus.PARTIAL if overall_failed else MachineResultStatus.SUCCEEDED
            ),
        )
    else:
        typer.echo(f"Plan:    {plan.plan_hash}")
        typer.echo(f"Summary: {judge_report.get('summary_path')}")
    if overall_failed:
        raise typer.Exit(1)


def _fail_running_job(
    journal: JobJournal | None,
    error: BaseException,
    *,
    code: str,
) -> None:
    if journal is None or journal.record.state is not JobState.RUNNING:
        return
    with suppress(Exception):
        journal.fail(error, code=code)


def _validate_resume_job(path: Path, fingerprint: JobFingerprint) -> None:
    record = load_job_journal(path)
    if record.fingerprint != fingerprint:
        raise JobJournalError(
            "resume fingerprint differs from the journal; inputs, parameters, destination "
            "or protocol changed"
        )
    if record.state is not JobState.RUNNING and record.state not in RETRYABLE_JOB_STATES:
        raise JobJournalError(f"job in state {record.state.value!r} cannot be resumed")


def _campaign_resume_benchmarks(record: JobJournalRecord) -> dict[str, Any]:
    result_benchmarks = record.result.get("benchmarks")
    if isinstance(result_benchmarks, dict):
        nested = result_benchmarks.get("benchmarks")
        if isinstance(nested, dict):
            return dict(nested)
    for transition in reversed(record.transitions):
        completed = transition.details.get("completed_benchmarks")
        if isinstance(completed, dict):
            return dict(completed)
        benchmarks = transition.details.get("benchmarks")
        if isinstance(benchmarks, dict):
            nested = benchmarks.get("benchmarks")
            if isinstance(nested, dict):
                return dict(nested)
    return {}


def _resume_judge_results(record: JobJournalRecord) -> dict[str, Any]:
    judges = record.result.get("judges")
    if isinstance(judges, dict):
        nested = judges.get("judges")
        if isinstance(nested, dict):
            return dict(nested)
        return dict(judges)
    for transition in reversed(record.transitions):
        completed = transition.details.get("completed_judges")
        if isinstance(completed, dict):
            return dict(completed)
    return {}


def _interrupt_running_job(
    journal: JobJournal | None,
    interruption: JobInterrupted,
    *,
    details: dict[str, Any] | None = None,
) -> None:
    if journal is None or journal.record.state is not JobState.RUNNING:
        return
    with suppress(Exception):
        journal.interrupt(
            reason=str(interruption),
            details={
                "source": interruption.source,
                **interruption.details,
                **(details or {}),
            },
        )


@campaign_app.command("judge")
def campaign_judge(
    campaign: Path = typer.Argument(..., exists=True, file_okay=True, dir_okay=False),
    judge: list[str] | None = typer.Option(
        None, "--judge", help="Subset of judges (default: campaign list)"
    ),
    resume: Path | None = typer.Option(
        None,
        "--resume",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Resume from a campaign judge job.json after fingerprint verification.",
    ),
    rerun_failed: bool = typer.Option(False, "--rerun-failed"),
    retry: int = typer.Option(0, "--retry", min=0),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate and hash without mutation."),
    progress_mode: ProgressMode = typer.Option(
        ProgressMode.AUTO,
        "--progress",
        case_sensitive=False,
        help="Progress display: auto, plain, or off.",
    ),
) -> None:
    """Run automatic judges on latest sessions for a campaign."""
    from raster_upscale.campaign.io import CampaignError
    from raster_upscale.campaign.runner import run_campaign_judges

    job_journal: JobJournal | None = None
    resume_results: dict[str, Any] | None = None
    cancellation = CancellationToken()
    try:
        plan = build_campaign_judge_plan(campaign, judges=judge or None)
        fingerprint = build_job_fingerprint(plan)
        if resume is not None:
            _validate_resume_job(resume, fingerprint)
        if _handle_preflight(plan, as_json=as_json, dry_run=dry_run):
            return
        if resume is not None:
            job_journal = JobJournal.open(resume)
            resume_results = _resume_judge_results(job_journal.record)
            job_journal.resume(fingerprint)
        else:
            job_journal = JobJournal.create_in(Path(plan.intent["job_root"]), fingerprint)
            job_journal.start()
        progress = resolve_plain_progress(
            progress_mode,
            stream=sys.stderr,
            machine_result=as_json,
        )
        with capture_sigint(cancellation):
            report = run_campaign_judges(
                campaign,
                session_overrides={
                    key: Path(value) for key, value in dict(plan.intent["session_map"]).items()
                },
                judges=list(plan.intent["judges"]),
                progress=progress,
                operation_id=job_journal.record.job_id,
                cancellation=cancellation,
                resume_results=resume_results,
                rerun_failed=rerun_failed,
                retry=retry,
            )
    except JobInterrupted as exc:
        _interrupt_running_job(job_journal, exc)
        _exit_interrupted(
            as_json=as_json,
            command="campaign.judge",
            interruption=exc,
        )
    except (CampaignError, JobJournalError, ManifestError, OSError, ValueError) as exc:
        _fail_running_job(job_journal, exc, code="campaign.judge-configuration")
        _exit_with_error(
            as_json=as_json,
            command="campaign.judge",
            code="campaign.judge-configuration",
            message=str(exc),
            exit_code=2,
        )
    except RuntimeError as exc:
        _fail_running_job(job_journal, exc, code="campaign.judge-execution")
        _exit_with_error(
            as_json=as_json,
            command="campaign.judge",
            code="campaign.judge-execution",
            message=str(exc),
            exit_code=1,
        )
    report["preflight_plan_hash"] = plan.plan_hash
    report["job_journal"] = str(job_journal.path)
    report["resumed"] = resume is not None
    report["attempts"] = len(job_journal.record.attempts)
    if report.get("all_ok"):
        job_journal.succeed(report)
    else:
        job_journal.partial(report)
    for name, info in (report.get("judges") or {}).items():
        if as_json:
            continue
        status = "ok" if info.get("ok") else "FAIL"
        typer.echo(f"judge {name}: {status} → {info.get('output_dir')}")
    if as_json:
        _emit_machine_result(
            "campaign.judge",
            report,
            status=(
                MachineResultStatus.SUCCEEDED
                if report.get("all_ok")
                else MachineResultStatus.PARTIAL
            ),
        )
    else:
        typer.echo(f"Plan:    {plan.plan_hash}")
        typer.echo(f"Job:     {job_journal.path}")
        typer.echo(f"Summary: {report.get('summary_path')}")
    if not report.get("all_ok"):
        raise typer.Exit(1)


@judge_app.command("run")
def judge_run(
    session: list[Path] = typer.Option(
        ...,
        "--session",
        exists=True,
        file_okay=False,
        dir_okay=True,
        help="Benchmark session directory (repeatable)",
    ),
    output: Path = typer.Option(Path("evaluations/judge-run"), "--output", "-o"),
    lpips: bool = typer.Option(False, "--lpips"),
    redgradation: bool = typer.Option(False, "--redgradation"),
    ocr: bool = typer.Option(False, "--ocr"),
    roi: bool = typer.Option(False, "--roi"),
    face: bool = typer.Option(False, "--face"),
    face_artifact: bool = typer.Option(False, "--face-artifact"),
    scoreboard: bool = typer.Option(True, "--scoreboard/--no-scoreboard"),
    matrix_slice: bool = typer.Option(
        True,
        "--matrix-slice/--no-matrix-slice",
        help="Slice ranks by scale×JPEG cells when case ids match *-sN-jN",
    ),
    summary: bool = typer.Option(True, "--summary/--no-summary", help="Write SUMMARY.md"),
    all_judges: bool = typer.Option(False, "--all", help="Enable all automatic judges"),
    resume: Path | None = typer.Option(
        None,
        "--resume",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Resume from a judge job.json after exact fingerprint verification.",
    ),
    rerun_failed: bool = typer.Option(False, "--rerun-failed"),
    retry: int = typer.Option(0, "--retry", min=0),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate and hash without mutation."),
    progress_mode: ProgressMode = typer.Option(
        ProgressMode.AUTO,
        "--progress",
        case_sensitive=False,
        help="Progress display: auto, plain, or off.",
    ),
) -> None:
    """Unified automatic judge runner over completed sessions."""
    from raster_upscale.campaign.judge_runner import run_judges

    selected: list[str] = []
    if all_judges:
        selected = [
            "lpips",
            "redgradation",
            "ocr",
            "roi",
            "face",
            "face_artifact",
            "scoreboard",
            "matrix_slice",
            "summary",
        ]
    else:
        if lpips:
            selected.append("lpips")
        if redgradation:
            selected.append("redgradation")
        if ocr:
            selected.append("ocr")
        if roi:
            selected.append("roi")
        if face:
            selected.append("face")
        if face_artifact:
            selected.append("face_artifact")
        if scoreboard:
            selected.append("scoreboard")
        if matrix_slice:
            selected.append("matrix_slice")
        if summary:
            selected.append("summary")
    metric_judges = {
        "lpips",
        "redgradation",
        "ocr",
        "roi",
        "face",
        "face_artifact",
    }
    if not (metric_judges & set(selected)):
        _exit_with_error(
            as_json=as_json,
            command="judge.run",
            code="judge.selection",
            message="Select at least one metric judge flag (--lpips, --ocr, …) or --all",
            exit_code=2,
        )
    job_journal: JobJournal | None = None
    resume_results: dict[str, Any] | None = None
    cancellation = CancellationToken()
    try:
        plan = build_judge_plan(
            session_directories=session,
            output_root=output,
            judges=selected,
        )
        fingerprint = build_job_fingerprint(plan)
        if resume is not None:
            _validate_resume_job(resume, fingerprint)
        if _handle_preflight(plan, as_json=as_json, dry_run=dry_run):
            return
        if resume is not None:
            job_journal = JobJournal.open(resume)
            resume_results = _resume_judge_results(job_journal.record)
            job_journal.resume(fingerprint)
        else:
            job_journal = JobJournal.create_in(output / "jobs", fingerprint)
            job_journal.start()
        progress = resolve_plain_progress(
            progress_mode,
            stream=sys.stderr,
            machine_result=as_json,
        )
        with capture_sigint(cancellation):
            report = run_judges(
                sessions=session,
                output_directory=output,
                judges=selected,
                progress=progress,
                operation_id=job_journal.record.job_id,
                cancellation=cancellation,
                resume_results=resume_results,
                rerun_failed=rerun_failed,
                retry=retry,
            )
    except JobInterrupted as exc:
        _interrupt_running_job(job_journal, exc)
        _exit_interrupted(
            as_json=as_json,
            command="judge.run",
            interruption=exc,
        )
    except (JobJournalError, OSError, ValueError) as exc:
        _fail_running_job(job_journal, exc, code="judge.configuration")
        _exit_with_error(
            as_json=as_json,
            command="judge.run",
            code="judge.configuration",
            message=str(exc),
            exit_code=2,
        )
    except RuntimeError as exc:
        _fail_running_job(job_journal, exc, code="judge.execution")
        _exit_with_error(
            as_json=as_json,
            command="judge.run",
            code="judge.execution",
            message=str(exc),
            exit_code=1,
        )
    report["preflight_plan_hash"] = plan.plan_hash
    report["job_journal"] = str(job_journal.path)
    report["resumed"] = resume is not None
    report["attempts"] = len(job_journal.record.attempts)
    if report.get("all_ok"):
        job_journal.succeed(report)
    else:
        job_journal.partial(report)
    for name, info in (report.get("judges") or {}).items():
        if as_json:
            continue
        status = "ok" if info.get("ok") else "FAIL"
        typer.echo(f"{name}: {status} → {info.get('output_dir')}")
        if not info.get("ok") and info.get("stderr_tail"):
            typer.echo(info["stderr_tail"][-500:], err=True)
    all_ok = bool(report.get("all_ok"))
    if as_json:
        _emit_machine_result(
            "judge.run",
            report,
            status=(MachineResultStatus.SUCCEEDED if all_ok else MachineResultStatus.PARTIAL),
        )
    else:
        typer.echo(f"Plan: {plan.plan_hash}")
        typer.echo(f"Job:  {job_journal.path}")
    if not all_ok:
        raise typer.Exit(1)


@session_app.command("inspect")
def session_inspect(
    session_directory: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=False,
        dir_okay=True,
        readable=True,
        help="Benchmark session directory containing session.json",
    ),
    case: str | None = typer.Option(None, "--case", help="Restrict to one case_id"),
    as_json: bool = typer.Option(False, "--json", help="Emit full JSON report"),
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="Write JSON report to this path (in addition to stdout summary)",
    ),
    no_logs: bool = typer.Option(False, "--no-logs", help="Skip worker stdout/stderr tails"),
) -> None:
    """Debug a benchmark session: health, artifacts, metric coverage, suggestions."""
    from raster_upscale.debug.session_inspect import format_inspect_text, inspect_session

    report = inspect_session(
        session_directory,
        case_id=case,
        include_log_tails=not no_logs,
    )
    if output is not None:
        output = output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(output, report)
        typer.echo(f"Wrote {output}", err=True)
    if as_json:
        typer.echo(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        typer.echo(format_inspect_text(report), nl=False)
    if report.get("errors") or (report.get("counts") or {}).get("failed"):
        raise typer.Exit(1)


@session_app.command("compare")
def session_compare(
    left: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True),
    right: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True),
    metric: list[str] | None = typer.Option(
        None,
        "--metric",
        help="Quality metric key to diff (repeatable). Defaults to PSNR/SSIM/LPIPS/OCR/redgrad.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit full JSON report"),
    output: Path | None = typer.Option(None, "--output", "-o", help="Write JSON to path"),
) -> None:
    """Diff quality metrics on shared cases between two sessions (debug A/B)."""
    from raster_upscale.debug.session_inspect import compare_sessions, format_compare_text

    report = compare_sessions(
        left,
        right,
        metrics=tuple(metric) if metric else None,
    )
    if output is not None:
        output = output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(output, report)
        typer.echo(f"Wrote {output}", err=True)
    if as_json:
        typer.echo(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        typer.echo(format_compare_text(report), nl=False)
    if report.get("left_errors") or report.get("right_errors"):
        raise typer.Exit(1)


def _parse_parameters(values: list[str]) -> dict[str, Any]:
    parsed: dict[str, Any] = {}
    for item in values:
        if "=" not in item:
            raise ValueError(f"Invalid --param '{item}'; expected key=value")
        key, raw = item.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError("parameter key cannot be empty")
        try:
            value = json.loads(raw)
        except json.JSONDecodeError:
            value = raw
        parsed[key] = value
    return parsed


def _emit_machine_result(
    command: str,
    result: dict[str, Any],
    *,
    status: MachineResultStatus = MachineResultStatus.SUCCEEDED,
) -> None:
    write_machine_result(
        sys.stdout,
        MachineResultEnvelope(command=command, status=status, result=result),
    )


def _exit_with_error(
    *,
    as_json: bool,
    command: str,
    code: str,
    message: str,
    exit_code: int,
    details: dict[str, Any] | None = None,
    retryable: bool = False,
) -> None:
    if exit_code not in {1, 2, 130}:
        raise ValueError(f"unsupported CLI failure exit code: {exit_code}")
    if as_json:
        write_machine_result(
            sys.stdout,
            MachineResultEnvelope(
                command=command,
                status=MachineResultStatus.FAILED,
                error=MachineError(
                    code=code,
                    message=message,
                    details=details or {},
                    retryable=retryable,
                ),
            ),
        )
    else:
        typer.echo(f"Error [{code}]: {message}", err=True)
        if details:
            for name, value in details.items():
                typer.echo(f"  {name}: {value}", err=True)
    raise typer.Exit(exit_code)


def _exit_interrupted(
    *,
    as_json: bool,
    command: str,
    interruption: JobInterrupted,
) -> None:
    _exit_with_error(
        as_json=as_json,
        command=command,
        code=f"{command}.interrupted",
        message=str(interruption),
        details={"source": interruption.source, **interruption.details},
        retryable=True,
        exit_code=130,
    )


def _handle_preflight(
    plan: PreflightPlan,
    *,
    as_json: bool,
    dry_run: bool,
) -> bool:
    payload = {"dry_run": dry_run, "plan": plan.model_dump(mode="json")}
    if not plan.can_execute:
        if as_json:
            write_machine_result(
                sys.stdout,
                MachineResultEnvelope(
                    command=plan.command,
                    status=MachineResultStatus.FAILED,
                    result=payload,
                    error=MachineError(
                        code="preflight.failed",
                        message="Preflight checks failed",
                        details={
                            "failed_checks": [
                                check.model_dump(mode="json")
                                for check in plan.checks
                                if check.status.value == "failed"
                            ]
                        },
                    ),
                ),
            )
        else:
            typer.echo(f"Plan: {plan.plan_hash}")
            for check in plan.checks:
                typer.echo(f"  {check.status.value:<7} {check.code}: {check.detail}")
            typer.echo("Error [preflight.failed]: preflight checks failed", err=True)
        raise typer.Exit(2)
    if not dry_run:
        return False
    if as_json:
        _emit_machine_result(plan.command, payload)
    else:
        typer.echo(f"Plan: {plan.plan_hash}")
        for check in plan.checks:
            typer.echo(f"  {check.status.value:<7} {check.code}: {check.detail}")
        typer.echo("Dry-run only; no files were written and no model was loaded.")
    return True


def _resolve_cli_conflict(
    destination: Path,
    policy: ConflictPolicy,
    *,
    overwrite: bool,
):
    effective = normalize_conflict_policy(policy, legacy_overwrite=overwrite)
    return resolve_destination(destination, policy=effective)


if __name__ == "__main__":
    app()
