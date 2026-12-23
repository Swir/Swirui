"""Regression coverage for moving stops in portable linear gradient bands."""

from itertools import pairwise

import pytest

from swirui.rendering import CornerRadius, LinearGradient, Point, Rect


def _ramp(offset, angle=0):
    return LinearGradient.from_srgb_hex(
        "#132045", "#20DBCA", "#FC9636", offsets=(0, offset, 1), angle=angle,
    )


def test_dragging_a_stop_reuses_unchanged_paths_but_resamples_colors():
    bounds = Rect(4, 8, 240, 24)
    radius = CornerRadius.uniform(7)
    before, after = (
        _ramp(offset).to_scene_node("track", bounds, steps=64, corner_radius=radius).children
        for offset in (.403, .573)
    )
    assert len(before) == len(after) == 65
    assert before[0].fill != after[0].fill
    original = {id(band.path) for band in before}
    assert sum(id(band.path) in original for band in after) > 58


@pytest.mark.parametrize("offset", [.403, .5 - 1e-7, .5, .5 + 1e-7])
def test_diagonal_stop_near_band_edge_preserves_clipping_and_samples(offset):
    ramp = _ramp(offset, angle=45)
    bounds = Rect(10, 20, 9, 4)
    radius = CornerRadius(0, .45, 0, .25)
    node = ramp.to_scene_node("chip", bounds, steps=4, corner_radius=radius)
    edges = sorted({0, .25, .5, .75, 1, offset})
    for band, (low, high) in zip(node.children, pairwise(edges), strict=True):
        projected = [(p.x / 9 + p.y / 4) / 2 for p in band.path.points]
        assert (min(projected), max(projected)) == pytest.approx((low, high), abs=1e-10)
        assert band.fill == ramp.color_at((low + high) / 2)
        assert band.key == "chip" and band.bounds == bounds
    assert node.hit_test(Point(18.99, 20.01)) is None
    assert node.hit_test(Point(18.75, 20.25)).key == "chip"


def test_tiny_surface_keeps_one_visible_path_when_every_band_is_too_small():
    ramp = _ramp(.403)
    bounds = Rect(0, 0, .0001, .0001)
    (band,) = ramp.to_scene_node("tiny", bounds, steps=64).children
    assert band.key == "tiny" and band.path.bounds == bounds
    assert band.fill == ramp.color_at(.5)
