"""Exercise ColorPlane through the same window event routing as a mounted app."""

import pytest

from swirui import ColorPlane, Label, Panel, Window, mount
from swirui.core import AccessibilityRole, Event
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Color, Rect

DOWN = PlatformEventKind.POINTER_DOWN
MOVE = PlatformEventKind.POINTER_MOVE
UP = PlatformEventKind.POINTER_UP


def _mount(*, show_alpha: bool = True) -> tuple[Window, ColorPlane, list[Event]]:
    plane = ColorPlane(
        bounds=Rect(16, 20, 364, 290), value=Color.from_hex("#40804080"),
        show_alpha=show_alpha, accessible_name="Stop color",
    )
    window = Window(width=480, height=380)
    mount(window, plane)
    changes: list[Event] = []
    plane.on("color_changed", changes.append)
    return window, plane, changes


def _pointer(window: Window, kind: PlatformEventKind, x: float, y: float) -> None:
    window._apply_platform_event(
        PlatformEvent(kind, NativeWindowHandle(1), x=x, y=y, button=PointerButton.LEFT)
    )


def _key(window: Window, code: int, *, shift: bool = False) -> None:
    window._apply_platform_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=code, shift=shift)
    )


def test_plane_updates_both_axes_in_one_event_and_clamps_captured_drag() -> None:
    window, plane, changes = _mount()
    box = plane.plane_bounds()
    start = plane.value
    _pointer(window, DOWN, box.x + .75 * box.width, box.y + .25 * box.height)
    assert window.focused_component is plane and window.pointer_capture_component is plane
    assert len(changes) == 1
    data = changes[0].data
    assert data["old_value"] == start and data["value"] == plane.value
    assert data["hex_value"] == plane.hex_value == "#30BF3080"
    assert data["input_event"] is not None
    assert plane.channel_value("saturation") == pytest.approx(.75)
    assert plane.channel_value("value") == pytest.approx(.75)

    _pointer(window, MOVE, -10, -10)
    assert plane.hex_value == "#FFFFFF80"
    _pointer(window, MOVE, box.right + 30, box.y - 20)
    assert plane.hex_value == "#00FF0080"
    _pointer(window, UP, box.right + 30, box.y - 20)
    assert len(changes) == 3 and window.pointer_capture_component is None


def test_off_center_thumb_grab_preserves_precision_and_ends_on_capture_loss() -> None:
    window, plane, changes = _mount()
    box = plane.plane_bounds()
    x = box.x + box.width * .5 + 3
    y = box.y + box.height * (1 - 128 / 255) - 2
    start = plane.value
    _pointer(window, DOWN, x, y)
    assert window.pointer_capture_component is plane and not changes
    _pointer(window, MOVE, x + 12, y + 10)
    assert plane.channel_value("saturation") == pytest.approx(.5 + 12 / box.width)
    assert plane.channel_value("value") == pytest.approx(128 / 255 - 10 / box.height)
    # Reflow to the compact layout while still holding the same spot on the handle.
    plane.bounds = Rect(24, 16, 360, 150)
    box = plane.plane_bounds()
    _pointer(window, MOVE, box.x + box.width * .5 + 3, box.y + box.height * (1 - 128 / 255) - 2)
    assert plane.value == start and len(changes) == 2
    window.release_pointer_capture(plane)
    _pointer(window, MOVE, box.x, box.y)
    _pointer(window, UP, box.right, box.bottom)
    assert plane.value == start and len(changes) == 2


def test_hue_on_gray_is_remembered_when_saturation_returns() -> None:
    window, plane, changes = _mount()
    plane.set_hex("#80808080")
    changes.clear()
    hue = plane.track_bounds("hue")
    x, y = hue.x + hue.width / 2, hue.y + hue.height / 2
    _pointer(window, DOWN, x, y)
    _pointer(window, UP, x, y)
    assert plane.channel_value("hue") == pytest.approx(.5)
    assert plane.hex_value == "#80808080" and not changes
    box = plane.plane_bounds()
    _pointer(window, DOWN, box.right, box.y)
    _pointer(window, UP, box.right, box.y)
    assert plane.hex_value == "#00FFFF80" and len(changes) == 1

    alpha = plane.track_bounds("alpha")
    x, y = alpha.x + alpha.width / 4, alpha.y + alpha.height / 2
    _pointer(window, DOWN, x, y)
    _pointer(window, UP, x, y)
    assert plane.hex_value == "#00FFFF40" and len(changes) == 2


def test_saturation_can_move_on_black_without_reporting_a_spurious_color() -> None:
    window, plane, changes = _mount()
    box = plane.plane_bounds()
    _pointer(window, DOWN, box.x, box.bottom)
    assert plane.hex_value == "#00000080"
    _pointer(window, MOVE, box.right, box.bottom)
    assert plane.channel_value("saturation") == 1 and len(changes) == 1
    _pointer(window, UP, box.right, box.y)
    assert plane.hex_value == "#00FF0080" and len(changes) == 2


@pytest.mark.parametrize("show_alpha", [True, False])
def test_keys_adjust_independent_channels_and_expose_their_values(show_alpha: bool) -> None:
    window, plane, changes = _mount(show_alpha=show_alpha)
    window.focus_component(plane)
    _key(window, 0x27)  # Right
    _key(window, 0x28)  # Down
    _key(window, 0x21)  # Page Up
    _key(window, 0x21, shift=True)
    expected = [121, 51, 128 / 255 * 100 - 1]
    if show_alpha:
        expected.append(128 / 255 * 100 + 1)
    else:
        assert plane.value.a == 1
        with pytest.raises(ValueError):
            plane.track_bounds("alpha")
    snapshot = plane.accessibility_snapshot(focused=window.focused_component)
    assert snapshot.role is AccessibilityRole.GROUP and snapshot.name == "Stop color"
    assert snapshot.focused and snapshot.value_text == plane.hex_value
    assert all(child.role is AccessibilityRole.SLIDER for child in snapshot.children)
    assert [child.value for child in snapshot.children] == pytest.approx(expected)
    assert len(changes) == len(expected)

    _key(window, 0x25)  # Left
    _key(window, 0x26)  # Up
    _key(window, 0x22)  # Page Down
    _key(window, 0x22, shift=True)
    assert plane.hex_value == ("#40804080" if show_alpha else "#408040")
    assert len(changes) == 2 * len(expected)


def test_one_scene_generation_per_drag_sample_including_live_preview() -> None:
    window = Window(width=480, height=380)
    root = Panel(bounds=Rect(0, 0, 480, 380))
    plane = ColorPlane(bounds=Rect(16, 20, 364, 200))
    preview = Label("Preview", bounds=Rect(16, 240, 180, 36))
    root.add(plane, preview)
    runtime = mount(window, root)
    plane.on("color_changed", lambda event: setattr(preview, "text", event.data["hex_value"]))
    box = plane.plane_bounds()
    _pointer(window, DOWN, box.x + 10, box.y + 10)
    baseline = runtime.generation
    _pointer(window, MOVE, box.x + 50, box.y + 50)
    assert runtime.generation == baseline + 1 and preview.text == plane.hex_value
    _pointer(window, UP, box.x + 50, box.y + 50)


def test_channel_captions_are_local_to_each_picker_and_do_not_edit_the_color() -> None:
    from swirui import ColorPicker

    picker = ColorPicker(bounds=Rect(12, 10, 360, 300), key="ink")
    _, other, _ = _mount()
    original = picker.value
    changes: list[Event] = []
    picker.on("color_changed", changes.append)
    picker.set_channel_labels(hue="Barwa", saturation="Nasycenie", value="Jasność",
                              alpha="Krycie", description="Kanał koloru")
    labels = [node.text for node in picker.build_scene_node().walk() if ":label:" in node.key]
    assert labels == ["Barwa", "Nasycenie", "Jasność", "Krycie"]
    assert [c.name for c in picker.accessibility_snapshot().children] == labels
    assert other.accessibility_snapshot().children[0].name == "Hue"
    with pytest.raises(ValueError):
        picker.set_channel_labels(hue=" ")
    assert picker.accessibility_snapshot().children[0].name == "Barwa"
    picker.set_channel_labels()
    assert picker.accessibility_snapshot().children[0].name == "Hue"
    assert not changes and picker.value == original


@pytest.mark.parametrize("alpha", [False, True])
def test_stacked_picker_shares_full_width_and_routes_each_strip(alpha: bool) -> None:
    window, plane, changes = _mount(show_alpha=alpha)
    plane.bounds = Rect(18, 14, 265, 198)
    original = plane.hex_value
    plane.stacked = True
    box, hue = plane.plane_bounds(), plane.track_bounds("hue")
    assert box.width == hue.width == 237 and box.x == hue.x and box.bottom < hue.y
    assert plane.hex_value == original and not changes
    assert not any(n.text for n in plane.build_scene_node().walk())
    _pointer(window, DOWN, box.right, box.y)
    _pointer(window, UP, box.right, box.y)
    assert plane.hex_value.startswith("#00FF00")
    _pointer(window, DOWN, hue.x + hue.width * .5, hue.y + 8)
    _pointer(window, UP, hue.x + hue.width * .5, hue.y + 8)
    assert plane.hex_value.startswith("#00FFFF")
    if alpha:
        opacity = plane.track_bounds("alpha")
        assert opacity.width == hue.width and opacity.y > hue.bottom
        _pointer(window, DOWN, opacity.right, opacity.y + 6)
        _pointer(window, UP, opacity.right, opacity.y + 6)
        assert plane.hex_value == "#00FFFFFF"
    else:
        assert plane.hex_value == "#00FFFF"
    previous = plane.hex_value
    plane.stacked = False
    assert plane.plane_bounds().right < plane.track_bounds("hue").x
    assert plane.hex_value == previous


def test_moving_strips_below_the_plane_keeps_a_grab_at_the_same_color() -> None:
    window, plane, changes = _mount()
    box = plane.plane_bounds()
    _pointer(window, DOWN, box.x + box.width * .5, box.y + box.height * (1 - 128 / 255))
    plane.stacked = True
    box = plane.plane_bounds()
    _pointer(window, MOVE, box.x + box.width * .5, box.y + box.height * (1 - 128 / 255))
    assert not changes and window.pointer_capture_component is plane
    _pointer(window, UP, box.right, box.bottom)
    assert len(changes) == 1 and plane.hex_value == "#00000080"


def test_disabled_plane_and_tracks_ignore_input() -> None:
    window, plane, changes = _mount()
    window.focus_component(plane)
    plane.enabled = False
    _key(window, 0x27)
    for box in (plane.plane_bounds(), plane.track_bounds("hue"), plane.track_bounds("alpha")):
        _pointer(window, DOWN, box.x + 3, box.y + 3)
        assert window.pointer_capture_component is None
        _pointer(window, UP, box.right, box.bottom)
    assert plane.hex_value == "#40804080" and not changes
    assert all(not child.enabled for child in plane.accessibility_snapshot().children)
