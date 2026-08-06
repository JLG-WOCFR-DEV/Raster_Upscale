import numpy as np
import pytest

from raster_upscale.adapters.spandrel import _final_tile_boundaries, _infer_tiled
from raster_upscale.tiling.grid import plan_context_tiles


def test_spandrel_context_tiling_reconstructs_local_scale_model() -> None:
    torch = pytest.importorskip("torch")

    class NearestScale2:
        def __call__(self, tensor):
            return torch.nn.functional.interpolate(tensor, scale_factor=2, mode="nearest")

    source = np.arange(19 * 23 * 3, dtype=np.float32).reshape(19, 23, 3)
    source /= source.max()
    tiles = plan_context_tiles(23, 19, tile_size=8, overlap=3)

    tiled = _infer_tiled(
        descriptor=NearestScale2(),
        source=source,
        tiles=tiles,
        scale=2,
        torch=torch,
        device=torch.device("cpu"),
        dtype=torch.float32,
    )
    expected = np.repeat(np.repeat(source, 2, axis=0), 2, axis=1)

    np.testing.assert_allclose(tiled, expected, atol=0, rtol=0)


def test_spandrel_reports_tile_boundaries_in_final_output_coordinates() -> None:
    tiles = plan_context_tiles(23, 19, tile_size=8, overlap=3)

    vertical, horizontal = _final_tile_boundaries(
        tiles,
        native_scale=4,
        native_size=(92, 76),
        target_size=(69, 57),
    )

    assert vertical == [24, 48]
    assert horizontal == [24, 48]
