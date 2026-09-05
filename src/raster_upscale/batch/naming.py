"""Deterministic filename templates, never paths or executable format expressions."""

from __future__ import annotations

import re
import unicodedata

_TOKEN = re.compile(r"\{(name|width|height|index)\}")
_RESERVED = re.compile(r"^(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\.|$)", re.I)


def validate_name_template(template: str) -> str:
    if not template or len(template.encode("utf-8")) > 200:
        raise ValueError("name template must contain 1 to 200 UTF-8 bytes")
    literal = _TOKEN.sub("token", template)
    if "{" in literal or "}" in literal:
        raise ValueError("name template accepts only {name}, {width}, {height}, and {index}")
    _validate_filename(literal)
    return template


def render_output_name(
    template: str, *, name: str, width: int, height: int, index: int, extension: str
) -> str:
    validate_name_template(template)
    values = {"name": name, "width": str(width), "height": str(height), "index": f"{index:04d}"}
    # One pass: braces inside source names remain literal, never evaluated.
    stem = unicodedata.normalize("NFC", _TOKEN.sub(lambda match: values[match[1]], template))
    _validate_filename(stem)
    filename = stem + extension
    _validate_filename(filename)
    return filename


def portable_name_key(name: str) -> str:
    return unicodedata.normalize("NFC", name).casefold()


def _validate_filename(name: str) -> None:
    if (
        not name
        or name.startswith(".")
        or name.endswith((".", " "))
        or name != name.strip()
        or len(name.encode("utf-8")) > 240
        or any(c in '<>:"/\\|?*' or unicodedata.category(c).startswith("C") for c in name)
        or _RESERVED.match(name)
    ):
        raise ValueError("name template produces an unsafe or non-portable filename")
