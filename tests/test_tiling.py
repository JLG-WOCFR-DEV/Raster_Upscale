import numpy as np

from raster_upscale.tiling.grid import plan_context_tiles


def test_context_tiles_cover_every_pixel_once() -> None:
    width, height = 103, 77
    tiles = plan_context_tiles(width, height, tile_size=32, overlap=8)
    coverage = np.zeros((height, width), dtype=np.uint8)

    for tile in tiles:
        coverage[
            tile.core_top : tile.core_bottom,
            tile.core_left : tile.core_right,
        ] += 1
        assert tile.read_left <= tile.core_left < tile.core_right <= tile.read_right
        assert tile.read_top <= tile.core_top < tile.core_bottom <= tile.read_bottom
        crop = tile.output_crop_box(4)
        destination = tile.output_destination_box(4)
        assert crop[2] - crop[0] == destination[2] - destination[0]
        assert crop[3] - crop[1] == destination[3] - destination[1]

    assert np.all(coverage == 1)


def test_zero_tile_size_produces_one_full_image_tile() -> None:
    tiles = plan_context_tiles(17, 11, tile_size=0, overlap=999)
    assert len(tiles) == 1
    assert tiles[0].source_read_box() == (0, 0, 17, 11)
    assert tiles[0].output_crop_box(2) == (0, 0, 34, 22)
