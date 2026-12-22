"""Verify the optional drag readout through the retained scene and window dispatcher."""

from types import SimpleNamespace

import pytest

import swirui as ui
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Color, Point, Rect, WgpuRenderer
from swirui.rendering.geometry import linear_contrast_ratio
from swirui.widgets import color_plane

DOWN = PlatformEventKind.POINTER_DOWN
MOVE = PlatformEventKind.POINTER_MOVE
UP = PlatformEventKind.POINTER_UP


def _mount(**kwargs):
    window = ui.Window(width=500, height=400)
    bounds = kwargs.pop("bounds", Rect(24, 24, 420, 234))
    plane = ui.ColorPlane(bounds=bounds, value=Color.from_hex("#80408080"), key="ink", **kwargs)
    runtime = ui.mount(window, plane)
    return window, plane, runtime


def _pointer(window, kind, x, y, shift=False):
    window._apply_platform_event(PlatformEvent(
        kind, NativeWindowHandle(1), button=PointerButton.LEFT,
        x=x * window.scale, y=y * window.scale, shift=shift,
    ))


def _overlay(scene):
    return {node.key.split(":drag-preview:")[1]: node for node in scene.walk()
            if ":drag-preview:" in node.key}


def test_preview_can_be_toggled_mid_gesture_with_an_independent_start_swatch():
    window, plane, runtime = _mount(stacked=True)
    box = plane.plane_bounds()
    x, y = box.x + .2 * box.width, box.y + .7 * box.height
    assert not plane.drag_preview
    _pointer(window, DOWN, x, y)
    assert not _overlay(window.scene)
    plane.drag_preview = True
    pressed = window.scene
    before = plane.hex_value
    gen = runtime.generation
    _pointer(window, MOVE, x + 60, y - 45, True)
    assert runtime.generation == gen + 1
    first = _overlay(pressed)
    live = _overlay(window.scene)
    assert first["hex"].text == before != plane.hex_value == live["hex"].text
    assert first["start"].fill == live["start"].fill == Color.from_srgb_hex("#80408080")
    assert live["current"].fill == color_plane._linear_color(plane.value)
    assert live["current"].bounds.width > live["start"].bounds.width
    assert "base" in live and live["channels"].text == "S 21.5  V 33.4"
    assert first["edge"].fill != live["edge"].fill
    plane.drag_preview = False
    assert not _overlay(window.scene)
    assert window.pointer_capture_component is plane
    plane.drag_preview = True
    assert _overlay(window.scene)["start"].fill == first["start"].fill
    _pointer(window, UP, x + 60, y - 45, True)
    assert not _overlay(window.scene)


@pytest.mark.parametrize("ending", ["release", "capture_loss", "blur", "disable", "hide"])
def test_stationary_thumb_press_and_interruption_repaint_without_emitting_a_color(ending):
    window, plane, _ = _mount(drag_preview=True)
    plane.set_hex("#FF00FFFF")
    changes = []
    plane.on("color_changed", changes.append)
    x, y = plane.plane_bounds().right, plane.plane_bounds().y
    window.focus_component(plane)
    _pointer(window, DOWN, x, y)
    nodes = _overlay(window.scene)
    assert nodes["channels"].text == "S 100  V 100" and "base" not in nodes
    if ending == "release":
        _pointer(window, UP, x, y)
    elif ending == "capture_loss":
        window.release_pointer_capture(plane)
    elif ending == "blur":
        window.focus_component(None)
    elif ending == "disable":
        plane.enabled = False
        plane.enabled = True
    else:
        plane.visible = False
        plane.visible = True
    assert not _overlay(window.scene)
    _pointer(window, MOVE, x - 40, y + 40)
    assert window.pointer_capture_component is None and not changes


@pytest.mark.parametrize("channel", ["hue", "alpha", "saturation"])
@pytest.mark.parametrize("theme", [ui.FUTURE_DARK, ui.FUTURE_LIGHT])
def test_overlay_tracks_channels_without_obscuring_the_handle_or_stealing_input(theme, channel):
    window, plane, _ = _mount(theme=theme, drag_preview=True)
    window._set_scale(1.5)
    box = plane.track_bounds(channel)
    x, y = box.x + .35 * box.width, box.y + box.height / 2
    _pointer(window, DOWN, x, y)
    for dx, dy in ((0, 0), (0, -38), (115, 83), (-400, -400), (320, 80)):
        _pointer(window, MOVE, x + dx, y + dy, True)
        data = _overlay(window.scene)
        assert data["hex"].text == plane.hex_value
        symbol = {"hue": "H ", "alpha": "α ", "saturation": "S "}[channel]
        assert data["channels"].text.startswith(symbol)
        assert linear_contrast_ratio(data["hex"].fill, data["surface"].fill) >= 4.5
        for n in data.values():
            assert not n.hit_testable
            assert plane.bounds.contains(Point(n.bounds.x, n.bounds.y))
            assert plane.bounds.contains(Point(n.bounds.right, n.bounds.bottom))
        popup = data["surface"].bounds
        assert not popup.contains(Point(x + dx, y + dy))
        handle = next(n.bounds for n in window.scene.walk() if n.key == "ink:handle:outline")
        assert popup.intersection(handle) is None
        assert window.scene.hit_test_xy(popup.x + 30, popup.y + 20).key == plane.key


def test_readout_adapts_to_reflow_and_omits_itself_when_no_position_is_safe():
    window, plane, _ = _mount(drag_preview=True)
    box = plane.plane_bounds()
    _pointer(window, DOWN, box.x + 4, box.y + 5)
    assert "channels" in _overlay(window.scene)
    plane.bounds = Rect(10, 20, 366, 122)
    assert set(_overlay(window.scene)) >= {"hex", "current", "start"}
    assert "channels" not in _overlay(window.scene)
    plane.bounds = Rect(10, 20, 96, 60)
    assert not _overlay(window.scene)
    assert window.pointer_capture_component is plane
    plane.bounds = Rect(24, 24, 420, 234)
    assert _overlay(window.scene)["hex"].text == plane.hex_value


def test_focus_follows_rounded_theme_corners_without_shifting_the_palette():
    window, plane, _ = _mount(theme=ui.FUTURE_DARK)
    original = plane.plane_bounds()
    window.focus_component(plane)
    for theme in (ui.FUTURE_DARK, ui.FUTURE_LIGHT):
        plane.theme = theme
        face = window.scene.root
        assert face.fill == theme.surface_color("focus")
        inset, = (n for n in face.children if n.key == "ink:inset")
        assert inset.bounds == Rect(27, 27, 414, 228)
        assert inset.corner_radius.top_left == face.corner_radius.top_left - 3
        assert inset.fill == theme.surface_color("surface") and not inset.hit_testable
        assert plane.plane_bounds() == original
    window.focus_component(None)
    assert window.scene.root.fill == ui.FUTURE_LIGHT.surface_color("surface")
    assert not any(n.key == "ink:inset" for n in window.scene.walk())


def test_preview_does_not_expand_native_color_fields(monkeypatch):
    window, plane, _ = _mount(drag_preview=True, stacked=True, show_alpha=False)
    renderer = WgpuRenderer(native_module=SimpleNamespace(supports_color_fields=True))
    monkeypatch.setattr(color_plane, "_plane_colors", lambda _: pytest.fail("Expanded tiles"))
    box = plane.plane_bounds()
    _pointer(window, DOWN, box.x + 40, box.y + 32)
    rectangles, texts, _, paths, _ = renderer._ordered_payload(window, window.scene).payload
    assert not any(paths)
    assert sum(len(r) == 21 for batch in rectangles for r in batch) == 2
    assert sum(map(len, texts)) == 2
