from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Final

import numpy as np
from numpy.typing import NDArray

_D50_XYZ: Final[tuple[float, float, float]] = (0.96422, 1.0, 0.82521)
_D65_XYZ: Final[tuple[float, float, float]] = (0.95047, 1.0, 1.08883)
_BRADFORD: Final[NDArray[np.float64]] = np.array(
    [
        [0.8951, 0.2664, -0.1614],
        [-0.7502, 1.7135, 0.0367],
        [0.0389, -0.0685, 1.0296],
    ],
    dtype=np.float64,
)
_CIE_EPSILON: Final[float] = 216.0 / 24389.0
_CIE_KAPPA: Final[float] = 24389.0 / 27.0
_SRGB_PARA: Final[tuple[float, float, float, float, float]] = (
    2.4,
    1.0 / 1.055,
    0.055 / 1.055,
    1.0 / 12.92,
    0.04045,
)
_DISPLAY_P3_PRIMARIES: Final[tuple[tuple[float, float], ...]] = (
    (0.680, 0.320),
    (0.265, 0.690),
    (0.150, 0.060),
)
_ADOBE_RGB_PRIMARIES: Final[tuple[tuple[float, float], ...]] = (
    (0.6400, 0.3300),
    (0.2100, 0.7100),
    (0.1500, 0.0600),
)
_ADOBE_RGB_GAMMA: Final[float] = 563.0 / 256.0
_FROZEN_ICC_TIMESTAMP: Final[tuple[int, int, int, int, int, int]] = (2026, 1, 1, 0, 0, 0)


def freeze_icc_creation_datetime(profile: bytes) -> bytes:
    """Replace the ICC header timestamp so generated fixtures are hash-stable.

    LittleCMS ``createProfile`` writes the current wall clock into bytes 24-35.
    Colorimetry is unchanged; only the header date is pinned.
    """
    if len(profile) < 36:
        raise ValueError("ICC profile is too short to contain a creation timestamp")
    frozen = bytearray(profile)
    frozen[24:36] = struct.pack(">6H", *_FROZEN_ICC_TIMESTAMP)
    return bytes(frozen)


@dataclass(frozen=True)
class ToneCurve:
    kind: str
    gamma: float | None = None
    lut: tuple[float, ...] | None = None
    parametric: tuple[float, ...] | None = None

    def decode(self, encoded: NDArray[np.float64]) -> NDArray[np.float64]:
        samples = np.clip(np.asarray(encoded, dtype=np.float64), 0.0, 1.0)
        if self.kind == "identity":
            return samples
        if self.kind == "gamma":
            if self.gamma is None:
                raise ValueError("gamma curve is missing its exponent")
            return np.power(samples, self.gamma)
        if self.kind == "lut":
            if self.lut is None or len(self.lut) < 2:
                raise ValueError("curve LUT must contain at least two entries")
            domain = np.linspace(0.0, 1.0, num=len(self.lut), dtype=np.float64)
            return np.interp(samples, domain, np.asarray(self.lut, dtype=np.float64))
        if self.kind == "para":
            return _decode_parametric(samples, self.parametric)
        raise ValueError(f"unsupported tone curve kind {self.kind!r}")

    def encode(self, linear: NDArray[np.float64]) -> NDArray[np.float64]:
        samples = np.clip(np.asarray(linear, dtype=np.float64), 0.0, None)
        if self.kind == "identity":
            return np.clip(samples, 0.0, 1.0)
        if self.kind == "gamma":
            if self.gamma is None or self.gamma == 0:
                raise ValueError("gamma curve is missing its exponent")
            return np.clip(np.power(samples, 1.0 / self.gamma), 0.0, 1.0)
        if self.kind == "lut":
            if self.lut is None or len(self.lut) < 2:
                raise ValueError("curve LUT must contain at least two entries")
            domain = np.linspace(0.0, 1.0, num=len(self.lut), dtype=np.float64)
            values = np.asarray(self.lut, dtype=np.float64)
            return np.clip(np.interp(samples, values, domain), 0.0, 1.0)
        if self.kind == "para":
            return _encode_parametric(samples, self.parametric)
        raise ValueError(f"unsupported tone curve kind {self.kind!r}")


@dataclass(frozen=True)
class MatrixShaperProfile:
    description: str
    color_space: str
    connection_space: str
    version: float
    white_xyz: tuple[float, float, float]
    matrix: NDArray[np.float64]
    curves: tuple[ToneCurve, ToneCurve, ToneCurve]
    icc_bytes: int
    icc_sha256: str

    def encoded_rgb_to_xyz_d50(self, encoded: NDArray[np.float64]) -> NDArray[np.float64]:
        linear = self._decode_channels(encoded)
        return linear @ self.matrix.T

    def xyz_d50_to_encoded_rgb(self, xyz: NDArray[np.float64]) -> NDArray[np.float64]:
        linear = np.asarray(xyz, dtype=np.float64) @ np.linalg.inv(self.matrix).T
        encoded = np.empty_like(linear)
        for index, curve in enumerate(self.curves):
            encoded[..., index] = curve.encode(linear[..., index])
        return encoded

    def encoded_rgb_to_lab_d50(self, encoded: NDArray[np.float64]) -> NDArray[np.float64]:
        return xyz_d50_to_lab(self.encoded_rgb_to_xyz_d50(encoded))

    def _decode_channels(self, encoded: NDArray[np.float64]) -> NDArray[np.float64]:
        samples = np.asarray(encoded, dtype=np.float64)
        if samples.shape[-1] != 3:
            raise ValueError("matrix-shaper RGB arrays must end with three channels")
        linear = np.empty_like(samples)
        for index, curve in enumerate(self.curves):
            linear[..., index] = curve.decode(samples[..., index])
        return linear


def parse_matrix_shaper(profile: bytes, *, sha256: str) -> MatrixShaperProfile:
    if len(profile) < 132:
        raise ValueError("ICC profile is truncated")
    if profile[36:40] != b"acsp":
        raise ValueError("ICC profile is missing the acsp signature")
    color_space = _decode_signature(profile[16:20])
    connection_space = _decode_signature(profile[20:24])
    if color_space != "RGB":
        raise ValueError("color protocol v2 accepts RGB matrix shapers only")
    if connection_space != "XYZ":
        raise ValueError("color protocol v2 requires an XYZ profile connection space")
    tags = _parse_tag_table(profile)
    if any(name not in tags for name in ("rXYZ", "gXYZ", "bXYZ", "rTRC", "gTRC", "bTRC")):
        raise ValueError("ICC profile is not a complete RGB matrix shaper")
    red = _read_xyz_tag(profile, tags["rXYZ"])
    green = _read_xyz_tag(profile, tags["gXYZ"])
    blue = _read_xyz_tag(profile, tags["bXYZ"])
    matrix = np.column_stack((red, green, blue)).astype(np.float64)
    white = _read_xyz_tag(profile, tags["wtpt"]) if "wtpt" in tags else _D50_XYZ
    version_major = profile[8]
    version_minor = profile[9] >> 4
    return MatrixShaperProfile(
        description=_read_description(profile, tags.get("desc")),
        color_space=color_space,
        connection_space=connection_space,
        version=float(f"{version_major}.{version_minor}"),
        white_xyz=white,
        matrix=matrix,
        curves=(
            _read_curve_tag(profile, tags["rTRC"]),
            _read_curve_tag(profile, tags["gTRC"]),
            _read_curve_tag(profile, tags["bTRC"]),
        ),
        icc_bytes=len(profile),
        icc_sha256=sha256,
    )


def display_p3_profile() -> bytes:
    return build_matrix_profile(
        description="Raster_Upscale Display P3 v2",
        primaries=_DISPLAY_P3_PRIMARIES,
        white_xyz=_D65_XYZ,
        curve=ToneCurve(kind="para", parametric=_SRGB_PARA),
    )


def adobe_rgb_profile() -> bytes:
    return build_matrix_profile(
        description="Raster_Upscale Adobe RGB v2",
        primaries=_ADOBE_RGB_PRIMARIES,
        white_xyz=_D65_XYZ,
        curve=ToneCurve(kind="gamma", gamma=_ADOBE_RGB_GAMMA),
    )


def build_matrix_profile(
    *,
    description: str,
    primaries: tuple[tuple[float, float], ...],
    white_xyz: tuple[float, float, float],
    curve: ToneCurve,
) -> bytes:
    if len(primaries) != 3:
        raise ValueError("an RGB matrix profile requires three primaries")
    rgb_to_d65 = _primaries_to_rgb_matrix(primaries, white_xyz)
    rgb_to_d50 = _bradford_adapt(rgb_to_d65, source_white=white_xyz, destination_white=_D50_XYZ)
    curve_payload = _curve_tag_bytes(curve)
    tags = {
        b"desc": _desc_tag_bytes(description),
        b"wtpt": _xyz_tag_bytes(_D50_XYZ),
        b"rXYZ": _xyz_tag_bytes((rgb_to_d50[0, 0], rgb_to_d50[1, 0], rgb_to_d50[2, 0])),
        b"gXYZ": _xyz_tag_bytes((rgb_to_d50[0, 1], rgb_to_d50[1, 1], rgb_to_d50[2, 1])),
        b"bXYZ": _xyz_tag_bytes((rgb_to_d50[0, 2], rgb_to_d50[1, 2], rgb_to_d50[2, 2])),
        b"rTRC": curve_payload,
        b"gTRC": curve_payload,
        b"bTRC": curve_payload,
    }
    return _assemble_icc(tags)


def xyz_d50_to_lab(xyz: NDArray[np.float64]) -> NDArray[np.float64]:
    samples = np.asarray(xyz, dtype=np.float64)
    scaled = samples / np.asarray(_D50_XYZ, dtype=np.float64)
    transformed = np.where(
        scaled > _CIE_EPSILON,
        np.cbrt(scaled),
        (_CIE_KAPPA * scaled + 16.0) / 116.0,
    )
    lab = np.empty_like(transformed)
    lab[..., 0] = 116.0 * transformed[..., 1] - 16.0
    lab[..., 1] = 500.0 * (transformed[..., 0] - transformed[..., 1])
    lab[..., 2] = 200.0 * (transformed[..., 1] - transformed[..., 2])
    return lab


def xyz_d50_to_linear_srgb(xyz: NDArray[np.float64]) -> NDArray[np.float64]:
    srgb_to_d65 = _primaries_to_rgb_matrix(
        ((0.64, 0.33), (0.30, 0.60), (0.15, 0.06)),
        _D65_XYZ,
    )
    d65 = (
        _bradford_adapt(
            np.eye(3, dtype=np.float64),
            source_white=_D50_XYZ,
            destination_white=_D65_XYZ,
        )
        @ np.asarray(xyz, dtype=np.float64).reshape(-1, 3).T
    )
    linear = (np.linalg.inv(srgb_to_d65) @ d65).T
    return linear.reshape(np.asarray(xyz).shape)


def _decode_parametric(
    samples: NDArray[np.float64],
    parameters: tuple[float, ...] | None,
) -> NDArray[np.float64]:
    if not parameters:
        raise ValueError("parametric curve is missing its coefficients")
    function_type = int(parameters[0])
    coeffs = parameters[1:]
    if function_type == 0:
        (gamma,) = coeffs
        return np.power(samples, gamma)
    if function_type == 3:
        gamma, a, b, c, threshold = coeffs
        return np.where(
            samples >= threshold,
            np.power(a * samples + b, gamma),
            c * samples,
        )
    if function_type == 4:
        gamma, a, b, c, threshold, e, f = coeffs
        return np.where(
            samples >= threshold,
            np.power(a * samples + b, gamma) + e,
            c * samples + f,
        )
    raise ValueError(f"unsupported ICC parametric curve type {function_type}")


def _encode_parametric(
    samples: NDArray[np.float64],
    parameters: tuple[float, ...] | None,
) -> NDArray[np.float64]:
    if not parameters:
        raise ValueError("parametric curve is missing its coefficients")
    function_type = int(parameters[0])
    coeffs = parameters[1:]
    if function_type == 0:
        (gamma,) = coeffs
        return np.clip(np.power(np.clip(samples, 0.0, None), 1.0 / gamma), 0.0, 1.0)
    if function_type == 3:
        gamma, a, b, c, threshold = coeffs
        linear_threshold = c * threshold
        encoded = np.empty_like(samples)
        low = samples < linear_threshold
        encoded[low] = samples[low] / c
        encoded[~low] = (np.power(np.clip(samples[~low], 0.0, None), 1.0 / gamma) - b) / a
        return np.clip(encoded, 0.0, 1.0)
    if function_type == 4:
        gamma, a, b, c, threshold, e, f = coeffs
        linear_threshold = c * threshold + f
        encoded = np.empty_like(samples)
        low = samples < linear_threshold
        encoded[low] = (samples[low] - f) / c
        encoded[~low] = (np.power(np.clip(samples[~low] - e, 0.0, None), 1.0 / gamma) - b) / a
        return np.clip(encoded, 0.0, 1.0)
    raise ValueError(f"unsupported ICC parametric curve type {function_type}")


def _parse_tag_table(profile: bytes) -> dict[str, tuple[int, int]]:
    count = struct.unpack(">I", profile[128:132])[0]
    tags: dict[str, tuple[int, int]] = {}
    for index in range(count):
        start = 132 + index * 12
        signature, offset, size = struct.unpack(">4sII", profile[start : start + 12])
        tags[_decode_signature(signature)] = (offset, size)
    return tags


def _read_xyz_tag(profile: bytes, location: tuple[int, int]) -> tuple[float, float, float]:
    offset, size = location
    payload = _tag_payload(profile, offset, size)
    if payload[:4] != b"XYZ " or len(payload) < 20:
        raise ValueError("ICC XYZ tag is malformed")
    values = struct.unpack(">3i", payload[8:20])
    return tuple(value / 65536.0 for value in values)


def _read_curve_tag(profile: bytes, location: tuple[int, int]) -> ToneCurve:
    offset, size = location
    payload = _tag_payload(profile, offset, size)
    kind = payload[:4]
    if kind == b"curv":
        count = struct.unpack(">I", payload[8:12])[0]
        if count == 0:
            return ToneCurve(kind="identity")
        if count == 1:
            gamma = struct.unpack(">H", payload[12:14])[0] / 256.0
            return ToneCurve(kind="gamma", gamma=gamma)
        end = 12 + count * 2
        lut = tuple(value / 65535.0 for value in struct.unpack(f">{count}H", payload[12:end]))
        return ToneCurve(kind="lut", lut=lut)
    if kind == b"para":
        function_type = struct.unpack(">H", payload[8:10])[0]
        count = {0: 1, 1: 3, 2: 4, 3: 5, 4: 7}.get(function_type)
        if count is None:
            raise ValueError(f"unsupported ICC para function type {function_type}")
        values = struct.unpack(f">{count}i", payload[12 : 12 + count * 4])
        coefficients = tuple(value / 65536.0 for value in values)
        return ToneCurve(kind="para", parametric=(float(function_type), *coefficients))
    raise ValueError(f"unsupported ICC curve type {kind!r}")


def _read_description(profile: bytes, location: tuple[int, int] | None) -> str:
    if location is None:
        return "unnamed-icc"
    offset, size = location
    payload = _tag_payload(profile, offset, size)
    if payload[:4] == b"desc":
        length = struct.unpack(">I", payload[8:12])[0]
        text = payload[12 : 12 + max(length - 1, 0)].decode("latin-1", errors="replace").strip()
        return text or "unnamed-icc"
    if payload[:4] == b"mluc":
        count = struct.unpack(">I", payload[8:12])[0]
        if count < 1:
            return "unnamed-icc"
        string_length, string_offset = struct.unpack(">II", payload[20:28])
        text = (
            payload[string_offset : string_offset + string_length]
            .decode("utf-16-be", errors="replace")
            .strip()
        )
        return text or "unnamed-icc"
    return "unnamed-icc"


def _tag_payload(profile: bytes, offset: int, size: int) -> bytes:
    end = offset + size
    if offset < 0 or end > len(profile):
        raise ValueError("ICC tag points outside the profile")
    return profile[offset:end]


def _decode_signature(raw: bytes) -> str:
    return raw.decode("ascii", errors="replace").rstrip("\x00 ").strip()


def _primaries_to_rgb_matrix(
    primaries: tuple[tuple[float, float], ...],
    white_xyz: tuple[float, float, float],
) -> NDArray[np.float64]:
    columns = np.column_stack([_xy_to_xyz(x, y) for x, y in primaries])
    scale = np.linalg.solve(columns, np.asarray(white_xyz, dtype=np.float64))
    return columns * scale


def _xy_to_xyz(x: float, y: float) -> NDArray[np.float64]:
    if y == 0:
        raise ValueError("primary chromaticity y must be positive")
    return np.array([x / y, 1.0, (1.0 - x - y) / y], dtype=np.float64)


def _bradford_adapt(
    matrix: NDArray[np.float64],
    *,
    source_white: tuple[float, float, float],
    destination_white: tuple[float, float, float],
) -> NDArray[np.float64]:
    source_lms = _BRADFORD @ np.asarray(source_white, dtype=np.float64)
    destination_lms = _BRADFORD @ np.asarray(destination_white, dtype=np.float64)
    cone = np.diag(destination_lms / source_lms)
    adaptation = np.linalg.inv(_BRADFORD) @ cone @ _BRADFORD
    return adaptation @ matrix


def _assemble_icc(tags: dict[bytes, bytes]) -> bytes:
    header = bytearray(128)
    header[0:4] = b"\x00\x00\x00\x00"
    header[4:8] = b"none"
    header[8:12] = struct.pack(">I", 0x02100000)
    header[12:16] = b"mntr"
    header[16:20] = b"RGB "
    header[20:24] = b"XYZ "
    header[36:40] = b"acsp"
    header[64:68] = struct.pack(">I", 1)
    header[68:80] = struct.pack(">3i", *[int(round(value * 65536.0)) for value in _D50_XYZ])
    header[80:84] = b"rstr"
    count = len(tags)
    table_size = 4 + count * 12
    cursor = 128 + table_size
    table = bytearray(struct.pack(">I", count))
    payloads: list[bytes] = []
    for signature, payload in tags.items():
        padded = payload + (b"\x00" * ((4 - (len(payload) % 4)) % 4))
        table.extend(struct.pack(">4sII", signature, cursor, len(payload)))
        payloads.append(padded)
        cursor += len(padded)
    body = bytes(header) + bytes(table) + b"".join(payloads)
    return struct.pack(">I", len(body)) + body[4:]


def _xyz_tag_bytes(values: tuple[float, float, float]) -> bytes:
    encoded = [int(round(value * 65536.0)) for value in values]
    return b"XYZ " + b"\x00" * 4 + struct.pack(">3i", *encoded)


def _desc_tag_bytes(description: str) -> bytes:
    ascii_text = description.encode("latin-1", errors="replace") + b"\x00"
    return (
        b"desc"
        + b"\x00" * 4
        + struct.pack(">I", len(ascii_text))
        + ascii_text
        + struct.pack(">I", 0)
        + b"\x00"
        + struct.pack(">I", 0)
    )


def _curve_tag_bytes(curve: ToneCurve) -> bytes:
    if curve.kind == "gamma":
        if curve.gamma is None:
            raise ValueError("gamma curve is missing its exponent")
        return b"curv" + b"\x00" * 4 + struct.pack(">IH", 1, int(round(curve.gamma * 256.0)))
    if curve.kind == "para":
        if curve.parametric is None:
            raise ValueError("parametric curve is missing its coefficients")
        function_type = int(curve.parametric[0]) if curve.parametric[0] in {0, 3, 4} else 3
        coeffs = curve.parametric[1:] if curve.parametric[0] in {0, 3, 4} else curve.parametric
        packed = [int(round(value * 65536.0)) for value in coeffs]
        return (
            b"para"
            + b"\x00" * 4
            + struct.pack(">HH", function_type, 0)
            + struct.pack(f">{len(packed)}i", *packed)
        )
    raise ValueError(f"cannot serialize tone curve kind {curve.kind!r}")
