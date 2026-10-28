from __future__ import annotations

import sys
from pathlib import Path

import typer

from raster_upscale.batch.delivery import resolve_delivery_spec
from raster_upscale.batch.effective import (
    materialize_effective_record,
    serialize_effective_items,
)
from raster_upscale.batch.geometry import PhysicalUnit, build_geometry_request
from raster_upscale.batch.identity import assign_item_ids, mapping_payload
from raster_upscale.batch.inputs import inventory_batch_sources
from raster_upscale.batch.item_contract import load_item_contract
from raster_upscale.batch.runner import BatchRunner
from raster_upscale.batch.schema import BatchItemStatus, BatchRecord, DeliveryFormat
from raster_upscale.cli_support import (
    emit_machine_result,
    exit_interrupted,
    exit_with_error,
    handle_preflight,
    parse_item_format_flags,
    parse_item_geometry_flags,
    parse_item_model_flags,
    parse_item_order_flags,
    parse_item_parameter_flags,
    parse_parameters,
    reraise_controlled_cli_exit,
    validate_resume_job,
)
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.contracts.machine import MachineResultStatus
from raster_upscale.image.io import UnsupportedImageVariantError
from raster_upscale.jobs.cancellation import (
    CancellationToken,
    JobInterrupted,
    PauseToken,
    capture_pause_signal,
    capture_sigint,
)
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.jobs.journal import JobJournalError, load_job_journal
from raster_upscale.manifests.repository import ManifestError
from raster_upscale.planning.preflight import build_batch_plan
from raster_upscale.progress import ProgressMode, resolve_plain_progress
from raster_upscale.recipes.repository import load_recipe, resolve_recipe
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent
from raster_upscale.runs.orchestrator import RunExecutionError

batch_app = typer.Typer(no_args_is_help=True)


@batch_app.command("inventory")
def inventory_batch(
    specification: str = typer.Argument(
        ...,
        metavar="INPUT",
        help="Image file or directory to list without hashing or executing.",
    ),
    recursive: bool = typer.Option(
        False,
        "--recursive/--no-recursive",
        help="Include images in subfolders. Default: the chosen folder only.",
    ),
    preserve_tree: bool = typer.Option(
        True,
        "--preserve-tree/--flatten",
        help="Keep relative paths. Flattening can collide on equal names.",
    ),
    limit: int = typer.Option(
        200,
        "--limit",
        min=1,
        help="Maximum accepted images. Extra matches are rejected, not scanned unboundedly.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """List supported images in a folder without hashing, planning, or execution."""
    try:
        inventory = inventory_batch_sources(
            specification,
            recursive=recursive,
            preserve_tree=preserve_tree,
            limit=limit,
        )
    except ValueError as exc:
        exit_with_error(
            as_json=as_json,
            command="batch.inventory",
            code="batch.inventory",
            message=str(exc),
            exit_code=2,
        )
        raise
    payload = inventory.as_machine_result()
    status = MachineResultStatus.PARTIAL if inventory.rejections else MachineResultStatus.SUCCEEDED
    if as_json:
        emit_machine_result("batch.inventory", payload, status=status)
        return
    typer.echo(
        f"{len(inventory.items)} image(s) · {len(inventory.rejections)} rejection(s)"
        f" · recursive={inventory.recursive} · visited={inventory.visited}"
    )
    if inventory.truncated:
        typer.echo("Scan truncated at the inventory bound.")
    for item in inventory.items:
        typer.echo(f"  {item.relative_source.as_posix()}  {item.path}")
    for rejection in inventory.rejections:
        typer.echo(f"  [{rejection.code}] {rejection.path}: {rejection.message}")


@batch_app.command("item-ids")
def assign_batch_item_ids(
    paths: list[str] = typer.Argument(
        ...,
        metavar="PATH...",
        help="Source path strings. Files need not exist; identity is the path key.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Assign canonical batch item ids without planning or hashing sources."""
    try:
        if not paths:
            raise ValueError("at least one path is required")
        if len(paths) > 200:
            raise ValueError("item identity admits at most 200 paths")
        assignments = assign_item_ids(paths)
        payload = {"items": mapping_payload(paths, assignments)}
    except ValueError as exc:
        exit_with_error(
            as_json=as_json,
            command="batch.item-ids",
            code="batch.item-ids",
            message=str(exc),
            exit_code=2,
        )
        raise
    if as_json:
        emit_machine_result("batch.item-ids", payload)
        return
    for item in payload["items"]:
        typer.echo(f"{item['item_id']}  {item['path']}")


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
    item_param: list[str] | None = typer.Option(
        None,
        "--item-param",
        help=(
            "Per-item parameter overlay as item-000001:key=value. Repeatable. "
            "Does not change the batch plan hash; changing an item invalidates only that item."
        ),
    ),
    item_geometry: list[str] | None = typer.Option(
        None,
        "--item-geometry",
        help=(
            "Per-item geometry overlay as item-000001:scale=4. Repeatable. "
            "Admits scale=2 or scale=4. Does not change the batch plan hash; "
            "changing an item invalidates only that item."
        ),
    ),
    item_format: list[str] | None = typer.Option(
        None,
        "--item-format",
        help=(
            "Per-item delivery overlay as item-000001:format=jpeg. Repeatable. "
            "Admits png, jpeg, webp, or tiff. Optional quality=1-100 for jpeg/webp. "
            "Does not change the batch plan hash; changing an item invalidates only that item."
        ),
    ),
    item_model: list[str] | None = typer.Option(
        None,
        "--item-model",
        help=(
            "Per-item model overlay as item-000001:model=lanczos. Repeatable. "
            "Loads a distinct session when the session key changes; one heavy session at a time. "
            "Does not change the batch plan hash; changing an item invalidates only that item."
        ),
    ),
    item_order: list[str] | None = typer.Option(
        None,
        "--item-order",
        help=(
            "Execution order as item-000002,item-000001. Repeatable or comma-separated. "
            "Does not change item ids or the batch plan hash. Desktop sends the visual order."
        ),
    ),
    item_contract: Path | None = typer.Option(
        None,
        "--item-contract",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help=(
            "Private bounded JSON with item_order and overlay flags. "
            "Exclusive with repeated --item-* flags. Desktop uses this when argv would overflow."
        ),
    ),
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
    name_template: str | None = typer.Option(
        None,
        "--name-template",
        help="Filename stem with {name}, {width}, {height}, {index}; overrides --name-suffix. Extension is automatic.",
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
        help="Delivery bit depth. 8-bit is the default. 16 is Lanczos PNG/TIFF from one 16-bit source.",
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
    rerun_item: list[str] | None = typer.Option(
        None,
        "--rerun-item",
        help="Retry only the named failed batch item id; repeat for multiple items.",
    ),
    retry: int = typer.Option(0, "--retry", min=0),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Resolve and hash without mutation."),
    expected_plan_hash: str | None = typer.Option(
        None,
        "--expected-plan-hash",
        help="Require the exact SHA-256 from a previous dry-run before any execution mutation.",
    ),
    progress_mode: ProgressMode = typer.Option(
        ProgressMode.AUTO,
        "--progress",
        case_sensitive=False,
        help="Progress display: auto, plain, jsonl, or off.",
    ),
) -> None:
    """Upscale files, directories, or globs with one bounded model session."""
    try:
        if expected_plan_hash is not None and (
            len(expected_plan_hash) != 64
            or any(character not in "0123456789abcdef" for character in expected_plan_hash)
        ):
            raise ValueError("--expected-plan-hash must be a lowercase SHA-256")
        if item_contract is not None and (
            item_param or item_geometry or item_format or item_model or item_order
        ):
            raise ValueError("--item-contract cannot be combined with --item-* overlay flags")
        if item_contract is not None:
            contract = load_item_contract(item_contract)
            item_param = contract.item_param
            item_geometry = contract.item_geometry
            item_format = contract.item_format
            item_model = contract.item_model
            item_order = contract.item_order
        parameters = parse_parameters(param or [])
        item_parameter_overrides = parse_item_parameter_flags(item_param or [])
        item_geometry_overrides = parse_item_geometry_flags(item_geometry or [])
        item_format_overrides = parse_item_format_flags(item_format or [])
        item_model_overrides = parse_item_model_flags(item_model or [])
        requested_item_order = parse_item_order_flags(item_order or [])
        if resume is not None and (
            requested_item_order
            or item_parameter_overrides
            or item_geometry_overrides
            or item_format_overrides
            or item_model_overrides
        ):
            raise ValueError("resume refuses new item overlays or a new item order")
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
            frozen_items = [item.input.model_dump(mode="json") for item in frozen_record.items]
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
            name_template=name_template,
            conflict_policy=conflict_policy,
            continue_on_error=continue_on_error,
            delivery_spec=delivery_spec,
            recipe=recipe,
            frozen_items=frozen_items,
        )
        fingerprint = build_job_fingerprint(plan)
        planned_ids = {item["item_id"] for item in plan.intent["inputs"]}
        unknown_item_params = sorted(set(item_parameter_overrides) - planned_ids)
        if unknown_item_params:
            raise ValueError(f"unknown batch item ids for --item-param: {unknown_item_params}")
        unknown_item_geometries = sorted(set(item_geometry_overrides) - planned_ids)
        if unknown_item_geometries:
            raise ValueError(
                f"unknown batch item ids for --item-geometry: {unknown_item_geometries}"
            )
        unknown_item_formats = sorted(set(item_format_overrides) - planned_ids)
        if unknown_item_formats:
            raise ValueError(f"unknown batch item ids for --item-format: {unknown_item_formats}")
        unknown_item_models = sorted(set(item_model_overrides) - planned_ids)
        if unknown_item_models:
            raise ValueError(f"unknown batch item ids for --item-model: {unknown_item_models}")
        if requested_item_order is not None:
            unknown_item_order = sorted(set(requested_item_order) - planned_ids)
            missing_item_order = sorted(planned_ids - set(requested_item_order))
            if (
                unknown_item_order
                or missing_item_order
                or len(requested_item_order) != len(planned_ids)
            ):
                raise ValueError(
                    "item order must be a permutation of the assigned item ids: "
                    + ", ".join(sorted(planned_ids))
                )
        if expected_plan_hash is not None and expected_plan_hash != plan.plan_hash:
            raise ValueError(
                "The batch plan changed since preview; generate a new dry-run and confirm it "
                "before execution"
            )
        if resume is not None:
            if resume.expanduser().resolve().parent != output_root.expanduser().resolve():
                raise ValueError("resume batch parent does not match --output-root")
            validate_resume_job(resume / "job.json", fingerprint)
        extras = None
        if resume is None:
            effective = materialize_effective_record(
                plan,
                item_parameter_overrides=item_parameter_overrides,
                item_geometry_overrides=item_geometry_overrides,
                item_format_overrides=item_format_overrides,
                item_model_overrides=item_model_overrides,
                item_order=requested_item_order,
            )
            extras = {
                "effective_items": serialize_effective_items(effective),
                "item_order": [item.input.item_id for item in effective.items],
            }
        if handle_preflight(plan, as_json=as_json, dry_run=dry_run, extras=extras):
            return
        progress = resolve_plain_progress(
            progress_mode,
            stream=sys.stderr,
            machine_result=as_json,
            command="batch.run",
        )
        cancellation = CancellationToken()
        pause = PauseToken()
        with capture_sigint(cancellation), capture_pause_signal(pause):
            record, batch_directory = BatchRunner().run(
                plan=plan,
                job_fingerprint=fingerprint,
                progress=progress,
                cancellation=cancellation,
                pause=pause,
                resume_batch=resume,
                rerun_failed=rerun_failed,
                rerun_items=set(rerun_item or ()),
                retry=retry,
                item_parameter_overrides=item_parameter_overrides,
                item_geometry_overrides=item_geometry_overrides,
                item_format_overrides=item_format_overrides,
                item_model_overrides=item_model_overrides,
                item_order=requested_item_order,
            )
    except JobInterrupted as exc:
        exit_interrupted(
            as_json=as_json,
            command="batch.run",
            interruption=exc,
        )
    except UnsupportedImageVariantError as exc:
        exit_with_error(
            as_json=as_json,
            command="batch.run",
            code=exc.code,
            message=str(exc),
            exit_code=2,
            details={"variant": exc.variant},
        )
    except (JobJournalError, ManifestError, OSError, ValueError) as exc:
        exit_with_error(
            as_json=as_json,
            command="batch.run",
            code="batch.configuration",
            message=str(exc),
            exit_code=2,
        )
    except (RunExecutionError, RuntimeError) as exc:
        reraise_controlled_cli_exit(exc)
        exit_with_error(
            as_json=as_json,
            command="batch.run",
            code="batch.execution",
            message=str(exc),
            exit_code=1,
        )

    journal = load_job_journal(batch_directory / "job.json")
    paused = bool(journal.transitions and journal.transitions[-1].details.get("control") == "pause")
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
        "paused": paused,
        "resumed": resume is not None,
        "attempts": len(journal.attempts),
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
        emit_machine_result(
            "batch.run",
            result,
            status=(
                MachineResultStatus.PARTIAL if failed or paused else MachineResultStatus.SUCCEEDED
            ),
        )
    else:
        typer.echo(f"Batch:     {record.batch_id}")
        typer.echo(f"Evidence:  {batch_directory}")
        typer.echo(f"Output:    {record.output_directory}")
        typer.echo(
            f"Delivery:  {record.delivery_spec.format.value} / {record.delivery_spec.bit_depth}-bit"
        )
        typer.echo(f"Recipe:    {recipe.recipe_id} / {recipe.intent.value} / {recipe.domain.value}")
        typer.echo(f"Geometry:  {record.geometry_request.mode.value}")
        typer.echo(f"Succeeded: {succeeded}")
        typer.echo(f"Failed:    {failed}")
        typer.echo(f"Skipped:   {skipped}")
        if paused:
            typer.echo("Paused:    yes — resume this batch to continue")
    if failed and not paused:
        raise typer.Exit(1)
