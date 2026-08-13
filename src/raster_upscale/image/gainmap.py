from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# ISO 21496-1 JPEG APP2 unique identifier, including the terminating NUL.
# The published IS still uses the Technical Specification URN from annex C.4.6:
# 28 bytes, ``urn:iso:std:iso:ts:21496:-1`` + NUL. Confirmed 13 August 2026
# against public layout notes; not re-derived from a paid ISO PDF.
ISO_21496_1_APP2_URN = b"urn:iso:std:iso:ts:21496:-1\x00"
ADOBE_HDRGM_XMP_TOKEN = b"hdrgm:Version"
MPF_APP2_IDENTIFIER = b"MPF\x00"

_JPEG_SUFFIXES = frozenset({".jpg", ".jpeg"})
_SOI = b"\xff\xd8"
_MAX_SCAN_BYTES = 32 * 1024 * 1024
_STANDALONE_MARKERS = frozenset({0x00, 0x01, *range(0xD0, 0xD8), 0xD8, 0xD9})


class GainMapMarker(StrEnum):
    ISO_21496_1 = "iso-21496-1"
    ADOBE_HDRGM = "adobe-hdrgm"
    MPF_SECONDARY_IMAGE = "mpf-secondary-image"


class GainMapObservation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    present: bool
    markers: list[GainMapMarker] = Field(default_factory=list)
    policy: Literal["strip"] = "strip"


def observe_jpeg_gain_map(path: Path) -> GainMapObservation:
    """Scan JPEG APP segments without decoding pixels.

    PNG/TIFF/WebP/HEIC are out of scope: they return an explicit absence.
    ``mpf-secondary-image`` only means a Multi-Picture Format directory was
    seen; it may or may not be a gain map.
    """
    if path.suffix.lower() not in _JPEG_SUFFIXES:
        return GainMapObservation(present=False, markers=[], policy="strip")
    payload = _read_bounded(path)
    if len(payload) < 2 or payload[:2] != _SOI:
        return GainMapObservation(present=False, markers=[], policy="strip")
    found: list[GainMapMarker] = []
    seen: set[GainMapMarker] = set()
    for marker, segment in _iter_jpeg_app_segments(payload):
        detected = _classify_app_segment(marker, segment)
        for item in detected:
            if item not in seen:
                seen.add(item)
                found.append(item)
    return GainMapObservation(present=bool(found), markers=found, policy="strip")


def _read_bounded(path: Path) -> bytes:
    with path.open("rb") as handle:
        return handle.read(_MAX_SCAN_BYTES)


def _iter_jpeg_app_segments(data: bytes) -> list[tuple[int, bytes]]:
    segments: list[tuple[int, bytes]] = []
    index = 2
    length = len(data)
    while index + 1 < length:
        if data[index] != 0xFF:
            index += 1
            continue
        while index < length and data[index] == 0xFF:
            index += 1
        if index >= length:
            break
        marker = data[index]
        index += 1
        if marker == 0xD9:
            continue
        if marker == 0xDA:
            index = _skip_entropy(data, index)
            continue
        if marker in _STANDALONE_MARKERS:
            continue
        if index + 2 > length:
            break
        segment_length = int.from_bytes(data[index : index + 2], "big")
        index += 2
        if segment_length < 2:
            break
        payload_size = segment_length - 2
        if index + payload_size > length:
            break
        payload = data[index : index + payload_size]
        index += payload_size
        if 0xE0 <= marker <= 0xEF:
            segments.append((marker, payload))
    return segments


def _skip_entropy(data: bytes, index: int) -> int:
    length = len(data)
    while index < length:
        value = data[index]
        index += 1
        if value != 0xFF:
            continue
        while index < length and data[index] == 0xFF:
            index += 1
        if index >= length:
            return index
        marker = data[index]
        index += 1
        if marker == 0x00 or 0xD0 <= marker <= 0xD7:
            continue
        return index - 2
    return index


def _classify_app_segment(marker: int, payload: bytes) -> list[GainMapMarker]:
    found: list[GainMapMarker] = []
    if marker == 0xE2 and payload.startswith(ISO_21496_1_APP2_URN):
        found.append(GainMapMarker.ISO_21496_1)
    if marker == 0xE1 and ADOBE_HDRGM_XMP_TOKEN in payload:
        found.append(GainMapMarker.ADOBE_HDRGM)
    if marker == 0xE2 and payload.startswith(MPF_APP2_IDENTIFIER):
        found.append(GainMapMarker.MPF_SECONDARY_IMAGE)
    return found
