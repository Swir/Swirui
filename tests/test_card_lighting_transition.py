"""Card lighting follows elapsed theme animation and the reduced-motion policy."""

from dataclasses import replace

import pytest

from swirui import FUTURE_DARK, FUTURE_LIGHT, AnimationStatus, CardLighting, ThemeTransition
from swirui.animation import linear
from swirui.rendering import Bloom, Glow, Point


def _transition(first, last):
    frames = []
    source = replace(FUTURE_DARK, card_lighting=first)
    target = replace(FUTURE_LIGHT, card_lighting=last)
    motion = ThemeTransition(source, target, 1, frames.append, easing=linear).start()
    assert frames == [source] and frames[0] is source
    return motion, frames


@pytest.mark.parametrize("reverse", [False, True])
def test_light_rotates_across_zero_and_blends_both_colors_in_linear_light(reverse):
    start = CardLighting(glow_color="#000000", shadow_color="#FF0000", radius=48,
                         intensity=.2, offset=0, angle=350, profile="bloom")
    end = CardLighting(glow_color="#FFFFFF", shadow_color="#0000FF", radius=152,
                       intensity=.8, offset=36, angle=10)
    if reverse:
        start, end = end, start
    motion, frames = _transition(start, end)
    motion.advance(.25)
    assert frames[-1].card_lighting.angle == (5 if reverse else 355)
    motion.advance(.25)
    light = frames[-1].card_lighting
    assert light == CardLighting(glow_color="#BCBCBC", shadow_color="#BC00BC", radius=100,
                                 intensity=.5, offset=18, angle=0, profile=start.profile)
    shadow, halo = light.effects()
    assert shadow.offset == Point(18, 0)
    assert shadow.color.a == halo.color.a == .5
    assert isinstance(halo, Glow if reverse else Bloom)
    motion.advance(.5)
    assert frames[-1] is motion.to_value and frames[-1].card_lighting is end


@pytest.mark.parametrize("hidden", [None, CardLighting(enabled=False), CardLighting(intensity=0)])
@pytest.mark.parametrize("show", [False, True])
def test_only_the_visible_lighting_fades_when_the_other_is_off(hidden, show):
    visible = CardLighting(glow_color="#A9330A", shadow_color="#FFE203", radius=9,
                           intensity=.8, offset=12, angle=204.5, profile="bloom")
    start, end = (hidden, visible) if show else (visible, hidden)
    motion, frames = _transition(start, end)
    motion.advance(.25)
    light = frames[-1].card_lighting
    assert light.intensity == pytest.approx(.2 if show else .6)
    assert replace(light, intensity=visible.intensity) == visible
    motion.advance(.75)
    assert frames[-1].card_lighting is end


def test_inactive_lighting_does_not_create_a_flash():
    off = CardLighting(enabled=False)
    for start, end in [(None, None), (None, off), (off, None), (off, replace(off, radius=4))]:
        motion, frames = _transition(start, end)
        motion.advance(.5)
        assert frames[-1].card_lighting is start


@pytest.mark.parametrize("reduce_source", [False, True])
def test_reduced_motion_at_either_end_skips_the_intermediate_lighting(reduce_source):
    first = replace(FUTURE_DARK, card_lighting=CardLighting(), reduced_motion=reduce_source)
    last = replace(FUTURE_LIGHT, card_lighting=CardLighting(angle=287),
                   reduced_motion=not reduce_source)
    frames = []
    motion = ThemeTransition(first, last, 1, frames.append).start()
    assert motion.status is AnimationStatus.COMPLETED
    assert frames == [first, last] and frames[-1] is last


def test_subpixel_rotation_across_zero_cannot_round_to_invalid_360_degrees():
    motion, frames = _transition(CardLighting(angle=0, radius=192),
                                 CardLighting(angle=359, radius=192))
    motion.advance(1e-15)
    assert frames[-1].card_lighting.angle == 0
    motion.advance(.25)
    assert frames[-1].card_lighting.angle == pytest.approx(359.75)
    assert frames[-1].card_lighting.radius == 192
