"""Attention heatmaps (item 8): accumulation, blurring, shares and round-tripping."""

import numpy as np
import pytest

from anatomotion_vision.services.analytics import Heatmap


@pytest.fixture
def heatmap():
    return Heatmap(width=64, height=36)


def test_a_fresh_heatmap_is_empty(heatmap):
    assert heatmap.total_seconds() == 0.0
    assert heatmap.region_shares() == {}
    assert heatmap.to_rgba().shape == (36, 64, 4)
    assert heatmap.to_rgba()[..., 3].max() == 0, "nothing looked at means nothing drawn"


def test_looking_somewhere_accumulates_time_there(heatmap):
    for _ in range(10):
        heatmap.add((0.25, 0.5), dt=0.1)
    assert heatmap.total_seconds() == pytest.approx(1.0)
    row, col = int(0.5 * 36), int(0.25 * 64)
    assert heatmap.grid[row, col] == pytest.approx(1.0)
    assert heatmap.grid.sum() == pytest.approx(heatmap.grid[row, col])


def test_points_off_screen_and_missing_points_are_ignored(heatmap):
    heatmap.add(None)
    heatmap.add((1.4, 0.5))
    heatmap.add((0.5, -0.2))
    assert heatmap.total_seconds() == 0.0
    assert heatmap.samples == 0


def test_the_corners_land_inside_the_grid(heatmap):
    heatmap.add((0.0, 0.0), dt=1.0)
    heatmap.add((1.0, 1.0), dt=1.0)
    assert heatmap.grid[0, 0] == 1.0
    assert heatmap.grid[-1, -1] == 1.0


def test_region_shares_are_what_the_report_quotes(heatmap):
    for _ in range(62):
        heatmap.add((0.3, 0.5), dt=0.1, region="model")
    for _ in range(24):
        heatmap.add((0.8, 0.5), dt=0.1, region="panel")
    for _ in range(3):
        heatmap.add((0.5, 0.95), dt=0.1, region="legend")
    shares = heatmap.region_shares()
    assert shares["model"] == pytest.approx(0.6966, abs=0.01)
    assert shares["panel"] == pytest.approx(0.2697, abs=0.01)
    assert sum(shares.values()) == pytest.approx(1.0, abs=1e-6)


def test_per_part_attention_is_ranked(heatmap):
    heatmap.add((0.3, 0.5), dt=4.0, part="mitral_valve")
    heatmap.add((0.4, 0.5), dt=1.0, part="aortic_valve")
    heatmap.add((0.4, 0.5), dt=2.0, part="left_ventricle")
    assert heatmap.top_parts(2) == [("mitral_valve", 4.0), ("left_ventricle", 2.0)]


def test_blurring_spreads_a_single_point_without_moving_it(heatmap):
    heatmap.add((0.5, 0.5), dt=1.0)
    blurred = heatmap.blurred()
    row, col = int(0.5 * 36), int(0.5 * 64)
    assert blurred.max() == pytest.approx(1.0), "normalised to its own peak"
    assert np.unravel_index(blurred.argmax(), blurred.shape) == (row, col)
    assert blurred[row, col + 2] > 0, "it should have spread to its neighbours"
    assert blurred[row, col + 2] < blurred[row, col]


def test_the_image_is_hottest_where_the_attention_was(heatmap):
    for _ in range(50):
        heatmap.add((0.2, 0.3), dt=0.1)
    heatmap.add((0.8, 0.7), dt=0.1)
    rgba = heatmap.to_rgba()
    hot = rgba[int(0.3 * 36), int(0.2 * 64)]
    cool = rgba[int(0.7 * 36), int(0.8 * 64)]
    assert hot[3] > cool[3], "more attention means more opaque"
    assert hot[0] > hot[2], "the hot end of the ramp is red, not blue"


def test_a_heatmap_survives_being_saved_and_read_back(heatmap):
    heatmap.add((0.3, 0.4), dt=2.0, region="model", part="mitral_valve")
    heatmap.add((0.7, 0.4), dt=1.0, region="panel")
    restored = Heatmap.from_dict(heatmap.as_dict())
    assert np.allclose(restored.grid, heatmap.grid)
    assert restored.regions == heatmap.regions
    assert restored.parts == heatmap.parts
    assert restored.samples == heatmap.samples


def test_rubbish_stored_data_gives_an_empty_heatmap():
    for bad in (None, {}, {"grid": "nonsense"}, {"width": 4, "height": 4, "grid": [1, 2]}):
        assert Heatmap.from_dict(bad).total_seconds() == 0.0


def test_two_sessions_can_be_added_for_a_class_view():
    a, b = Heatmap(), Heatmap()
    a.add((0.3, 0.5), dt=2.0, region="model", part="mitral_valve")
    b.add((0.3, 0.5), dt=1.0, region="model", part="aortic_valve")
    merged = a.merged(b)
    assert merged.total_seconds() == pytest.approx(3.0)
    assert merged.regions["model"] == pytest.approx(3.0)
    assert set(merged.parts) == {"mitral_valve", "aortic_valve"}
