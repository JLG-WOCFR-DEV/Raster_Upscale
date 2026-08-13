"""Build a one-page campaign SUMMARY.md from judge outputs."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _scoreboard_duels(scoreboard: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    duels = scoreboard.get("seedvr2_vs_lanczos") or {}
    if not duels:
        return lines
    lines += [
        "| Judge | Seed wins | Lanczos wins | ties | n | Verdict |",
        "|-------|----------:|-------------:|-----:|--:|---------|",
    ]
    for judge, duel in duels.items():
        if not duel:
            lines.append(f"| `{judge}` | — | — | — | — | no pair |")
            continue
        if duel["seed_wins"] > duel["lanczos_wins"]:
            verdict = "**seedvr2-q8**"
        elif duel["lanczos_wins"] > duel["seed_wins"]:
            verdict = "**lanczos**"
        else:
            verdict = "tie"
        lines.append(
            f"| `{judge}` | {duel['seed_wins']} | {duel['lanczos_wins']} | "
            f"{duel['ties']} | {duel['n']} | {verdict} |"
        )
    return lines


def _matrix_ocr_scale(slice_report: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    for block in slice_report.get("slices") or []:
        if "ocr" not in str(block.get("judge", "")).lower() and block.get("metric_key") != "ocr_cer":
            continue
        lines += [
            f"OCR by scale (`{block.get('metric_key')}`, full-frame slice):",
            "",
            "| scale | Seed | Lanczos | ties | n | Verdict |",
            "|------:|-----:|--------:|-----:|--:|---------|",
        ]
        for item in block.get("by_scale") or []:
            lines.append(
                f"| {item['group']} | {item['seed_wins']} | {item['lanczos_wins']} | "
                f"{item['ties']} | {item['n']} | **{item['verdict']}** |"
            )
        lines.append("")
        if block.get("by_severity"):
            lines += [
                "OCR by severity:",
                "",
                "| severity | Seed | Lanczos | ties | n | Verdict |",
                "|----------|-----:|--------:|-----:|--:|---------|",
            ]
            for item in block["by_severity"]:
                lines.append(
                    f"| {item['group']} | {item['seed_wins']} | {item['lanczos_wins']} | "
                    f"{item['ties']} | {item['n']} | **{item['verdict']}** |"
                )
            lines.append("")
        return lines
    return lines


def write_campaign_summary(
    output_directory: Path,
    *,
    campaign_id: str | None = None,
    sessions: dict[str, str] | None = None,
    judge_results: dict[str, Any] | None = None,
) -> Path:
    """Write SUMMARY.md under the campaign evaluation directory."""
    root = output_directory.resolve()
    root.mkdir(parents=True, exist_ok=True)
    scoreboard = _read_json(root / "scoreboard" / "scoreboard.json")
    matrix = _read_json(root / "matrix-slice" / "matrix-slice.json")

    lines = [
        f"# Campaign summary{f' · {campaign_id}' if campaign_id else ''}",
        "",
        f"Generated: {datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}",
        "",
    ]
    if sessions:
        lines += ["## Sessions", ""]
        for name, path in sessions.items():
            lines.append(f"- **{name}**: `{path}`")
        lines.append("")

    if judge_results:
        lines += ["## Judge status", ""]
        lines.append("| Judge | Status | Output |")
        lines.append("|-------|--------|--------|")
        for name, info in judge_results.items():
            status = "ok" if info.get("ok") else "FAIL"
            lines.append(f"| `{name}` | {status} | `{info.get('output_dir', '')}` |")
        lines.append("")

    if scoreboard:
        lines += ["## Family roll-up (scoreboard)", ""]
        lines.extend(_scoreboard_duels(scoreboard))
        lines.append("")

    if matrix:
        lines += ["## Matrix slices (scale × JPEG)", ""]
        ocr_lines = _matrix_ocr_scale(matrix)
        if ocr_lines:
            lines.extend(ocr_lines)
        else:
            lines.append("See `matrix-slice/matrix-slice.md`.")
            lines.append("")
        lines.append("Full tables: `matrix-slice/matrix-slice.md`.")
        lines.append("")

    lines += [
        "## Selection rules (lab evidence)",
        "",
        "- **Look / identity / face-artifact:** prefer SeedVR2 q8 when LPIPS/face judges win.",
        "- **OCR mild (≈×2):** prefer Lanczos if matrix slice shows ×2 Lanczos wins.",
        "- **OCR heavy (≈×4):** prefer SeedVR2 if matrix slice shows ×4 Seed wins.",
        "- **LR cycle fidelity:** prefer Lanczos when redgradation wins.",
        "",
        "Details: `docs/engine-selection.md`.",
        "",
    ]

    path = root / "SUMMARY.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
