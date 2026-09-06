from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass

import numpy as np

from raster_upscale.color.icc import MatrixShaperProfile, parse_matrix_shaper


@dataclass(frozen=True)
class LinearRgbProfile:
    profile: MatrixShaperProfile
    curve_roundtrip_max_codes: float


def parse_linear_rgb_profile(data: bytes | None) -> LinearRgbProfile:
    """Qualify a bounded RGB matrix/TRC profile for same-profile uint16 resampling.

    This is not a general ICC CMM: LUT pipelines, device links and colour-space
    conversion are outside this path. Every possible uint16 code is checked for
    finite, strictly increasing decoding and an inverse within one source code.
    """
    if data is None:
        raise ValueError("linear ICC resampling requires an embedded RGB profile")
    if not 132 <= len(data) <= 4 * 1024 * 1024:
        raise ValueError("linear ICC profile size must be 132 bytes to 4 MiB")
    if int.from_bytes(data[:4], "big") != len(data):
        raise ValueError("linear ICC profile declared size does not match its bytes")
    if data[8] not in {2, 4}:
        raise ValueError("linear ICC resampling supports profile versions 2 and 4 only")
    if data[12:16] not in {b"mntr", b"scnr"}:
        raise ValueError("linear ICC resampling supports display/input matrix profiles only")
    count = int.from_bytes(data[128:132], "big")
    table_end = 132 + count * 12
    if count > 65536 or table_end > len(data):
        raise ValueError("linear ICC tag table exceeds the profile bounds")
    seen: set[bytes] = set()
    for index in range(count):
        signature, offset, size = struct.unpack_from(">4sII", data, 132 + index * 12)
        if (
            signature in seen
            or offset < table_end
            or offset % 4
            or size < 8
            or offset + size > len(data)
        ):
            raise ValueError("linear ICC tag table has duplicate or invalid entries")
        seen.add(signature)
        if signature[:3] in {b"A2B", b"B2A", b"D2B", b"B2D"}:
            raise ValueError("linear ICC resampling refuses LUT processing pipelines")
    try:
        profile = parse_matrix_shaper(data, sha256=hashlib.sha256(data).hexdigest())
        if not np.all(np.isfinite(profile.matrix)) or np.linalg.cond(profile.matrix) > 1e6:
            raise ValueError("linear ICC matrix is singular or numerically ill-conditioned")
        codes = np.arange(65536, dtype=np.float64)
        encoded = codes / 65535.0
        maximum_error = 0.0
        with np.errstate(all="raise"):
            for curve in profile.curves:
                decoded = curve.decode(encoded)
                if (
                    not np.all(np.isfinite(decoded))
                    or not np.all(np.diff(decoded) > 0)
                    or decoded[0] < 0
                    or decoded[-1] > 1.0001
                ):
                    raise ValueError(
                        "linear ICC tone curve must be finite, increasing and normalized"
                    )
                reencoded = curve.encode(decoded)
                error = float(np.max(np.abs(reencoded * 65535.0 - codes)))
                if not np.all(np.isfinite(reencoded)) or error > 1.0:
                    raise ValueError("linear ICC tone curve inverse exceeds one uint16 code")
                maximum_error = max(maximum_error, error)
    except (struct.error, FloatingPointError, np.linalg.LinAlgError, ZeroDivisionError) as exc:
        raise ValueError(
            "linear ICC profile has malformed or non-invertible matrix/TRC data"
        ) from exc
    return LinearRgbProfile(profile, maximum_error)
