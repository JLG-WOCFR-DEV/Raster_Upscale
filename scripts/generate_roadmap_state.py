#!/usr/bin/env python3
"""Render docs/roadmap-state.yaml into STATUS.md and keep the Terra/Luna roadmap normative."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = ROOT / "docs" / "roadmap-state.yaml"
ROADMAP_PATH = ROOT / "docs" / "ROADMAP_TERRA_LUNA.md"
STATUS_PATH = ROOT / "STATUS.md"
START = "<!-- roadmap-state:start -->"
END = "<!-- roadmap-state:end -->"
ITEM_RE = re.compile(r"^\| ([A-Z]\d+) \|", re.MULTILINE)
ALLOWED = {"done", "partial", "open", "deferred"}
BANNED_IN_ROADMAP = (
    "État d'exécution local",
    "sont intégrés et validés",
    "est donc terminé",
    "est également terminé",
)


def roadmap_item_ids(text: str) -> list[str]:
    return ITEM_RE.findall(text)


def load_state(path: Path) -> dict:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise SystemExit(f"{path} must contain a mapping")
    items = payload.get("items")
    if not isinstance(items, dict) or not items:
        raise SystemExit(f"{path} must declare a non-empty items mapping")
    for item_id, record in items.items():
        if not isinstance(record, dict):
            raise SystemExit(f"{item_id} must be a mapping")
        status = record.get("status")
        if status not in ALLOWED:
            raise SystemExit(f"{item_id} has invalid status {status!r}")
        if not record.get("date") or not record.get("note"):
            raise SystemExit(f"{item_id} requires date and note")
    return payload


def validate_ids(state: dict, roadmap_ids: list[str]) -> None:
    declared = list(state["items"])
    missing = [item for item in roadmap_ids if item not in state["items"]]
    extra = [item for item in declared if item not in set(roadmap_ids)]
    if missing or extra:
        raise SystemExit(
            "roadmap-state.yaml disagrees with ROADMAP_TERRA_LUNA.md items: "
            f"missing={missing} extra={extra}"
        )
    if declared != roadmap_ids:
        mismatch = next(
            (
                (left, right)
                for left, right in zip(declared, roadmap_ids, strict=False)
                if left != right
            ),
            (declared[-1:], roadmap_ids[-1:]),
        )
        raise SystemExit(
            "roadmap-state.yaml item order must match the roadmap tables "
            f"(first mismatch around {mismatch})"
        )


def validate_roadmap_is_normative(text: str) -> None:
    for phrase in BANNED_IN_ROADMAP:
        if phrase in text:
            raise SystemExit(
                f"{ROADMAP_PATH.relative_to(ROOT)} still contains execution-state prose: {phrase!r}"
            )


def render_table(state: dict) -> str:
    counts = {name: 0 for name in ALLOWED}
    lines = [
        f"Source: `docs/roadmap-state.yaml` (updated {state.get('updated', 'unknown')}).",
        "This table is generated. Edit the YAML, then run "
        "`python scripts/generate_roadmap_state.py`.",
        "",
        "| ID | Status | Date | Note |",
        "| --- | --- | --- | --- |",
    ]
    for item_id, record in state["items"].items():
        status = str(record["status"])
        counts[status] += 1
        note = str(record["note"]).replace("|", "\\|")
        lines.append(
            f"| {item_id} | `{status}` | {record['date']} | {note} |"
        )
    summary = ", ".join(f"{name} {counts[name]}" for name in ("done", "partial", "open", "deferred"))
    lines[2:2] = [f"Counts: {summary}.", ""]
    return "\n".join(lines) + "\n"


def replace_markers(document: str, body: str) -> str:
    pattern = re.compile(
        re.escape(START) + r".*?" + re.escape(END),
        re.DOTALL,
    )
    block = f"{START}\n{body}{END}"
    if not pattern.search(document):
        raise SystemExit(f"{STATUS_PATH.name} is missing {START} / {END} markers")
    return pattern.sub(block, document)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    state = load_state(STATE_PATH)
    roadmap = ROADMAP_PATH.read_text(encoding="utf-8")
    validate_ids(state, roadmap_item_ids(roadmap))
    validate_roadmap_is_normative(roadmap)
    rendered = render_table(state)
    current = STATUS_PATH.read_text(encoding="utf-8")
    updated = replace_markers(current, rendered)
    if args.check:
        if updated != current:
            raise SystemExit(
                "STATUS.md roadmap-state section is stale; "
                "run python scripts/generate_roadmap_state.py"
            )
        return
    STATUS_PATH.write_text(updated, encoding="utf-8")
    print(STATUS_PATH)


if __name__ == "__main__":
    main()
