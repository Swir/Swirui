"""Soft effects build their sampled rectangles only for portable consumers."""

import math
from dataclasses import replace
from types import SimpleNamespace

import pytest

from swirui import App, Card, Window, mount
from swirui.platforms import NullPlatformBackend
from swirui.rendering import (
    Bloom,
    Color,
    CornerRadius,
    DropShadow,
    Glow,
    NullRenderer,
    Point,
    Rect,
    effects,
)
from swirui.rendering.ordered_wgpu_renderer import WgpuRenderer

_BOUNDS = Rect(50, 40, 100, 60)
_SHADOW = DropShadow(color=Color(.1, .4, .65, .48), offset=Point(4, 8),
                     blur_radius=14, spread=2, steps=7)


@pytest.fixture
def expansions(monkeypatch):
    calls = []
    layers = effects._effect_layers

    def record(*args):
        calls.append(True)
        return layers(*args)

    monkeypatch.setattr(effects, "_effect_layers", record)
    return calls


def test_moving_scaled_shadow_and_bloom_keep_three_analytic_draws(expansions):
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window(width=240, height=160))
    card = Card(key="lamp", bounds=_BOUNDS, corner_radius=10, opacity=.6,
                shadow=_SHADOW, glow=Bloom(steps=24))
    card.visual_scale = .5
    card.visual_offset = Point(3, -1)
    renderer = WgpuRenderer(native_module=SimpleNamespace(supports_soft_effects=True))
    mount(window, card)
    with app:
        window._set_scale(1.5)
        original = window.scene
        analytical = renderer._ordered_payload(window, original).payload
        for x in (4, 10, 16):
            card.shadow = replace(_SHADOW, offset=Point(x, 8))
            scene = window.scene
            assert not scene.has_affine_transforms and scene.hit_test_xy(100, 70) is None
            rectangles, _, _, paths, _ = renderer._ordered_payload(window, scene).payload
            shadow, spill, core = (r for batch in rectangles for r in batch
                                   if len(r) == 20 and r[-1] == 1.75)
            assert shadow[:4] == pytest.approx((108 + (x - 4) * .75, 75, 99, 69))
            assert shadow[8:12] == pytest.approx((19.5,) * 4)
            assert shadow[16] == pytest.approx(10.5)
            assert spill[16] > core[16] > 0 and not any(paths)
            assert not expansions

        # Late inspection must replay the old transform and preserve the old offset.
        layers = [n for n in original.walk() if ":layer:" in n.key]
        assert len(layers) == 7 + 24 and len(expansions) == 3
        assert layers[0].bounds == Rect(72, 50, 66, 46)
        assert layers[6].bounds == Rect(78, 56, 54, 34)
        assert layers[6].corner_radius == CornerRadius.uniform(7)
        assert all(not layer.hit_testable for layer in layers)
        original.touch()
        assert renderer._ordered_payload(window, original).payload == analytical


def test_full_layers_retain_gaussian_weights_and_independent_mutable_nodes(expansions):
    first = _SHADOW.to_scene_node("a", _BOUNDS, opacity=.5)
    second = _SHADOW.to_scene_node("b", _BOUNDS)
    assert not expansions
    layers = first.children
    assert len(expansions) == 1 and first.children is layers
    weights = [math.exp(-2.5 * (n / 7) ** 2) for n in range(7, 0, -1)]
    expected = [.48 * weight / sum(weights) for weight in weights]
    assert [layer.fill.a for layer in layers] == pytest.approx(expected)
    assert [layer.key for layer in layers] == [f"a:layer:{i}" for i in range(7)]
    assert layers[0].soft_effect[2] == tuple(layer.fill.a for layer in layers)
    assert all(layer.soft_effect is None for layer in layers[1:])
    layers.pop()
    layers[0].fill = Color(0, 0, 0)
    assert len(list(first.walk_composited())) == 7 and len(expansions) == 1
    assert len(second.children) == 7 and len(expansions) == 2
    assert second.children[0].fill.a == pytest.approx(expected[0])


@pytest.mark.parametrize("effect", [Glow(steps=1), DropShadow(blur_radius=0)])
def test_single_layer_effects_need_no_deferred_paint(effect, expansions):
    group = effect.to_scene_node("hard", _BOUNDS)
    layer, = group.children
    assert layer.fill == effect.color and layer.bounds == group.bounds
    assert not expansions
