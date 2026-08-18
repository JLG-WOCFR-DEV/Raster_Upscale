from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from raster_upscale.benchmark.schema import (
    CaseBenchmarkRecord,
    CaseBenchmarkStatus,
)
from raster_upscale.metrics.analysis import append_profile_markdown, attach_profile_analysis
from raster_upscale.runs.schema import RunRecord, RunStatus
from raster_upscale.storage import write_json_atomic, write_text_atomic


class RankingSessionIndex(BaseModel):
    """Typed projection shared by current and historical benchmark sessions."""

    model_config = ConfigDict(extra="ignore")

    schema_version: int | None = Field(default=None, ge=1, le=6)
    document_type: Literal["benchmark-session"] = "benchmark-session"
    session_id: str
    model_id: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    results: list[CaseBenchmarkRecord] = Field(default_factory=list)


@dataclass(frozen=True)
class RankedRun:
    session: RankingSessionIndex
    result: CaseBenchmarkRecord
    run: RunRecord
    session_directory: Path
    run_directory: Path
    label: str
    case_id: str
    family: str

    def resolve_artifact(self, relative_path: str) -> Path:
        """Resolve a declared artifact without allowing it to escape its run."""
        candidate = (self.run_directory / relative_path).resolve()
        try:
            candidate.relative_to(self.run_directory)
        except ValueError as exc:
            raise ValueError(f"run {self.run.run_id!r} artifact escapes its run directory") from exc
        return candidate


def session_label(session: RankingSessionIndex) -> str:
    quantize_bits = session.parameters.get("quantize_bits")
    suffix = session.session_id[-8:]
    base = (
        f"{session.model_id}-q{quantize_bits}"
        if session.model_id.startswith("mflux") and quantize_bits is not None
        else session.model_id
    )
    return f"{base}@{suffix}" if suffix else base


def load_ranked_runs(
    session_directory: Path,
    *,
    families: set[str] | None = None,
) -> list[RankedRun]:
    root = session_directory.expanduser().resolve()
    session = RankingSessionIndex.model_validate_json(
        (root / "session.json").read_text(encoding="utf-8")
    )
    label = session_label(session)
    ranked: list[RankedRun] = []
    for result in session.results:
        if result.status is not CaseBenchmarkStatus.SUCCEEDED:
            continue
        if not result.run_directory or not result.run_id:
            raise ValueError(f"successful session result {result.case_id!r} has no run identity")
        run_directory = (root / result.run_directory).resolve()
        try:
            run_directory.relative_to(root)
        except ValueError as exc:
            raise ValueError(
                f"session result {result.case_id!r} escapes its session directory"
            ) from exc
        run = RunRecord.model_validate_json(
            (run_directory / "run.json").read_text(encoding="utf-8")
        )
        if run.status is not RunStatus.SUCCEEDED or run.run_id != result.run_id:
            raise ValueError(
                f"session result {result.case_id!r} disagrees with its run status or id"
            )
        case_id = str(run.context.get("case_id") or "")
        family = str(run.context.get("family") or "")
        if not case_id or not family:
            raise ValueError(f"run {run.run_id!r} has no benchmark case/family context")
        if case_id != result.case_id or family != result.family:
            raise ValueError(
                f"session result {result.case_id!r} disagrees with run case/family context"
            )
        if run.request.model_id != session.model_id:
            raise ValueError(
                f"run {run.run_id!r} model differs from session {session.session_id!r}"
            )
        if families is not None and family not in families:
            continue
        ranked.append(
            RankedRun(
                session=session,
                result=result,
                run=run,
                session_directory=root,
                run_directory=run_directory,
                label=label,
                case_id=case_id,
                family=family,
            )
        )
    return ranked


def mean_metric(rows: Iterable[dict[str, Any]], key: str) -> float | None:
    values = [float(row[key]) for row in rows if row.get(key) is not None]
    return sum(values) / len(values) if values else None


def pairwise_wins(
    rows: Sequence[dict[str, Any]],
    *,
    metric: str,
    identity: Sequence[str],
    direction: Literal["lower", "higher"],
    include_empty: bool = False,
    labels: Sequence[str] | None = None,
    metric_label: str | None = None,
) -> list[dict[str, Any]]:
    eligible = [row for row in rows if row.get(metric) is not None]
    resolved_labels = sorted(labels or {str(row["label"]) for row in eligible})
    shared: dict[tuple[str, ...], dict[str, float]] = {}
    for row in eligible:
        key = tuple(str(row[field]) for field in identity)
        shared.setdefault(key, {})[str(row["label"])] = float(row[metric])

    pairwise: list[dict[str, Any]] = []
    for index, first in enumerate(resolved_labels):
        for second in resolved_labels[index + 1 :]:
            first_wins = second_wins = ties = 0
            for scores in shared.values():
                if first not in scores or second not in scores:
                    continue
                first_score, second_score = scores[first], scores[second]
                if first_score == second_score:
                    ties += 1
                elif (
                    first_score < second_score
                    if direction == "lower"
                    else first_score > second_score
                ):
                    first_wins += 1
                else:
                    second_wins += 1
            total = first_wins + second_wins + ties
            if not total and not include_empty:
                continue
            item: dict[str, Any] = {
                "a": first,
                "b": second,
                "a_wins": first_wins,
                "b_wins": second_wins,
                "ties": ties,
                "n": total,
            }
            if metric_label is not None:
                item["metric"] = metric_label
                item = {
                    "a": item.pop("a"),
                    "b": item.pop("b"),
                    "metric": item.pop("metric"),
                    **item,
                }
            pairwise.append(item)
    return pairwise


def write_ranking_artifacts(
    output_directory: Path,
    *,
    stem: str,
    report: dict[str, Any],
    rows: list[dict[str, Any]],
    markdown: str,
    fieldnames: Sequence[str] | None = None,
) -> Path:
    output = output_directory.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    attach_profile_analysis(report, rows)
    markdown = append_profile_markdown(markdown, report)
    write_json_atomic(output / f"{stem}.json", report)
    if rows:
        columns = list(fieldnames or sorted({key for row in rows for key in row}))
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(
            buffer,
            fieldnames=columns,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)
        write_text_atomic(output / f"{stem}.csv", buffer.getvalue())
    markdown_path = output / f"{stem}.md"
    write_text_atomic(markdown_path, markdown.rstrip("\n") + "\n")
    return markdown_path
