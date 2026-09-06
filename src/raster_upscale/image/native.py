from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

MAX_NATIVE_PIXELS = 4096 * 4096


@dataclass(frozen=True)
class Native16Image:
    """Profile-encoded uint16 samples with straight alpha and explicit normalizations."""

    pixels: NDArray[np.uint16]
    icc_profile: bytes | None
    normalizations: tuple[str, ...] = ()

    @property
    def has_alpha(self) -> bool:
        return self.pixels.shape[2] in {2, 4}
