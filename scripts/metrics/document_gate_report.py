#!/usr/bin/env python3
"""Build the stratified document gate. Refuses a global aggregate."""

from __future__ import annotations

import argparse
from pathlib import Path

from raster_upscale.metrics.document_gate import (
    DocumentGateError,
    build_document_gate,
    render_document_gate_markdown,
)
from raster_upscale.storage import write_json_atomic, write_text_atomic


def _parse_source(value: str) -> dict[str, str]:
    # language=en,ocr=paddle,kind=real,path=...
    parts = {}
    for chunk in value.split(","):
        if "=" not in chunk:
            raise DocumentGateError(f"source fragment must be key=value: {chunk!r}")
        key, raw = chunk.split("=", 1)
        parts[key.strip()] = raw.strip()
    required = {"language", "ocr", "path"}
    missing = required - set(parts)
    if missing:
        raise DocumentGateError(f"source missing {sorted(missing)}")
    parts.setdefault("kind", "real")
    return parts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        action="append",
        required=True,
        help="language=en,ocr=paddle,kind=real,path=rank.json (repeatable)",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--metric", default="ocr_cer_gt")
    parser.add_argument(
        "--higher-better",
        action="store_true",
        help="Use for field_exact_rate (default metrics are lower-better).",
    )
    parser.add_argument(
        "--aggregate",
        action="store_true",
        help="Forbidden. Present only so the tool can refuse it explicitly.",
    )
    args = parser.parse_args()
    if args.aggregate:
        raise SystemExit(
            "document-gate forbids a global aggregate; report strata only (protocol S8/M3)."
        )

    sources = [_parse_source(item) for item in args.source]
    report = build_document_gate(
        sources,
        metric_key=args.metric,
        lower_is_better=not args.higher_better,
    )
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    write_json_atomic(out / "document-gate.json", report)
    write_text_atomic(out / "document-gate.md", render_document_gate_markdown(report))
    print((out / "document-gate.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
