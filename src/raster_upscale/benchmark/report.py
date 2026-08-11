# ruff: noqa: E501
from __future__ import annotations

import html
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any

from raster_upscale.benchmark.schema import BenchmarkSessionRecord, CaseBenchmarkStatus
from raster_upscale.metrics.registry import default_metric_registry
from raster_upscale.runs.schema import RunRecord

_REGISTRY = default_metric_registry()
_REPORT_PROFILE = _REGISTRY.profile("benchmark-core-v1")
_METRIC_COLUMNS = tuple(
    (
        item.metric_id,
        _REGISTRY.metric(item.metric_id).display_label,
        _REGISTRY.metric(item.metric_id).display_digits,
    )
    for item in _REPORT_PROFILE.metrics
    if item.display and item.metric_id != "total_seconds"
)


def build_benchmark_report(
    session_directory: Path,
    session: BenchmarkSessionRecord,
) -> Path:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for result in session.results:
        item: dict[str, Any] = {"result": result, "run": None, "directory": None}
        if result.run_directory:
            run_directory = session_directory / result.run_directory
            run_path = run_directory / "run.json"
            item["directory"] = run_directory
            if run_path.is_file():
                item["run"] = RunRecord.model_validate_json(
                    run_path.read_text(encoding="utf-8")
                )
        grouped[result.family].append(item)

    summary_rows = [
        _family_summary(family, items) for family, items in sorted(grouped.items())
    ]
    sections = [
        _render_family(session_directory, family, items)
        for family, items in sorted(grouped.items())
    ]
    succeeded = sum(
        result.status is CaseBenchmarkStatus.SUCCEEDED for result in session.results
    )
    failed = len(session.results) - succeeded
    metric_headers = "".join(
        f"<th>{html.escape(label)}</th>" for _, label, _ in _METRIC_COLUMNS
    )
    manifest_json = html.escape(
        json.dumps(session.model_dump(mode="json"), indent=2, ensure_ascii=False)
    )
    shared_load = session.model_session.get("load_seconds")
    shared_load_label = f"{float(shared_load):.3f} s" if shared_load is not None else "—"
    reuse_count = session.model_session.get("reuse_count", 0)
    document = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(session.model_id)} · benchmark {html.escape(session.session_id)}</title>
<style>
:root{{--bg:#0d0f12;--panel:#15181d;--muted:#9aa3af;--text:#f3f4f6;--line:#2b3038;--accent:#e3b341;--ok:#87c38f;--bad:#e98787}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);font:14px/1.48 system-ui,-apple-system,Segoe UI,sans-serif}}
main{{max-width:1560px;margin:auto;padding:32px}}h1{{font-size:30px;margin:0 0 6px}}h2{{font-size:22px;margin:38px 0 14px}}h3{{font-size:16px;margin:0}}
p{{color:var(--muted)}}code,pre{{font-family:ui-monospace,SFMono-Regular,Consolas,monospace}}.lede{{margin-top:0}}
.facts{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:22px 0}}
.fact,.card,.table-wrap{{background:var(--panel);border:1px solid var(--line);border-radius:10px}}.fact{{padding:14px}}.fact b{{display:block;font-size:18px}}.fact span{{color:var(--muted)}}
.table-wrap{{overflow:auto}}table{{width:100%;border-collapse:collapse}}th,td{{padding:10px 12px;text-align:left;border-bottom:1px solid var(--line);white-space:nowrap}}th{{color:var(--muted);font-weight:600}}tr:last-child td{{border-bottom:0}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(410px,1fr));gap:14px}}.card{{overflow:hidden}}
.card>header{{padding:12px 14px;border-bottom:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;gap:8px}}
.images{{display:grid;grid-template-columns:repeat(3,1fr);background:#08090b}}.images figure,.roi-images figure{{margin:0;padding:8px;min-width:0}}
.images img{{width:100%;height:165px;object-fit:contain;display:block;background:#111}}figcaption{{color:var(--muted);font-size:11px;margin-top:5px;text-transform:uppercase;letter-spacing:.05em}}
.metrics{{padding:12px 14px;display:grid;grid-template-columns:repeat(3,1fr);gap:8px}}.metric b{{display:block}}.metric span{{color:var(--muted);font-size:11px}}
.meta{{padding:0 14px 14px;color:var(--muted);font-size:12px}}a{{color:var(--accent);text-decoration:none}}a:hover{{text-decoration:underline}}.ok{{color:var(--ok)}}.bad{{color:var(--bad)}}
.rois{{margin:0 14px 14px;border-top:1px solid var(--line);padding-top:10px}}.rois summary{{cursor:pointer;color:var(--accent)}}
.roi-block{{margin-top:10px}}.roi-label{{font-size:12px;color:var(--muted);margin-bottom:6px}}.roi-images{{display:grid;grid-template-columns:repeat(3,1fr);gap:1px;background:#08090b}}
.roi-images img{{width:100%;height:105px;object-fit:contain;display:block;background:#111}}details.session{{margin-top:28px}}pre{{white-space:pre-wrap;word-break:break-word;color:var(--muted)}}
@media(max-width:620px){{main{{padding:20px}}.grid{{grid-template-columns:1fr}}.images{{grid-template-columns:1fr}}.images img{{height:auto}}}}
</style>
</head>
<body><main>
<h1>Raster_Upscale benchmark</h1>
<p class="lede">{html.escape(session.model_id)} · {html.escape(session.session_id)}</p>
<section class="facts">
<div class="fact"><b>{len(session.results)}</b><span>cases</span></div>
<div class="fact"><b class="ok">{succeeded}</b><span>succeeded</span></div>
<div class="fact"><b class="bad">{failed}</b><span>failed</span></div>
<div class="fact"><b>{html.escape(session.device)}</b><span>device</span></div>
<div class="fact"><b>{html.escape(session.dtype)}</b><span>dtype</span></div>
<div class="fact"><b>{html.escape(session.reproducibility_status)}</b><span>reproducibility</span></div>
<div class="fact"><b>{shared_load_label}</b><span>shared model load</span></div>
<div class="fact"><b>{reuse_count}</b><span>model uses</span></div>
</section>
<h2>Family summary</h2>
<div class="table-wrap"><table><thead><tr><th>Family</th><th>Success</th><th>Mean time</th>{metric_headers}</tr></thead><tbody>{''.join(summary_rows)}</tbody></table></div>
{''.join(sections)}
<details class="session"><summary>Complete session manifest</summary><pre>{manifest_json}</pre></details>
</main></body></html>"""
    destination = session_directory / "report.html"
    destination.write_text(document, encoding="utf-8")
    return destination


def _family_summary(family: str, items: list[dict[str, Any]]) -> str:
    successful = [
        item
        for item in items
        if item["result"].status is CaseBenchmarkStatus.SUCCEEDED
    ]
    times = [
        item["result"].total_seconds
        for item in successful
        if item["result"].total_seconds is not None
    ]
    cells = [
        f"<td>{html.escape(family)}</td>",
        f"<td>{len(successful)}/{len(items)}</td>",
        f"<td>{_format_mean(times, 3, ' s')}</td>",
    ]
    for key, _, digits in _METRIC_COLUMNS:
        values = [
            float(item["result"].quality_metrics[key])
            for item in successful
            if key in item["result"].quality_metrics
        ]
        cells.append(f"<td>{_format_mean(values, digits)}</td>")
    return f"<tr>{''.join(cells)}</tr>"


def _render_family(
    session_directory: Path,
    family: str,
    items: list[dict[str, Any]],
) -> str:
    cards = [_render_card(session_directory, item) for item in items]
    return (
        f'<section><h2>{html.escape(family)}</h2>'
        f'<div class="grid">{"".join(cards)}</div></section>'
    )


def _render_card(session_directory: Path, item: dict[str, Any]) -> str:
    result = item["result"]
    run: RunRecord | None = item["run"]
    if result.status is CaseBenchmarkStatus.FAILED or run is None:
        return (
            '<article class="card"><header><h3>'
            f"{html.escape(result.case_id)}</h3>"
            '<span class="bad">failed</span></header>'
            f'<div class="meta"><p>{html.escape(result.error or "Missing run manifest")}'
            "</p></div></article>"
        )

    run_directory: Path = item["directory"]
    source = _artifact_uri(session_directory, run_directory, run, "input_preview")
    output = _artifact_uri(session_directory, run_directory, run, "output_preview")
    reference = _artifact_uri(session_directory, run_directory, run, "reference_preview")
    seam_preview = _artifact_uri(
        session_directory, run_directory, run, "seam_analysis_preview"
    )
    report = _relative_uri(
        session_directory,
        run_directory / run.artifacts.get("report", "report.html"),
    )
    metrics = result.quality_metrics
    metric_blocks = []
    for key, label, digits in _METRIC_COLUMNS:
        value = metrics.get(key)
        formatted = f"{float(value):.{digits}f}" if value is not None else "—"
        metric_blocks.append(
            f'<div class="metric"><b>{formatted}</b>'
            f"<span>{html.escape(label)}</span></div>"
        )
    total = (
        f"{result.total_seconds:.3f} s"
        if result.total_seconds is not None
        else "—"
    )
    reference_figure = (
        f'<figure><img loading="lazy" src="{reference}" alt="Ground-truth reference">'
        "<figcaption>reference</figcaption></figure>"
        if reference
        else ""
    )
    seam_figure = (
        f'<figure><img loading="lazy" src="{seam_preview}" alt="Tile seam diagnostics">'
        "<figcaption>seam diagnostic</figcaption></figure>"
        if seam_preview
        else ""
    )
    roi_markup = _render_rois(session_directory, run_directory, run)
    return f"""<article class="card">
<header><h3>{html.escape(result.case_id)}</h3><a href="{report}">run report</a></header>
<div class="images">
<figure><img loading="lazy" src="{source}" alt="Degraded source"><figcaption>input</figcaption></figure>
<figure><img loading="lazy" src="{output}" alt="Upscaled output"><figcaption>output</figcaption></figure>
{reference_figure}
{seam_figure}
</div>
<div class="metrics">{''.join(metric_blocks)}</div>
<div class="meta">total {total} · run {html.escape(run.run_id)}</div>
{roi_markup}
</article>"""


def _render_rois(
    session_directory: Path,
    run_directory: Path,
    run: RunRecord,
) -> str:
    blocks: list[str] = []
    for roi in run.context.get("rois", []):
        if not isinstance(roi, dict) or "id" not in roi:
            continue
        roi_id = str(roi["id"])
        prefix = f"roi_{roi_id}"
        required = (
            f"{prefix}_output",
            f"{prefix}_reference",
            f"{prefix}_difference",
        )
        if not all(key in run.artifacts for key in required):
            continue
        output = _artifact_uri(
            session_directory, run_directory, run, f"{prefix}_output"
        )
        reference = _artifact_uri(
            session_directory, run_directory, run, f"{prefix}_reference"
        )
        difference = _artifact_uri(
            session_directory, run_directory, run, f"{prefix}_difference"
        )
        label = html.escape(str(roi.get("label") or roi_id))
        blocks.append(
            f'<div class="roi-block"><div class="roi-label">{label}</div>'
            '<div class="roi-images">'
            f'<figure><img loading="lazy" src="{output}" alt="ROI output">'
            "<figcaption>output</figcaption></figure>"
            f'<figure><img loading="lazy" src="{reference}" alt="ROI reference">'
            "<figcaption>reference</figcaption></figure>"
            f'<figure><img loading="lazy" src="{difference}" alt="ROI difference">'
            "<figcaption>difference</figcaption></figure></div></div>"
        )
    if not blocks:
        return ""
    return (
        '<details class="rois"><summary>Fixed regions of interest</summary>'
        f"{''.join(blocks)}</details>"
    )


def _artifact_uri(
    session_directory: Path,
    run_directory: Path,
    run: RunRecord,
    key: str,
) -> str:
    relative = run.artifacts.get(key)
    if not relative:
        return ""
    return _relative_uri(session_directory, run_directory / relative)


def _relative_uri(root: Path, target: Path) -> str:
    return target.resolve().relative_to(root.resolve()).as_posix()


def _format_mean(values: list[float], digits: int, suffix: str = "") -> str:
    if not values:
        return "—"
    return f"{mean(values):.{digits}f}{suffix}"
