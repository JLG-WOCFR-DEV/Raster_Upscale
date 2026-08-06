# ruff: noqa: E501
from __future__ import annotations

import html
from pathlib import Path

from raster_upscale.corpus.schema import CorpusCase, CorpusManifest


def build_corpus_report(manifest_path: Path, manifest: CorpusManifest) -> Path:
    groups: dict[str, list[CorpusCase]] = {}
    for case in manifest.cases:
        groups.setdefault(case.family, []).append(case)
    sections: list[str] = []
    for family, cases in groups.items():
        cards: list[str] = []
        for case in cases:
            steps = " → ".join(step.operation for step in case.degradation_steps)
            cards.append(
                "<article class='card'>"
                f"<header><strong>{html.escape(case.title)}</strong><code>{case.id}</code></header>"
                "<div class='images'>"
                f"<figure><img src='{html.escape(case.input_path)}'><figcaption>Input</figcaption></figure>"
                f"<figure><img src='{html.escape(case.reference_path)}'><figcaption>Reference</figcaption></figure>"
                "</div>"
                f"<p>{html.escape(case.description)}</p><small>{html.escape(steps)}</small>"
                "</article>"
            )
        sections.append(
            f"<section><h2>{html.escape(family)}</h2><div class='grid'>{''.join(cards)}</div></section>"
        )
    document = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(manifest.title)}</title>
<style>
:root{{color-scheme:light dark;font-family:ui-sans-serif,system-ui,sans-serif}}*{{box-sizing:border-box}}
body{{margin:0;background:Canvas;color:CanvasText}}main{{width:min(1600px,calc(100% - 40px));margin:32px auto 72px}}
h1{{margin-bottom:4px;letter-spacing:-.035em}}h2{{margin-top:42px;text-transform:capitalize}}.lede{{opacity:.68}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:16px}}
.card{{border:1px solid color-mix(in srgb,CanvasText 15%,transparent);border-radius:14px;overflow:hidden}}
.card>header{{display:flex;justify-content:space-between;gap:12px;padding:12px 14px;border-bottom:1px solid color-mix(in srgb,CanvasText 12%,transparent)}}
.images{{display:grid;grid-template-columns:1fr 1fr;gap:1px}}figure{{margin:0}}img{{display:block;width:100%;aspect-ratio:4/3;object-fit:contain}}
figcaption{{padding:6px 10px;font-size:11px;text-transform:uppercase;letter-spacing:.08em}}p,small{{display:block;margin:12px 14px;line-height:1.45}}small{{opacity:.65}}
</style></head><body><main><h1>{html.escape(manifest.title)}</h1>
<p class="lede">{len(manifest.cases)} deterministic cases · seed {manifest.seed} · generator {html.escape(manifest.generator_version)}</p>
{''.join(sections)}</main></body></html>"""
    destination = manifest_path.parent / "index.html"
    destination.write_text(document, encoding="utf-8")
    return destination
