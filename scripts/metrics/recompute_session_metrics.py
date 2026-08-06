#!/usr/bin/env python3
"""Recompute reference metrics (PSNR/SSIM/optional LPIPS) for an existing session.

Does not re-run inference. Updates each run.json quality_metrics in place and
rewrites session summary exports when possible.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from raster_upscale.benchmark.schema import BenchmarkSessionRecord, CaseBenchmarkStatus
from raster_upscale.benchmark.summary import write_benchmark_exports
from raster_upscale.metrics.ocr import compute_ocr_consistency_metrics, get_default_ocr_engine
from raster_upscale.metrics.redgradation import compute_redgradation_metrics
from raster_upscale.metrics.reference import compute_reference_metrics
from raster_upscale.metrics.text import compute_text_structure_metrics
from raster_upscale.runs.schema import RunRecord, RunStatus

_OCR_FAMILIES = frozenset({"text-ui-document", "technical", "french-text"})
_TEXT_FAMILIES = frozenset({"text-ui-document", "technical", "french-text"})


def recompute_session(
    session_directory: Path,
    *,
    include_lpips: bool,
    include_text: bool,
    include_ocr: bool,
    ocr_all: bool = False,
    include_redgradation: bool = False,
    preserve_existing_reference: bool = False,
) -> int:
    session_path = session_directory / "session.json"
    session = BenchmarkSessionRecord.model_validate_json(
        session_path.read_text(encoding="utf-8")
    )
    updated = 0
    for result in session.results:
        if result.status is not CaseBenchmarkStatus.SUCCEEDED or not result.run_directory:
            continue
        run_directory = session_directory / result.run_directory
        run_path = run_directory / "run.json"
        run = RunRecord.model_validate_json(run_path.read_text(encoding="utf-8"))
        if run.status is not RunStatus.SUCCEEDED:
            continue
        if "output" not in run.artifacts or "reference_normalized" not in run.artifacts:
            continue
        output = run_directory / run.artifacts["output"]
        reference = run_directory / run.artifacts["reference_normalized"]
        metrics: dict[str, object] = {}
        if preserve_existing_reference and run.quality_metrics:
            # Additive mode: only append requested optional metrics.
            pass
        else:
            metrics.update(
                compute_reference_metrics(
                    output,
                    reference,
                    include_lpips=include_lpips,
                )
            )
        if include_lpips and preserve_existing_reference:
            metrics.update(
                compute_reference_metrics(
                    output,
                    reference,
                    include_lpips=True,
                )
            )
        family = str((run.context or {}).get("family") or result.get("family") or "")
        if include_text and family in _TEXT_FAMILIES:
            metrics.update(compute_text_structure_metrics(output, reference))
        if include_ocr and (ocr_all or family in _OCR_FAMILIES):
            try:
                engine = get_default_ocr_engine()
                metrics.update(
                    compute_ocr_consistency_metrics(
                        output,
                        reference,
                        engine=engine,
                    )
                )
            except Exception as exc:
                metrics["ocr_error"] = f"{type(exc).__name__}: {exc}"
        if include_redgradation:
            input_rel = run.artifacts.get("input_normalized") or run.artifacts.get("input")
            if input_rel:
                try:
                    metrics.update(
                        compute_redgradation_metrics(
                            output,
                            run_directory / input_rel,
                            reference_path=reference,
                        )
                    )
                except Exception as exc:
                    metrics["redgrad_error"] = f"{type(exc).__name__}: {exc}"
        # Preserve non-reference keys such as ROI aggregates / seam diagnostics.
        for key, value in metrics.items():
            run.quality_metrics[key] = value
        # Drop ROI scalar aggregates that depend only on full-frame metrics stay.
        run_path.write_text(
            json.dumps(run.model_dump(mode="json"), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        # Keep transcripts in run.json only; session aggregates stay numeric/short.
        result.quality_metrics = {
            key: value
            for key, value in run.quality_metrics.items()
            if not isinstance(value, (dict, list))
            and not key.startswith("ocr_reference_text")
            and not key.startswith("ocr_output_text")
        }
        result.total_seconds = run.timings.total_seconds
        updated += 1

    session_path.write_text(
        json.dumps(session.model_dump(mode="json"), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    session.artifacts.update(write_benchmark_exports(session_directory, session))
    session_path.write_text(
        json.dumps(session.model_dump(mode="json"), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return updated


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "session",
        type=Path,
        nargs="+",
        help="Benchmark session directory (one or more)",
    )
    parser.add_argument(
        "--lpips",
        action="store_true",
        help="Include LPIPS/DISTS when optional torch metrics packages are installed",
    )
    parser.add_argument(
        "--text",
        action="store_true",
        help="Add OCR-free text edge/stroke diagnostics for text-ui/technical/french-text",
    )
    parser.add_argument(
        "--ocr",
        action="store_true",
        help="Add PaddleOCR CER/WER consistency metrics (requires .[ocr] or scripts/ocr/setup.sh)",
    )
    parser.add_argument(
        "--ocr-all",
        action="store_true",
        help="With --ocr, run on every case (not only text-ui/technical families)",
    )
    parser.add_argument(
        "--redgradation",
        action="store_true",
        help="Add source-redgradation cycle metrics (downsample output → compare to LR input)",
    )
    parser.add_argument(
        "--additive",
        action="store_true",
        help="Do not recompute base PSNR/SSIM; only append requested optional metrics",
    )
    args = parser.parse_args()
    if args.additive and not (
        args.lpips or args.text or args.ocr or args.ocr_all or args.redgradation
    ):
        print(
            "Nothing to do in --additive mode: pass --lpips/--text/--ocr/--redgradation",
            file=sys.stderr,
        )
        return 2

    total = 0
    failed = 0
    for session_arg in args.session:
        session = session_arg.expanduser().resolve()
        if not (session / "session.json").is_file():
            print(f"Skip (not a session): {session}", file=sys.stderr)
            failed += 1
            continue
        try:
            count = recompute_session(
                session,
                include_lpips=args.lpips,
                include_text=args.text,
                include_ocr=args.ocr or args.ocr_all,
                ocr_all=args.ocr_all,
                include_redgradation=args.redgradation,
                preserve_existing_reference=args.additive,
            )
        except Exception as exc:
            print(f"Failed {session}: {type(exc).__name__}: {exc}", file=sys.stderr)
            failed += 1
            continue
        print(f"Updated {count} run(s) in {session}")
        total += count
    print(f"Total updated runs: {total} · sessions failed: {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
