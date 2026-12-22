"""Retained color accuracy and routed swatch input without a desktop."""

import pytest

from swirui import (
    FUTURE_DARK,
    FUTURE_LIGHT,
    App,
    Button,
    ColorSwatch,
    Component,
    Window,
    build_accessibility_tree,
    mount,
)
from swirui.core import AccessibilityRole
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Color, Point, Rect

_BOUNDS = Rect(14, 10, 166, 40)


def _nodes(swatch):
    return {node.key: node for node in swatch.build_scene_node().walk()}


def test_hex_and_encoded_color_setters_publish_once_and_update_semantics():
    swatch = ColorSwatch("#7345ff", bounds=_BOUNDS)
    old = Color.from_hex("#7345FF")
    assert swatch.value == old and swatch.hex_value == "#7345FF"
    assert swatch.hex_value in swatch.accessible_name
    events = []
    swatch.on("color_changed", events.append)
    assert swatch.set_hex("#7345FFFF") is swatch
    swatch.value = old
    assert events == []

    new = Color.from_hex("#49ABC180")
    swatch.value = new
    swatch.set_hex("#49abc180")
    assert len(events) == 1 and events[0].source is swatch
    assert events[0].data["old_value"] == old and events[0].data["value"] == new
    assert events[0].data["hex_value"] == swatch.hex_value == "#49ABC180"
    node = build_accessibility_tree(swatch)
    assert node.value_text == swatch.hex_value and swatch.hex_value in node.name

    swatch.set_hex("#49abc100")
    assert swatch.hex_value == "#49ABC100" and swatch.value.a == 0
    swatch.set_hex("#49abc1")
    assert swatch.hex_value == "#49ABC1" and len(events) == 3


def test_invalid_values_cannot_partially_update_color_or_accessibility():
    swatch = ColorSwatch("#7345FF", bounds=_BOUNDS)
    initial = build_accessibility_tree(swatch)
    events = []
    swatch.on("color_changed", events.append)
    for invalid in ("#123", "#00FF00A", "#FFHHFF", "#1122334455"):
        with pytest.raises(ValueError):
            swatch.set_hex(invalid)
    with pytest.raises(ValueError):
        swatch.value = Color(float("nan"), .5, 0)
    assert build_accessibility_tree(swatch) == initial
    assert swatch.value == Color.from_hex("#7345FF") and not events


@pytest.mark.parametrize(("value", "ink"), [
    ("#000000", Color(1, 1, 1)), ("#FFFFFF", Color(0, 0, 0)), ("#00000000", Color(0, 0, 0)),
])
def test_selection_mark_contrasts_with_the_actual_sample(value, ink):
    swatch = ColorSwatch(value, bounds=_BOUNDS, key="sample", selected=True)
    mark = _nodes(swatch)["sample:mark"]
    assert mark.fill == ink and not mark.hit_testable
    sample = _nodes(swatch)["sample:swatch"].bounds
    assert sample.x <= mark.bounds.x < mark.bounds.right <= sample.right
    assert sample.y <= mark.bounds.y < mark.bounds.bottom <= sample.bottom
    swatch.selected = False
    assert "sample:mark" not in _nodes(swatch)


def test_scene_decodes_srgb_only_for_paint_and_preserves_sub_byte_precision():
    color = Color(.5, .02, .125, .7)
    swatch = ColorSwatch(color, bounds=_BOUNDS, key="sample")
    assert swatch.value == color
    nodes = _nodes(swatch)
    paint = nodes["sample:swatch"].fill
    assert paint.r == pytest.approx(((.5 + .055) / 1.055) ** 2.4)
    assert paint.g == pytest.approx(.02 / 12.92) and paint.a == .7
    checks = {n.fill for key, n in nodes.items() if key.startswith("sample:checker:")}
    assert len(checks) == 2
    swatch.set_hex("#7345FF")
    nodes = _nodes(swatch)
    assert nodes["sample:swatch"].fill == Color.from_srgb_hex("#7345FF")
    assert not any(key.startswith("sample:checker:") for key in nodes)
    assert nodes["sample:content"].text == "#7345FF"


@pytest.mark.parametrize("size", [(0, 0), (1, 3), (22, 30), (46, 24), (83.5, 32)])
def test_compact_selected_swatch_stays_within_its_hit_area(size):
    bounds = Rect(12.5, 17, *size)
    swatch = ColorSwatch("#7345FF80", bounds=bounds)
    swatch.selected = True
    root = swatch.build_scene_node()
    assert root.bounds == bounds
    for node in root.walk():
        if node is root:
            continue
        assert not node.hit_testable
        assert bounds.x <= node.bounds.x <= node.bounds.right <= bounds.right + 1e-8
        assert bounds.y <= node.bounds.y <= node.bounds.bottom <= bounds.bottom + 1e-8
    if min(size) >= 20:
        assert root.hit_test(Point(bounds.x + 10, bounds.y + 10)) is root


@pytest.fixture
def controls():
    app = App(platform_backend=NullPlatformBackend())
    window = app.add_window(Window(width=320, height=160))
    swatch = ColorSwatch("#7345FF", key="sample", bounds=_BOUNDS, accessible_name="Glow color")
    other = Button("Apply", bounds=Rect(14, 70, 100, 36))
    mount(window, Component(theme=FUTURE_DARK).add(swatch, other))
    with app:
        yield window, swatch, other


def _key(window, code, **options):
    for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
        window._apply_platform_event(PlatformEvent(
            kind, window.native_handle, key_code=code, **options,
        ))


def test_distinct_values_with_the_same_hex_still_repaint_the_sample(controls):
    window, swatch, _ = controls
    swatch.value = Color(.5, .15, .6)
    first_code = swatch.hex_value
    changes = []
    swatch.on("color_changed", changes.append)
    swatch.value = Color(.5001, .15, .6)
    assert swatch.hex_value == first_code and len(changes) == 1
    sample = next(node for node in window.scene.walk() if node.key == "sample:swatch")
    assert sample.fill.r == pytest.approx(((.5001 + .055) / 1.055) ** 2.4)


def test_keyboard_focus_and_selection_remain_distinct_across_theme_changes(controls):
    window, swatch, other = controls
    clicks = []
    swatch.on("click", clicks.append)
    _key(window, 0x09)
    assert window.focused_component is swatch
    assert any(node.key == "sample:focus-gap" for node in window.scene.walk())
    _key(window, 0x20, ctrl=True)
    _key(window, 0x0D)
    _key(window, 0x20)
    assert len(clicks) == 2 and not swatch.selected
    swatch.selected = True
    swatch.set_hex("#83abf080")
    painted = {n.key: n for n in window.scene.walk()}
    assert painted["sample:content"].text == "#83ABF080"
    assert painted["sample:swatch"].fill == Color.from_srgb_hex("#83ABF080")
    generation = window.scene.generation
    swatch.set_hex("#83ABF080")
    assert window.scene.generation == generation
    window.root.theme = FUTURE_LIGHT
    node = build_accessibility_tree(window.root, focused=window.focused_component).find("sample")
    assert node.role is AccessibilityRole.BUTTON and node.focused and node.focusable
    assert node.name == "Glow color" and node.value_text == "#83ABF080"
    assert node.checked and node.selected
    _key(window, 0x09)
    nodes = {n.key: n for n in window.scene.walk()}
    assert window.focused_component is other
    assert "sample:focus-gap" not in nodes and "sample:selected" in nodes
    assert nodes["sample:swatch"].fill == Color.from_srgb_hex("#83ABF080")


def test_sample_and_label_use_one_click_target_and_disable_cancels_a_press(controls):
    window, swatch, other = controls
    window._set_scale(1.5)
    window.focus_component(other)
    clicks = []
    swatch.on("click", clicks.append)

    def pointer(kind, x, button=PointerButton.LEFT):
        window._apply_platform_event(PlatformEvent(
            kind, window.native_handle, x=x * window.scale, y=30 * window.scale, button=button,
        ))

    down, up = PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_UP
    for button, x in [(PointerButton.RIGHT, 30), (PointerButton.LEFT, 30),
                      (PointerButton.LEFT, 96)]:
        pointer(down, x, button)
        pointer(up, x, button)
    assert window.focused_component is swatch
    assert len(clicks) == 2 and all(e.source is swatch for e in clicks)
    pointer(down, 30)
    swatch.enabled = False
    pointer(up, 30)
    _key(window, 0x20)
    assert not build_accessibility_tree(swatch).enabled
    assert swatch.build_scene_node().hit_test(Point(30, 30)) is None
    swatch.enabled = True
    pointer(up, 30)
    assert len(clicks) == 2
