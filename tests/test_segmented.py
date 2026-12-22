"""Segment selection, presentation and routed input without a desktop."""

from dataclasses import replace

import pytest

from swirui import (
    FUTURE_DARK,
    FUTURE_LIGHT,
    AnimationController,
    App,
    Button,
    Component,
    SegmentedControl,
    Window,
    build_accessibility_tree,
    mount,
)
from swirui.core import AccessibilityRole
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Color, Point, Rect
from swirui.rendering.geometry import linear_contrast_ratio

_BOUNDS = Rect(12, 16, 108, 36)


@pytest.fixture
def controls():
    app = App(platform_backend=NullPlatformBackend())
    window = app.add_window(Window(width=340, height=168))
    clock = AnimationController(app, window)
    switch = SegmentedControl(("EN", "PL"), key="language", bounds=_BOUNDS,
                              accessible_name="Language", animations=clock)
    other = Button("Apply", bounds=Rect(12, 70, 120, 36))
    mount(window, Component(theme=replace(FUTURE_DARK, motion_duration=1)).add(switch, other))
    with app:
        yield window, switch, other, clock
        clock.dispose()


def _key(window, code, **options):
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.KEY_DOWN, window.native_handle, key_code=code, **options,
    ))


def _node(switch, suffix):
    return next(n for n in switch.build_scene_node().walk() if n.key == f"{switch.key}:{suffix}")


def test_programmatic_selection_is_immediate_and_exposes_the_choices():
    switch = SegmentedControl(("EN", "PL"), bounds=_BOUNDS, accessible_name="Language")
    changes = []
    switch.on("changed", changes.append)
    switch.selected_index = 1
    switch.selected_index = 1
    assert len(changes) == 1
    assert changes[0].data == {"index": 1, "old_index": 0, "value": "PL", "old_value": "EN"}
    node = build_accessibility_tree(switch)
    assert node.role == AccessibilityRole.GROUP and node.name == "Language"
    assert node.value_text == "PL"
    assert [item.name for item in node.children] == ["EN", "PL"]
    assert all(c.role == AccessibilityRole.RADIO and not c.focusable for c in node.children)
    assert [item.checked and item.selected for item in node.children] == [False, True]
    for bad in (-1, 2, .5, True):
        with pytest.raises(ValueError):
            switch.selected_index = bad
        with pytest.raises(ValueError):
            switch.segment_bounds(bad)
    assert switch.selected_index == 1 and len(changes) == 1


@pytest.mark.parametrize("labels", [(), ("One",), ("EN", " "), ("A\nB", "C"), "EN", ("EN", 1)])
def test_invalid_labels(labels):
    with pytest.raises((TypeError, ValueError)):
        SegmentedControl(labels, bounds=_BOUNDS)
    switch = SegmentedControl(("EN", "PL"), bounds=_BOUNDS)
    with pytest.raises((TypeError, ValueError)):
        switch.labels = labels
    assert switch.labels == ("EN", "PL")


def test_live_translation_refits_captions_without_restarting_selection(controls):
    window, switch, _, clock = controls
    window.focus_component(switch)
    _key(window, 0x27)
    clock.tick(.5)
    changes = []
    switch.on("changed", changes.append)
    halfway = _node(switch, "thumb").bounds
    labels = [" Tak ", "Nie"]
    switch.labels = labels
    labels[0] = "Yes"
    assert switch.labels == ("Tak", "Nie") and switch.selected_index == 1
    assert _node(switch, "thumb").bounds == halfway and clock.active_count == 1
    assert window.focused_component is switch and not changes
    tree = switch.accessibility_snapshot(focused=window.focused_component)
    assert tree.focused and tree.value_text == "Nie"
    assert [(n.name, n.checked) for n in tree.children] == [("Tak", False), ("Nie", True)]
    texts = {node.key: node.text for node in window.scene.walk() if node.text}
    assert (texts["language:label:0"], texts["language:label:1"]) == switch.labels
    scene = window.scene
    switch.labels = ["Tak", " Nie "]
    with pytest.raises(ValueError):
        switch.labels = ["Yes", "No", "Maybe"]
    assert window.scene is scene and not changes
    _key(window, 0x25)
    assert changes[0].data == {"index": 0, "old_index": 1, "value": "Tak", "old_value": "Nie"}


def test_pointer_hits_follow_scaled_and_translated_segment_boundary(controls):
    window, switch, _, _ = controls
    switch.visual_offset = Point(65, 14)
    switch.visual_scale = 1.5
    window._set_scale(1.5)
    # The displayed divider is at x=131 DIPs, beyond the original right edge.
    for x, expected in [(132, 1), (130, 0)]:
        for kind in (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_UP):
            window._apply_platform_event(PlatformEvent(
                kind, window.native_handle, button=PointerButton.LEFT,
                x=x * window.scale, y=48 * window.scale,
            ))
        assert switch.selected_index == expected


def test_single_tab_stop_with_visible_focus_and_arrow_navigation(controls):
    window, switch, other, _ = controls
    _key(window, 0x09)
    assert window.focused_component is switch
    assert switch.build_scene_node().fill == FUTURE_DARK.surface_color("focus")
    changes = []
    switch.on("changed", lambda event: changes.append(event.data["index"]))
    for modifier in ("alt", "meta", "ctrl"):
        _key(window, 0x27, **{modifier: True})
    for code in (0x27, 0x25, 0x23, 0x24):
        _key(window, code)
    assert changes == [1, 0, 1, 0]
    _key(window, 0x09)
    assert window.focused_component is other
    assert switch.build_scene_node().fill == FUTURE_DARK.surface_color("border")


@pytest.mark.parametrize("scale", [1, 1.5, 2])
def test_hit_rect_matches_logical_boundary_and_disabled_state(controls, scale):
    window, switch, other, _ = controls
    window._set_scale(scale)
    window.focus_component(other)

    def click(x, button=PointerButton.LEFT):
        for kind in (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_UP):
            window._apply_platform_event(PlatformEvent(
                kind, window.native_handle, button=button, x=x * scale, y=32 * scale,
            ))

    second = switch.segment_bounds(1)
    assert second == Rect(66, 16, 54, 36)
    click(second.x, PointerButton.RIGHT)
    assert switch.selected_index == 0
    click(second.x)
    assert switch.selected_index == 1 and window.focused_component is switch
    click(second.x - 1)
    assert switch.selected_index == 0
    switch.enabled = False
    click(second.x + 12)
    assert switch.selected_index == 0
    assert switch.build_scene_node().hit_test(Point(78, 32)) is None
    assert all(not item.enabled for item in build_accessibility_tree(switch).children)


@pytest.mark.parametrize("stop", ["reduced", "disabled", "unmount", "dispose"])
def test_motion_reverses_in_place_and_settles_on_interruption(controls, stop):
    window, switch, _, clock = controls

    def x():
        return _node(switch, "thumb").bounds.x

    start = x()
    switch.selected_index = 1
    assert switch.accessible_value_text == "PL" and x() == start
    assert clock.tick(.5) == 1
    halfway = x()
    assert halfway == pytest.approx(start + 27)
    switch.selected_index = 0
    assert x() == halfway and clock.active_count == 1
    clock.tick(.25)
    assert start < x() < halfway
    if stop == "reduced":
        window.root.theme = replace(FUTURE_LIGHT, reduced_motion=True)
    elif stop == "disabled":
        switch.enabled = False
    elif stop == "unmount":
        window.root.remove(switch)
    else:
        clock.dispose()
    assert clock.active_count == 0 and x() == start
    switch.selected_index = 1
    assert clock.active_count == 0 and x() == start + 54


def test_fitted_text_preserves_accessible_labels_and_theme_contrast(controls):
    window, switch, _, _ = controls
    poor = replace(FUTURE_DARK.palette, on_accent=FUTURE_DARK.palette.accent)
    for theme in (FUTURE_DARK, FUTURE_LIGHT, replace(FUTURE_DARK, palette=poor)):
        window.root.theme = theme
        label, thumb = _node(switch, "label:0"), _node(switch, "thumb")
        assert label.bounds.x + label.bounds.width / 2 == 39
        assert thumb.fill == theme.surface_color("accent")
        if theme.palette == poor:
            assert label.fill == Color(0, 0, 0)
            ink = label.fill
        else:
            assert label.fill == theme.text_color("on_accent")
            ink = theme.surface_color("on_accent")
        assert linear_contrast_ratio(ink, thumb.fill) >= 4.5

    switch = SegmentedControl(("English", "Polski"), bounds=_BOUNDS)
    label = _node(switch, "label:0")
    assert "…" in label.text and label.bounds.right < switch.segment_bounds(1).x
    assert build_accessibility_tree(switch).children[0].name == "English"
    switch.bounds = Rect(0, 0, 250, 36)
    assert _node(switch, "label:0").text == "English"
