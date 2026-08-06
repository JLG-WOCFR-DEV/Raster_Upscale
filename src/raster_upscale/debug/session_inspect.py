"""Inspect and compare benchmark sessions for debugging.

Produces structured reports: run health, artifact presence, metric coverage,
worker log tails, and recompute/tooling suggestions. No inference is performed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# Metric families used for coverage diagnostics (not exhaustive of all keys).
_COVERAGE_METRICS: tuple[str, ...] = (
    "reference_psnr_db",
    "reference_ssim",
    "reference_lpips_alex",
    "reference_dists",
    "ocr_cer",
    "ocr_cer_fr",
    "ocr_cer_en",
    "text_edge_mae",
    "redgrad_input_mae_rgb",
    "face_art_index",
    "face_cosine_similarity",
    "seam_boundary_excess_mean",
)

_CORE_ARTIFACTS = ("output", "input_normalized", "report")
_REFERENCE_ARTIFACTS = ("reference_normalized",)

# Worker / adapter messages that are informational, not session defects.
_BENIGN_WARNING_SNIPPETS = (
    "progress",
    "tqdm",
    "it/s",
    "huggingface",
    "tokenizers",
    "userwarning",
    "futurewarning",
    "deprecated",
    "seedvr2 model assets are acquired",
    "preserve the mflux",
    "mflux integer resolution targets the shortest side",
    "final exact-size lanczos correction",
    "alpha channel",  # technical-alpha sentinel often warns by design
    "processed rgb only",
    "alpha was resized separately",
)


def _is_benign_warning(text: str) -> bool:
    lowered = text.lower()
    return any(snippet in lowered for snippet in _BENIGN_WARNING_SNIPPETS)


def _tail_text(path: Path, *, max_chars: int = 1200) -> str | None:
    if not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    text = text.strip()
    if not text:
        return ""
    if len(text) <= max_chars:
        return text
    return "…" + text[-max_chars:]


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _metric_suggestions(coverage: dict[str, dict[str, int]]) -> list[str]:
    suggestions: list[str] = []
    n_ok = max((item.get("present", 0) + item.get("missing", 0) for item in coverage.values()), default=0)
    if n_ok == 0:
        return ["No successful runs to inspect."]

    def missing_ratio(key: str) -> float:
        item = coverage.get(key) or {}
        total = item.get("present", 0) + item.get("missing", 0)
        if total == 0:
            return 1.0
        return item.get("missing", 0) / total

    if missing_ratio("reference_lpips_alex") > 0.5:
        suggestions.append(
            "LPIPS mostly absent — recompute with: "
            "python scripts/metrics/recompute_session_metrics.py SESSION --lpips"
        )
    if missing_ratio("ocr_cer") > 0.5 and missing_ratio("ocr_cer_fr") > 0.5:
        suggestions.append(
            "OCR CER absent — set RASTER_UPSCALE_OCR_PYTHON and recompute with --ocr "
            "(see docs/ocr-paddle.md)"
        )
    if missing_ratio("redgrad_input_mae_rgb") > 0.5:
        suggestions.append(
            "Redgradation metrics absent — recompute with --redgradation "
            "or run scripts/metrics/redgradation_rank_sessions.py"
        )
    text_cov = coverage.get("text_edge_mae") or {}
    if text_cov.get("present", 0) == 0 and (text_cov.get("missing", 0) > 0):
        suggestions.append(
            "Text edge metrics absent — recompute with --text "
            "(applies to text-ui/technical/french-text families)"
        )
    if missing_ratio("face_art_index") >= 1.0:
        suggestions.append(
            "Face-artifact index not stored on runs (ranker-only by default) — "
            "scripts/metrics/face_artifact_rank_sessions.py --family portrait"
        )
    if missing_ratio("face_cosine_similarity") >= 1.0:
        suggestions.append(
            "FaceNet identity not stored — pip install -e '.[face]' then "
            "scripts/metrics/face_rank_sessions.py"
        )
    return suggestions


def inspect_session(
    session_directory: Path,
    *,
    case_id: str | None = None,
    include_log_tails: bool = True,
    log_tail_chars: int = 1200,
) -> dict[str, Any]:
    """Build a debug report for one benchmark session directory."""
    root = session_directory.resolve()
    session_path = root / "session.json"
    report: dict[str, Any] = {
        "schema_version": 1,
        "kind": "session-inspect",
        "path": str(root),
        "ok": False,
        "errors": [],
        "warnings": [],
        "session": {},
        "counts": {},
        "metric_coverage": {},
        "cases": [],
        "suggestions": [],
    }
    if not session_path.is_file():
        report["errors"].append(f"Missing session.json in {root}")
        return report

    try:
        session = _load_json(session_path)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        report["errors"].append(f"Invalid session.json: {exc}")
        return report

    report["session"] = {
        "session_id": session.get("session_id"),
        "model_id": session.get("model_id"),
        "parameters": session.get("parameters") or {},
        "completed_at": session.get("completed_at"),
        "corpus_id": session.get("corpus_id"),
        "device": session.get("device"),
    }

    results = list(session.get("results") or [])
    if case_id:
        results = [r for r in results if str(r.get("case_id")) == case_id]
        if not results:
            report["errors"].append(f"No case matching case_id={case_id!r}")
            return report

    counts = {"succeeded": 0, "failed": 0, "other": 0, "total": len(results)}
    coverage: dict[str, dict[str, int]] = {
        key: {"present": 0, "missing": 0} for key in _COVERAGE_METRICS
    }
    cases: list[dict[str, Any]] = []

    for result in results:
        status = str(result.get("status") or "unknown")
        if status == "succeeded":
            counts["succeeded"] += 1
        elif status == "failed":
            counts["failed"] += 1
        else:
            counts["other"] += 1

        case: dict[str, Any] = {
            "case_id": result.get("case_id"),
            "family": result.get("family"),
            "status": status,
            "error": result.get("error"),
            "run_directory": result.get("run_directory"),
            "total_seconds": result.get("total_seconds"),
            "quality_metric_keys": sorted(
                (result.get("quality_metrics") or {}).keys()
            ),
            "issues": [],
            "artifacts_missing": [],
            "worker_stderr_tail": None,
            "worker_stdout_tail": None,
        }

        qm = result.get("quality_metrics") or {}
        if status == "succeeded":
            for key in _COVERAGE_METRICS:
                if qm.get(key) is not None:
                    coverage[key]["present"] += 1
                else:
                    coverage[key]["missing"] += 1

        run_rel = result.get("run_directory")
        if not run_rel:
            if status == "succeeded":
                case["issues"].append("succeeded but missing run_directory")
            cases.append(case)
            continue

        run_dir = root / run_rel
        run_path = run_dir / "run.json"
        if not run_path.is_file():
            case["issues"].append("missing run.json")
            cases.append(case)
            continue

        try:
            run = _load_json(run_path)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            case["issues"].append(f"invalid run.json: {exc}")
            cases.append(case)
            continue

        artifacts = run.get("artifacts") or {}
        case["run_status"] = run.get("status")
        raw_warnings = [str(w) for w in (run.get("warnings") or [])]
        actionable = [w for w in raw_warnings if not _is_benign_warning(w)]
        case["run_warnings"] = actionable
        case["run_warnings_benign_count"] = len(raw_warnings) - len(actionable)
        case["adapter_metrics_keys"] = sorted((run.get("adapter_metrics") or {}).keys())
        # Prefer run-level quality metrics (may be richer than session aggregate).
        run_qm = run.get("quality_metrics") or {}
        case["quality_metric_keys"] = sorted(run_qm.keys())
        case["quality_metrics_sample"] = {
            key: run_qm[key]
            for key in (
                "reference_psnr_db",
                "reference_ssim",
                "reference_lpips_alex",
                "ocr_cer",
                "redgrad_input_mae_rgb",
                "face_art_index",
            )
            if key in run_qm
        }

        for key in _CORE_ARTIFACTS:
            rel = artifacts.get(key)
            if not rel or not (run_dir / rel).is_file():
                case["artifacts_missing"].append(key)
        if any(k in artifacts for k in _REFERENCE_ARTIFACTS) or run.get("reference"):
            for key in _REFERENCE_ARTIFACTS:
                rel = artifacts.get(key)
                if not rel or not (run_dir / rel).is_file():
                    case["artifacts_missing"].append(key)

        # Log tails only for failures by default noise control; always if requested
        # via include_log_tails=True for failed, or any case when --case is set.
        want_logs = include_log_tails and (
            status == "failed" or case_id is not None
        )
        if want_logs:
            for art_key, field in (
                ("worker_stderr", "worker_stderr_tail"),
                ("worker_stdout", "worker_stdout_tail"),
            ):
                rel = artifacts.get(art_key)
                if rel:
                    case[field] = _tail_text(run_dir / rel, max_chars=log_tail_chars)

        if status == "failed" and not case.get("error"):
            case["error"] = run.get("error") or run.get("failure_reason")

        if case["artifacts_missing"]:
            case["issues"].append(
                "missing artifacts: " + ", ".join(case["artifacts_missing"])
            )
        if case["run_warnings"]:
            case["issues"].append(f"{len(case['run_warnings'])} run warning(s)")

        cases.append(case)

    report["counts"] = counts
    report["metric_coverage"] = coverage
    report["cases"] = cases
    report["suggestions"] = _metric_suggestions(coverage)

    # Session-level issues
    if counts["failed"]:
        report["warnings"].append(f"{counts['failed']} failed case(s)")
    if not session.get("completed_at"):
        report["warnings"].append("session has no completed_at")
    n_issue = sum(1 for c in cases if c.get("issues"))
    if n_issue:
        report["warnings"].append(f"{n_issue} case(s) with artifact/warning issues")

    report["ok"] = not report["errors"] and counts["failed"] == 0
    return report


def compare_sessions(
    left_directory: Path,
    right_directory: Path,
    *,
    metrics: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Pair cases present in both sessions and diff selected quality metrics."""
    left = inspect_session(left_directory, include_log_tails=False)
    right = inspect_session(right_directory, include_log_tails=False)
    metric_keys = metrics or (
        "reference_psnr_db",
        "reference_ssim",
        "reference_lpips_alex",
        "ocr_cer",
        "redgrad_input_mae_rgb",
    )

    def case_map(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
        mapping: dict[str, dict[str, Any]] = {}
        root = Path(report["path"])
        session = _load_json(root / "session.json") if (root / "session.json").is_file() else {}
        for result in session.get("results") or []:
            cid = str(result.get("case_id"))
            mapping[cid] = {
                "status": result.get("status"),
                "family": result.get("family"),
                "quality_metrics": dict(result.get("quality_metrics") or {}),
            }
            # Prefer run.json metrics when available
            run_rel = result.get("run_directory")
            if run_rel and (root / run_rel / "run.json").is_file():
                try:
                    run = _load_json(root / run_rel / "run.json")
                    mapping[cid]["quality_metrics"] = dict(run.get("quality_metrics") or {})
                except (OSError, json.JSONDecodeError, ValueError):
                    pass
        return mapping

    left_cases = case_map(left) if not left["errors"] else {}
    right_cases = case_map(right) if not right["errors"] else {}
    shared = sorted(set(left_cases) & set(right_cases))
    only_left = sorted(set(left_cases) - set(right_cases))
    only_right = sorted(set(right_cases) - set(left_cases))

    rows: list[dict[str, Any]] = []
    for cid in shared:
        lq = left_cases[cid]["quality_metrics"]
        rq = right_cases[cid]["quality_metrics"]
        deltas: dict[str, Any] = {}
        for key in metric_keys:
            lv, rv = lq.get(key), rq.get(key)
            if isinstance(lv, (int, float)) and isinstance(rv, (int, float)):
                deltas[key] = {
                    "left": lv,
                    "right": rv,
                    "delta_right_minus_left": float(rv) - float(lv),
                }
            else:
                deltas[key] = {"left": lv, "right": rv, "delta_right_minus_left": None}
        rows.append(
            {
                "case_id": cid,
                "family": left_cases[cid].get("family") or right_cases[cid].get("family"),
                "left_status": left_cases[cid].get("status"),
                "right_status": right_cases[cid].get("status"),
                "metrics": deltas,
            }
        )

    return {
        "schema_version": 1,
        "kind": "session-compare",
        "left": {
            "path": str(left_directory.resolve()),
            "session_id": left.get("session", {}).get("session_id"),
            "model_id": left.get("session", {}).get("model_id"),
            "ok": left.get("ok"),
        },
        "right": {
            "path": str(right_directory.resolve()),
            "session_id": right.get("session", {}).get("session_id"),
            "model_id": right.get("session", {}).get("model_id"),
            "ok": right.get("ok"),
        },
        "metric_keys": list(metric_keys),
        "shared_cases": len(shared),
        "only_left": only_left,
        "only_right": only_right,
        "rows": rows,
        "left_errors": left.get("errors") or [],
        "right_errors": right.get("errors") or [],
    }


def format_inspect_text(report: dict[str, Any]) -> str:
    lines: list[str] = []
    session = report.get("session") or {}
    counts = report.get("counts") or {}
    lines.append(f"Session inspect · {report.get('path')}")
    lines.append(
        f"  id={session.get('session_id')}  model={session.get('model_id')}  "
        f"ok={report.get('ok')}"
    )
    lines.append(
        f"  cases: {counts.get('succeeded', 0)} ok / {counts.get('failed', 0)} failed / "
        f"{counts.get('total', 0)} total"
    )
    if report.get("errors"):
        lines.append("Errors:")
        for item in report["errors"]:
            lines.append(f"  - {item}")
    if report.get("warnings"):
        lines.append("Warnings:")
        for item in report["warnings"]:
            lines.append(f"  - {item}")

    lines.append("Metric coverage (successful runs):")
    for key, item in (report.get("metric_coverage") or {}).items():
        present = item.get("present", 0)
        missing = item.get("missing", 0)
        total = present + missing
        if total == 0:
            continue
        if present == 0 and missing > 0:
            mark = "absent"
        elif missing == 0:
            mark = "full"
        else:
            mark = f"{present}/{total}"
        lines.append(f"  {key:<28} {mark}")

    problem_cases = [
        c
        for c in report.get("cases") or []
        if c.get("status") == "failed" or c.get("issues")
    ]
    if problem_cases:
        lines.append(f"Cases with issues ({len(problem_cases)}):")
        for case in problem_cases[:20]:
            lines.append(
                f"  - {case.get('case_id')} [{case.get('status')}] "
                f"{'; '.join(case.get('issues') or []) or case.get('error') or ''}"
            )
            if case.get("worker_stderr_tail"):
                tail = case["worker_stderr_tail"].replace("\n", " ")[:200]
                lines.append(f"      stderr: {tail}")

    if report.get("suggestions"):
        lines.append("Suggestions:")
        for item in report["suggestions"]:
            lines.append(f"  • {item}")
    return "\n".join(lines) + "\n"


def format_compare_text(report: dict[str, Any]) -> str:
    lines = [
        "Session compare",
        f"  left:  {report['left'].get('model_id')} @ {report['left'].get('session_id')}",
        f"         {report['left'].get('path')}",
        f"  right: {report['right'].get('model_id')} @ {report['right'].get('session_id')}",
        f"         {report['right'].get('path')}",
        f"  shared cases: {report.get('shared_cases', 0)}",
    ]
    if report.get("only_left"):
        lines.append(f"  only left:  {', '.join(report['only_left'][:12])}")
    if report.get("only_right"):
        lines.append(f"  only right: {', '.join(report['only_right'][:12])}")

    keys = report.get("metric_keys") or []
    for row in report.get("rows") or []:
        parts = [f"{row['case_id']}"]
        for key in keys:
            cell = (row.get("metrics") or {}).get(key) or {}
            delta = cell.get("delta_right_minus_left")
            if delta is None:
                continue
            parts.append(f"{key} Δ={delta:+.4g}")
        if len(parts) > 1:
            lines.append("  " + " · ".join(parts))
    return "\n".join(lines) + "\n"
