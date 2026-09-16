from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Final

import typer

from raster_upscale.batch.geometry import BatchGeometryRequest, build_geometry_request
from raster_upscale.batch.schema import DeliveryFormat
from raster_upscale.conflicts import (
    ConflictPolicy,
    ConflictResolution,
    normalize_conflict_policy,
    resolve_destination,
)
from raster_upscale.contracts.machine import (
    MachineError,
    MachineResultEnvelope,
    MachineResultStatus,
    write_machine_result,
)
from raster_upscale.jobs.cancellation import JobInterrupted
from raster_upscale.jobs.journal import JobJournalError, load_job_journal
from raster_upscale.jobs.schema import RETRYABLE_JOB_STATES, JobFingerprint, JobState
from raster_upscale.planning.preflight import PreflightPlan

_ITEM_ID = re.compile(r"^item-[0-9]{6}$")


def parse_parameters(values: list[str]) -> dict[str, Any]:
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


def parse_item_parameter_flags(values: list[str]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[str]] = {}
    for raw in values:
        item_id, separator, rest = raw.partition(":")
        if not separator or not rest:
            raise ValueError(f"Invalid --item-param '{raw}'; expected item-000001:key=value")
        if _ITEM_ID.fullmatch(item_id) is None:
            raise ValueError(f"Invalid --item-param id '{item_id}'")
        grouped.setdefault(item_id, []).append(rest)
    return {item_id: parse_parameters(params) for item_id, params in grouped.items()}


_ALLOWED_ITEM_SCALES: Final = {2.0, 4.0}


def parse_item_geometry_flags(values: list[str]) -> dict[str, BatchGeometryRequest]:
    grouped: dict[str, list[str]] = {}
    for raw in values:
        item_id, separator, rest = raw.partition(":")
        if not separator or not rest:
            raise ValueError(f"Invalid --item-geometry '{raw}'; expected item-000001:scale=4")
        if _ITEM_ID.fullmatch(item_id) is None:
            raise ValueError(f"Invalid --item-geometry id '{item_id}'")
        grouped.setdefault(item_id, []).append(rest)
    overlays: dict[str, BatchGeometryRequest] = {}
    for item_id, params in grouped.items():
        fields = parse_parameters(params)
        if set(fields) != {"scale"}:
            raise ValueError(
                f"Invalid --item-geometry for {item_id}; only scale=2 or scale=4 is admitted"
            )
        scale = fields["scale"]
        try:
            numeric = float(scale)
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"Invalid --item-geometry scale for {item_id}; expected 2 or 4"
            ) from error
        if numeric not in _ALLOWED_ITEM_SCALES:
            raise ValueError(f"Invalid --item-geometry scale for {item_id}; expected 2 or 4")
        overlays[item_id] = build_geometry_request(
            scale=numeric,
            width=None,
            height=None,
            long_edge=None,
            megapixels=None,
            physical_width=None,
            physical_height=None,
            physical_unit=None,
            ppi=None,
            restore_1x=False,
        )
    return overlays


_ALLOWED_ITEM_FORMATS: Final = {member.value for member in DeliveryFormat}


def parse_item_format_flags(values: list[str]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[str]] = {}
    for raw in values:
        item_id, separator, rest = raw.partition(":")
        if not separator or not rest:
            raise ValueError(f"Invalid --item-format '{raw}'; expected item-000001:format=jpeg")
        if _ITEM_ID.fullmatch(item_id) is None:
            raise ValueError(f"Invalid --item-format id '{item_id}'")
        grouped.setdefault(item_id, []).append(rest)
    overlays: dict[str, dict[str, Any]] = {}
    for item_id, params in grouped.items():
        fields = parse_parameters(params)
        extra = set(fields) - {"format", "quality"}
        if extra or "format" not in fields:
            raise ValueError(
                f"Invalid --item-format for {item_id}; expected format=png|jpeg|webp|tiff"
            )
        raw_format = fields["format"]
        if not isinstance(raw_format, str) or raw_format not in _ALLOWED_ITEM_FORMATS:
            raise ValueError(
                f"Invalid --item-format for {item_id}; expected format=png|jpeg|webp|tiff"
            )
        overlay: dict[str, Any] = {"format": DeliveryFormat(raw_format)}
        if "quality" in fields:
            overlay["quality"] = fields["quality"]
        overlays[item_id] = overlay
    return overlays


def parse_item_model_flags(values: list[str]) -> dict[str, str]:
    overlays: dict[str, str] = {}
    for raw in values:
        item_id, separator, rest = raw.partition(":")
        if not separator or not rest:
            raise ValueError(f"Invalid --item-model '{raw}'; expected item-000001:model=lanczos")
        if _ITEM_ID.fullmatch(item_id) is None:
            raise ValueError(f"Invalid --item-model id '{item_id}'")
        fields = parse_parameters([rest])
        if set(fields) != {"model"}:
            raise ValueError(f"Invalid --item-model for {item_id}; expected model=<id>")
        model_id = fields["model"]
        if not isinstance(model_id, str) or not model_id:
            raise ValueError(f"Invalid --item-model for {item_id}; expected model=<id>")
        if item_id in overlays:
            raise ValueError(f"Duplicate --item-model for {item_id}")
        overlays[item_id] = model_id
    return overlays


def parse_item_order_flags(values: list[str]) -> list[str] | None:
    if not values:
        return None
    parsed: list[str] = []
    for raw in values:
        for part in raw.split(","):
            item_id = part.strip()
            if not item_id:
                continue
            if _ITEM_ID.fullmatch(item_id) is None:
                raise ValueError(f"Invalid --item-order id '{item_id}'")
            parsed.append(item_id)
    if not parsed:
        return None
    if len(parsed) != len(set(parsed)):
        raise ValueError("Duplicate --item-order ids")
    return parsed


def emit_machine_result(
    command: str,
    result: dict[str, Any],
    *,
    status: MachineResultStatus = MachineResultStatus.SUCCEEDED,
) -> None:
    write_machine_result(
        sys.stdout,
        MachineResultEnvelope(command=command, status=status, result=result),
    )


def reraise_controlled_cli_exit(exc: BaseException) -> None:
    """Keep an already-serialized Typer/Click exit unique.

    Installed Click ``Exit`` subclasses ``RuntimeError``. A broad execution
    handler around ``handle_preflight`` would otherwise emit a second machine
    envelope and replace the documented configuration exit code.
    """
    if isinstance(exc, typer.Exit):
        raise


def exit_with_error(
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


def exit_interrupted(
    *,
    as_json: bool,
    command: str,
    interruption: JobInterrupted,
) -> None:
    exit_with_error(
        as_json=as_json,
        command=command,
        code=f"{command}.interrupted",
        message=str(interruption),
        details={"source": interruption.source, **interruption.details},
        retryable=True,
        exit_code=130,
    )


def handle_preflight(
    plan: PreflightPlan,
    *,
    as_json: bool,
    dry_run: bool,
    extras: dict[str, Any] | None = None,
) -> bool:
    payload = {"dry_run": dry_run, "plan": plan.model_dump(mode="json")}
    if extras:
        payload.update(extras)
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
        emit_machine_result(plan.command, payload)
    else:
        typer.echo(f"Plan: {plan.plan_hash}")
        for check in plan.checks:
            typer.echo(f"  {check.status.value:<7} {check.code}: {check.detail}")
        typer.echo("Dry-run only; no files were written and no model was loaded.")
    return True


def resolve_cli_conflict(
    destination: Path,
    policy: ConflictPolicy,
    *,
    overwrite: bool,
) -> ConflictResolution:
    effective = normalize_conflict_policy(policy, legacy_overwrite=overwrite)
    return resolve_destination(destination, policy=effective)


def validate_resume_job(path: Path, fingerprint: JobFingerprint) -> None:
    record = load_job_journal(path)
    if record.fingerprint != fingerprint:
        raise JobJournalError(
            "resume fingerprint differs from the journal; inputs, parameters, destination "
            "or protocol changed"
        )
    if record.state is not JobState.RUNNING and record.state not in RETRYABLE_JOB_STATES:
        raise JobJournalError(f"job in state {record.state.value!r} cannot be resumed")
