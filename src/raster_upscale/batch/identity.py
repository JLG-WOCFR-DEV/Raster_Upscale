from __future__ import annotations

import unicodedata
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import TypeVar

T = TypeVar("T")

_ITEM_ID_WIDTH = 6


def posix_identity_path(path: str | Path) -> str:
    return Path(path).as_posix().replace("\\", "/")


def canonical_identity_key(path: str | Path) -> str:
    """Python NFC + casefold identity key. Not ECMAScript toLowerCase()."""
    return unicodedata.normalize("NFC", posix_identity_path(path)).casefold()


def assign_item_ids(paths: Sequence[str | Path]) -> dict[str, str]:
    unique: list[str] = []
    seen: set[str] = set()
    for raw in paths:
        text = str(raw)
        if not text or text in seen:
            continue
        seen.add(text)
        unique.append(text)
    ordered = sorted(
        unique,
        key=lambda item: (canonical_identity_key(item), posix_identity_path(item)),
    )
    return {
        path: f"item-{index:0{_ITEM_ID_WIDTH}d}"
        for index, path in enumerate(ordered, start=1)
    }


def apply_item_order(
    assigned_ids: Sequence[str],
    requested: Sequence[str] | None,
) -> list[str]:
    identity_order = list(assigned_ids)
    if not requested:
        return identity_order
    requested_ids = list(requested)
    if len(requested_ids) != len(set(requested_ids)):
        raise ValueError("item order contains duplicate item ids")
    if set(requested_ids) != set(identity_order) or len(requested_ids) != len(identity_order):
        raise ValueError(
            "item order must be a permutation of the assigned item ids: "
            + ", ".join(sorted(identity_order))
        )
    return requested_ids


def reorder_by_item_id(
    items: Sequence[T],
    item_id_of: Callable[[T], str],
    requested: Sequence[str] | None,
) -> list[T]:
    by_id: dict[str, T] = {}
    order: list[str] = []
    for item in items:
        item_id = item_id_of(item)
        if item_id in by_id:
            raise ValueError(f"duplicate batch item id: {item_id}")
        by_id[item_id] = item
        order.append(item_id)
    return [by_id[item_id] for item_id in apply_item_order(order, requested)]


def mapping_payload(paths: Sequence[str], assignments: Mapping[str, str]) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    seen: set[str] = set()
    for path in paths:
        if path in seen:
            continue
        seen.add(path)
        item_id = assignments.get(path)
        if item_id is None:
            continue
        items.append({"path": path, "item_id": item_id})
    return items
