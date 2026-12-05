from __future__ import annotations

from dataclasses import replace

import pytest

from swirui import FUTURE_DARK, FUTURE_LIGHT, ColorPicker, Panel, Window, mount
from swirui.core import AccessibilityRole
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Color, Rect, SceneNode


@pytest.mark.parametrize(("theme", "accent", "role"), [
    (FUTURE_DARK, "#15171F", "text"),
    (FUTURE_LIGHT, "#FFFFFF", "text"),
    (FUTURE_LIGHT, "#777777", "text"),
    (FUTURE_LIGHT, "#686868", "accent"),
])
def test_active_channel_ink_and_marker_follow_the_palette(theme, accent, role):
    picker = ColorPicker(bounds=Rect(16, 18, 360, 170), key="ink")
    panel = Panel(bounds=Rect(0, 0, 400, 220), theme=theme).add(picker)
    picker.activate_channel("saturation")
    panel.theme = theme.with_accent(accent)
    nodes = {node.key: node for node in picker.build_scene_node().walk()}
    label = nodes["ink:label:saturation"]
    assert label.fill == panel.theme.text_color(role)
    assert nodes["ink:label:hue"].fill == panel.theme.text_color("muted")
    marker = nodes["ink:channel-marker:saturation"]
    assert marker.fill == panel.theme.surface_color(role)
    assert not marker.hit_testable
    assert picker.track_bounds("hue").right < marker.bounds.x
    assert marker.bounds.right <= label.bounds.x
    assert "ink:channel-marker:hue" not in nodes

    picker.enabled = False
    disabled = {node.key: node for node in picker.build_scene_node().walk()}
    assert disabled["ink:label:saturation"].fill == panel.theme.text_color("disabled_text")
    assert "ink:channel-marker:saturation" not in disabled


@pytest.mark.parametrize(("surface", "accent", "text", "expected"), [
    ("#FFFFFF", "#00000008", "#333333", "#333333"),
    ("#FFFFFF", "#000000FE", "#333333", "#000000FE"),
    ("#FFFFFF", "#FFFFFF", "#EEEEEE", "#000000"),
    ("#181818", "#202020", "#242424", "#FFFFFF"),
    ("#FFFFFF80", "#121212", "#333333", "#333333"),
])
def test_active_label_with_transparent_or_low_contrast_inks(surface, accent, text, expected):
    palette = replace(FUTURE_LIGHT.palette, surface=surface, accent=accent, text=text)
    picker = ColorPicker(bounds=Rect(0, 0, 360, 200), theme=replace(FUTURE_LIGHT, palette=palette))
    label = next(n for n in picker.build_scene_node().walk() if n.key.endswith(":label:hue"))
    assert label.fill == Color.from_hex(expected)


@pytest.mark.parametrize("alpha", [True, False])
def test_compact_channel_geometry_and_pointer_capture_survive_resize(alpha):
    picker = ColorPicker(bounds=Rect(16, 18, 360, 170), show_alpha=alpha, key="ink",
                         value=Color.from_hex("#6699CC80"))
    window = Window(width=400, height=320)
    runtime = mount(window, picker)
    try:
        hue, saturation, value = (picker.track_bounds(c) for c in ("hue", "saturation", "value"))
        assert hue.y == saturation.y and hue.right < saturation.x
        assert value.y > hue.bottom and value.x == hue.x
        last = picker.track_bounds(picker.channels[-1])
        assert last.bottom + 4 <= picker.bounds.bottom
        selected = picker.channels[-1]
        old_hue = picker.channel_value("hue")

        def pointer(kind, x, y):
            window._apply_platform_event(PlatformEvent(kind, NativeWindowHandle(1),
                                         x=x, y=y, button=PointerButton.LEFT))

        pointer(PlatformEventKind.POINTER_DOWN, (hue.right + saturation.x) / 2, hue.y + 8)
        assert window.pointer_capture_component is None
        pointer(PlatformEventKind.POINTER_DOWN, last.x + last.width / 4, last.y + 8)
        assert picker.active_channel == selected and window.pointer_capture_component is picker
        assert picker.channel_value(selected) == pytest.approx(.25)
        pointer(PlatformEventKind.POINTER_MOVE, hue.x - 10, hue.y)
        assert picker.channel_value(selected) == 0 and picker.channel_value("hue") == old_hue
        picker.bounds = Rect(16, 18, 360, 300)
        full = picker.track_bounds(selected)
        assert full.width == 332 and full.x == hue.x
        pointer(PlatformEventKind.POINTER_UP, full.right, full.y + 8)
        assert picker.channel_value(selected) == 1 and window.pointer_capture_component is None
        picker.bounds = Rect(16, 18, 230, 170)
        assert picker.track_bounds("saturation").x == picker.track_bounds("hue").x
    finally:
        runtime.unmount()


@pytest.mark.parametrize("height", [170, 300])
@pytest.mark.parametrize("part", ["label", "value"])
def test_channel_caption_selects_the_target_for_keyboard_edits(height, part):
    window = Window(width=400, height=340)
    picker = ColorPicker(bounds=Rect(16, 18, 360, height), value=Color.from_hex("#CA795DBF"))
    mount(window, picker)
    track = picker.track_bounds("alpha")
    changes = []
    picker.on("color_changed", changes.append)
    x = track.x + 10 if part == "label" else track.right - 12
    # The last pixels of the caption also lie in the track's padded hit target.
    y = track.y - 8 if part == "label" else track.y - 2

    def pointer(kind, px, py):
        window._apply_platform_event(PlatformEvent(kind, NativeWindowHandle(1), x=px, y=py,
                                                   button=PointerButton.LEFT))

    pointer(PlatformEventKind.POINTER_DOWN, x, y)
    assert window.focused_component is picker and picker.active_channel == "alpha"
    assert window.pointer_capture_component is None
    pointer(PlatformEventKind.POINTER_MOVE, track.x, track.y + 8)
    pointer(PlatformEventKind.POINTER_UP, track.x, track.y + 8)
    assert picker.hex_value == "#CA795DBF" and not changes
    snapshot = picker.accessibility_snapshot(focused=picker)
    assert [node.name for node in snapshot.children if node.active] == ["Alpha"]
    window._apply_platform_event(PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1),
                                               key_code=0x27))
    assert picker.hex_value == "#CA795DC2" and len(changes) == 1


def test_thumb_tip_remains_draggable_beside_selectable_captions():
    window = Window(width=400, height=230)
    picker = ColorPicker(bounds=Rect(16, 18, 360, 170), value=Color.from_hex("#CA795DBF"))
    mount(window, picker)
    track = picker.track_bounds("alpha")
    tip = next(n for n in window.scene.walk() if n.key == f"{picker.key}:thumb-outline:alpha")
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.POINTER_DOWN, NativeWindowHandle(1), button=PointerButton.LEFT,
        x=tip.bounds.x + tip.bounds.width / 2, y=track.y - 2,
    ))
    assert picker.active_channel == "alpha" and window.pointer_capture_component is picker
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.POINTER_UP, NativeWindowHandle(1), button=PointerButton.LEFT,
        x=track.right + 8, y=track.bottom + 8,
    ))
    assert picker.hex_value == "#CA795DFF" and window.pointer_capture_component is None


@pytest.mark.parametrize(("channel", "hex_value"), [
    ("hue", "#CA795DBF"), ("saturation", "#CA795DBF"), ("value", "#CA795DBF"),
    ("alpha", "#CA795DBF"), ("alpha", "#CA795D00"), ("alpha", "#CA795DFF"),
])
def test_channel_thumb_keeps_exact_value_and_grab_position(channel, hex_value):
    picker = ColorPicker(bounds=Rect(16, 18, 360, 170), value=Color.from_hex(hex_value))
    window = Window(width=400, height=230)
    mount(window, picker)
    track = picker.track_bounds(channel)
    thumb = next(n.bounds for n in window.scene.walk() if n.key == f"{picker.key}:thumb:{channel}")
    start = picker.channel_value(channel)
    direction = 1 if start <= .5 else -1
    grab = thumb.x + (2.5 if direction > 0 else .5)
    changes = []
    picker.on("color_changed", changes.append)

    def pointer(kind, x, y):
        window._apply_platform_event(PlatformEvent(kind, NativeWindowHandle(1), x=x, y=y,
                                                   button=PointerButton.LEFT))

    y = track.y - 2
    pointer(PlatformEventKind.POINTER_DOWN, grab, y)
    assert picker.active_channel == channel and window.pointer_capture_component is picker
    assert picker.channel_value(channel) == start and not changes
    pointer(PlatformEventKind.POINTER_MOVE, grab + direction * 10, y)
    assert picker.channel_value(channel) == pytest.approx(start + direction * 10 / track.width)
    pointer(PlatformEventKind.POINTER_UP, grab, track.bottom + 10)
    assert picker.channel_value(channel) == start and picker.hex_value == hex_value
    assert len(changes) == 2 and window.pointer_capture_component is None


def test_thumb_grab_follows_a_reflowed_track_and_ends_on_capture_loss():
    picker = ColorPicker(bounds=Rect(16, 18, 360, 170), value=Color.from_hex("#CA795DBF"))
    window = Window(width=450, height=350)
    mount(window, picker)
    start = picker.channel_value("alpha")
    track = picker.track_bounds("alpha")
    offset = 2.0

    def pointer(kind, x, y):
        window._apply_platform_event(PlatformEvent(kind, NativeWindowHandle(1), x=x, y=y,
                                                   button=PointerButton.LEFT))

    pointer(PlatformEventKind.POINTER_DOWN, track.x + start * track.width + offset, track.y + 8)
    picker.bounds = Rect(20, 20, 420, 300)
    full = picker.track_bounds("alpha")
    pointer(PlatformEventKind.POINTER_MOVE, full.x + .625 * full.width + offset, full.bottom + 5)
    assert picker.channel_value("alpha") == pytest.approx(.625)
    window.release_pointer_capture(picker)
    pointer(PlatformEventKind.POINTER_UP, full.right, full.y)
    assert picker.channel_value("alpha") == pytest.approx(.625)
    pointer(PlatformEventKind.POINTER_DOWN, full.x + full.width / 4, full.y + 8)
    pointer(PlatformEventKind.POINTER_UP, full.x + full.width / 4, full.y + 8)
    assert picker.channel_value("alpha") == .25


def test_compact_picker_keeps_hex_and_channel_text_at_the_authored_size():
    picker = ColorPicker(bounds=Rect(10, 20, 300, 138), key="ink")
    scene = {node.key: node for node in picker.build_scene_node().walk()}
    swatch, code = scene["ink:preview"], scene["ink:hex"]
    assert swatch.bounds.height == code.bounds.height == 28
    assert code.font_size == 18 and code.bounds.y == swatch.bounds.y
    assert scene["ink:label:hue"].bounds.y > code.bounds.bottom
    assert scene["ink:label:saturation"].bounds.x > picker.track_bounds("hue").right
    assert scene["ink:thumb-outline:alpha"].bounds.bottom <= picker.bounds.bottom
    picker.bounds = Rect(10, 20, 300, 246)
    assert picker.track_bounds("alpha") == Rect(24, 244, 272, 18)


def test_neutral_edits_redraw_channels_before_the_output_color_changes():
    picker = ColorPicker(bounds=Rect(10, 10, 370, 300), value=Color.from_hex("#808080"),
                         key="ink")
    window = Window(width=400, height=340)
    runtime = mount(window, picker)
    changes = []
    picker.on("color_changed", lambda event: changes.append(event.data["hex_value"]))
    try:
        def visible(suffix):
            return next(n for n in window.scene.walk() if n.key == "ink:" + suffix)

        before = visible("thumb:hue").bounds.x
        picker.set_channel_value("hue", 2 / 3)
        assert visible("value:hue").text == "240°"
        assert visible("thumb:hue").bounds.x > before
        assert picker.accessibility_snapshot().children[0].value == pytest.approx(240)
        assert picker.hex_value == "#808080FF" and not changes
        generation = runtime.generation
        picker.set_channel_value("hue", 2 / 3)
        assert runtime.generation == generation

        picker.set_hex("#000000")
        picker.set_channel_value("saturation", 0.5)
        assert visible("value:saturation").text == "50%"
        assert changes == ["#000000FF"]
        picker.set_channel_value("value", 1)
        assert changes == ["#000000FF", "#8080FFFF"]

        picker.set_hex("#1166EE")
        generation = runtime.generation
        picker.set_hex("#1166EE")
        assert runtime.generation == generation
        picker.set_hex("#FF0000")
        picker.set_channel_value("hue", 1)
        assert visible("value:hue").text == "360°"
        picker.value = picker.value
        assert picker.channel_value("hue") == 1
        picker.set_hex("#FF000080")
        assert picker.channel_value("hue") == 1 and picker.hex_value == "#FF000080"
    finally:
        runtime.unmount()


def test_assigning_gray_or_black_preserves_only_the_undefined_channels():
    picker = ColorPicker(bounds=Rect(0, 0, 320, 240), value=Color.from_hex("#00FF00"))
    picker.set_hex("#00000080")
    assert picker.channel_value("hue") == pytest.approx(1 / 3)
    assert picker.channel_value("saturation") == 1
    assert picker.hex_value == "#00000080"
    picker.set_hex("#88888840")
    assert picker.channel_value("saturation") == 0
    assert picker.channel_value("hue") == pytest.approx(1 / 3)
    picker.set_channel_value("saturation", 1)
    assert picker.hex_value == "#00880040"
    picker.set_hex("#FF00FF")
    assert picker.channel_value("hue") == pytest.approx(5 / 6)


def test_color_picker_round_trip_channels_and_hex() -> None:
    picker = ColorPicker(
        bounds=Rect(0.0, 0.0, 420.0, 300.0),
        value=Color.from_hex("#336699CC"),
        key="picker",
    )

    assert picker.hex_value == "#336699CC"
    assert picker.channels == ("hue", "saturation", "value", "alpha")
    assert picker.active_channel == "hue"

    changes: list[str] = []
    picker.on("color_changed", lambda event: changes.append(event.data["hex_value"]))
    picker.activate_channel("saturation").set_channel_value("saturation", 1.0)
    assert picker.channel_value("saturation") == pytest.approx(1.0)
    assert changes[-1] == picker.hex_value

    picker.set_hex("#0088FFFF")
    assert picker.hex_value == "#0088FFFF"
    assert picker.value.a == pytest.approx(1.0)


def test_color_picker_scene_uses_stable_channel_keys() -> None:
    picker = ColorPicker(
        bounds=Rect(12.0, 20.0, 500.0, 300.0),
        value=Color.from_hex("#FF6600AA"),
        key="brand",
    )

    scene = picker.build_scene_node()
    keys = {node.key for node in scene.walk()}
    assert "brand:preview" in keys
    assert "brand:hex" in keys
    assert "brand:thumb:hue" in keys
    assert "brand:thumb:saturation" in keys
    assert "brand:thumb:value" in keys
    assert "brand:thumb:alpha" in keys
    assert "brand:track:hue:0" in keys
    assert "brand:track:hue:15" in keys

    hue_track = picker.track_bounds("hue")
    alpha_track = picker.track_bounds("alpha")
    assert hue_track.width == pytest.approx(472.0)
    assert alpha_track.y > hue_track.y


def test_adding_gradient_and_checker_tiles_takes_at_most_linear_comparisons(monkeypatch):
    compare = SceneNode.__eq__
    comparisons = 0

    def counted(left, right):
        nonlocal comparisons
        if isinstance(right, SceneNode) and (":track:" in right.key or ":checker:" in right.key):
            comparisons += 1
        return compare(left, right)

    monkeypatch.setattr(SceneNode, "__eq__", counted)
    picker = ColorPicker(bounds=Rect(0, 0, 488, 282), key="ink")
    nodes = picker.build_scene_node().children
    tiles = [node for node in nodes if ":track:" in node.key or ":checker:" in node.key]
    assert len(tiles) > 500
    assert comparisons <= 2 * len(tiles)


def test_picker_reuses_strip_geometry_across_color_edits_and_resizes_it_to_fit() -> None:
    picker = ColorPicker(bounds=Rect(13.5, 19, 488.3, 282), key="ink")
    before = {node.key: node for node in picker.build_scene_node().children}
    picker.set_channel_value("hue", .25)
    after = {node.key: node for node in picker.build_scene_node().children}

    first = before["ink:track:saturation:0"]
    assert first.path is not None and first.path is before["ink:track:saturation:1"].path
    assert after[first.key].path is first.path
    assert after[first.key] is not first and after[first.key].fill != first.fill
    assert list(after) == list(before)

    picker.bounds = Rect(20.5, 30, 344.7, 170)
    resized = picker.build_scene_node()
    strips = [node for node in resized.children if node.key.startswith("ink:track:saturation:")]
    track = picker.track_bounds("saturation")
    assert strips[0].path is not first.path and strips[0].bounds.x == track.x
    assert strips[-1].bounds.right == pytest.approx(track.right)
    for node in strips:
        assert node.path is not None
        assert node.path.bounds == Rect(0, 0, node.bounds.width, node.bounds.height)


def test_color_picker_accessibility_exposes_each_channel() -> None:
    picker = ColorPicker(
        bounds=Rect(0.0, 0.0, 460.0, 300.0),
        value=Color.from_hex("#62E5FF80"),
        key="a11y-picker",
    )
    picker.activate_channel("alpha")

    snapshot = picker.accessibility_snapshot(focused=picker)
    assert snapshot.role is AccessibilityRole.GROUP
    assert snapshot.focused is True
    assert snapshot.value_text == picker.hex_value
    assert snapshot.column_count == 4
    assert len(snapshot.children) == 4
    assert all(child.role is AccessibilityRole.SLIDER for child in snapshot.children)
    alpha = snapshot.children[-1]
    assert alpha.name == "Alpha"
    assert alpha.selected is True
    assert alpha.max_value == pytest.approx(100.0)
    assert alpha.value == pytest.approx(50.196078, rel=1e-5)


def test_color_picker_without_alpha_keeps_opaque_contract() -> None:
    picker = ColorPicker(
        bounds=Rect(0.0, 0.0, 420.0, 250.0),
        value=Color.from_hex("#33669940"),
        show_alpha=False,
        key="opaque",
    )

    assert picker.channels == ("hue", "saturation", "value")
    assert picker.hex_value == "#336699"
    assert picker.value.a == pytest.approx(1.0)
    with pytest.raises(ValueError, match="not available"):
        picker.activate_channel("alpha")
    with pytest.raises(ValueError, match="not available"):
        picker.track_bounds("alpha")


def test_color_picker_adjustment_is_bounded() -> None:
    picker = ColorPicker(
        bounds=Rect(0.0, 0.0, 420.0, 300.0),
        value=Color.from_hex("#00FF00FF"),
    )
    picker.activate_channel("value")
    picker.set_channel_value("value", 0.02)
    picker.adjust_active(-10, coarse=True)
    assert picker.channel_value("value") == pytest.approx(0.0)
    picker.adjust_active(20, coarse=True)
    assert picker.channel_value("value") == pytest.approx(1.0)
