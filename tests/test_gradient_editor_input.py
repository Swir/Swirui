"""Exercise the gradient editor through routed input without a desktop."""

from dataclasses import replace

import pytest

from swirui import (
    App,
    Button,
    ButtonStyle,
    Component,
    GradientEditor,
    Window,
    build_accessibility_tree,
    mount,
)
from swirui.core import AccessibilityRole
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Rect

_STYLE = ButtonStyle(colors=("#103060", "#45BCD1", "#FFB236"), offsets=(0, .3, 1),
                     angle=25, gloss=.8)


@pytest.fixture
def controls():
    app = App(platform_backend=NullPlatformBackend())
    window = app.add_window(Window(width=460, height=200))
    editor = GradientEditor(_STYLE, bounds=Rect(22, 16, 384, 74), key="stops",
                            accessible_name="Button colors")
    other = Button("Apply", bounds=Rect(22, 120, 120, 44))
    mount(window, Component().add(editor, other))
    with app:
        yield window, editor, other


def _key(window, key, **options):
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.KEY_DOWN, window.native_handle, key_code=key, **options,
    ))


def _pointer(window, thumb, kind, x):
    window._apply_platform_event(PlatformEvent(
        kind, window.native_handle, x=x * window.scale,
        y=(thumb.y + thumb.height / 2) * window.scale, button=PointerButton.LEFT,
    ))


def test_one_tab_stop_announces_selected_color_and_precise_offset(controls):
    window, editor, other = controls
    window.focus_component(editor)
    selections, changes = [], []
    editor.on("selection_changed", lambda _: selections.append(editor.selected_index))
    editor.on("changed", changes.append)
    for key in (0x23, 0x26, 0x24, 0x28):  # End, Up, Home, Down
        _key(window, key)
    assert selections == [2, 1, 0, 1] and not changes
    for mod in ("ctrl", "alt", "meta"):
        _key(window, 0x27, **{mod: True})
    assert editor.value == _STYLE and not changes
    _key(window, 0x27)
    _key(window, 0x25, shift=True)
    assert editor.selected_offset == pytest.approx(.309)
    assert len(changes) == 2 and changes[0].data["old_value"] == _STYLE
    assert changes[-1].data["value"] == editor.value
    node = build_accessibility_tree(window.root, focused=window.focused_component).find("stops")
    assert node.focused and node.role is AccessibilityRole.SLIDER and node.name == "Button colors"
    assert node.value == pytest.approx(.309) and editor.selected_color == "#45BCD1"
    assert editor.selected_color in node.value_text
    _key(window, 0x09)
    assert window.focused_component is other
    _key(window, 0x09, shift=True)
    assert window.focused_component is editor and editor.selected_index == 1


def test_insert_in_largest_gap_and_delete_preserve_style_and_two_stop_minimum(controls):
    window, editor, _ = controls
    window.focus_component(editor)
    changes = []
    editor.on("changed", changes.append)
    _key(window, 0x2D)
    assert editor.selected_index == 2 and editor.selected_offset == pytest.approx(.65)
    assert len(editor.value.colors) == 4
    _key(window, 0x2E)
    assert editor.value == _STYLE
    _key(window, 0x2E)
    pair = editor.value
    _key(window, 0x2E)
    assert len(pair.colors) == 2 and editor.value == pair and len(changes) == 3
    assert pair.gloss == .8 and pair.angle == 25


@pytest.mark.parametrize("scale", [1, 1.5])
def test_off_center_grab_keeps_anchor_and_cannot_cross_another_stop(controls, scale):
    window, editor, other = controls
    window._set_scale(scale)
    window.focus_component(other)
    thumb = editor._thumb_bounds(.3)
    grab_x = thumb.x + thumb.width * .75
    span = editor._thumb_bounds(1).x - editor._thumb_bounds(0).x

    _pointer(window, thumb, PlatformEventKind.POINTER_DOWN, grab_x)
    assert window.focused_component is editor and window.pointer_capture_component is editor
    assert editor.selected_index == 1 and editor.value == _STYLE
    _pointer(window, thumb, PlatformEventKind.POINTER_MOVE, grab_x + span * .2)
    assert editor.selected_offset == pytest.approx(.5)
    _pointer(window, thumb, PlatformEventKind.POINTER_MOVE, window.width + 20)
    assert .5 < editor.selected_offset < 1 and editor.value.colors == _STYLE.colors
    _pointer(window, thumb, PlatformEventKind.POINTER_UP, grab_x)
    assert window.pointer_capture_component is None and editor.value == _STYLE
    _pointer(window, thumb, PlatformEventKind.POINTER_DOWN, grab_x)
    editor.enabled = False
    assert window.pointer_capture_component is None
    editor.enabled = True
    _pointer(window, thumb, PlatformEventKind.POINTER_MOVE, grab_x + span * .1)
    _pointer(window, thumb, PlatformEventKind.POINTER_UP, grab_x + span * .1)
    assert editor.value == _STYLE


@pytest.mark.parametrize("previous", [0, .31234])
def test_drag_back_to_grab_restores_full_precision_of_imported_stop(controls, previous):
    window, editor, _ = controls
    original = replace(_STYLE, offsets=(previous, .312345, 1))
    editor.value = original
    thumb = editor._thumb_bounds(.312345)
    grab_x = thumb.x + thumb.width / 2

    _pointer(window, thumb, PlatformEventKind.POINTER_DOWN, grab_x)
    assert editor.value == original
    _pointer(window, thumb, PlatformEventKind.POINTER_MOVE, grab_x + 45)
    assert editor.selected_offset > .312345
    _pointer(window, thumb, PlatformEventKind.POINTER_UP, grab_x)
    assert editor.value == original


def test_all_32_stops_selectable_by_pointer_and_arrows_without_editing_at_150_percent(controls):
    window, editor, _ = controls
    window._set_scale(1.5)
    original = ButtonStyle(colors=tuple(f"#{i * 8:02X}66BB" for i in range(32)))
    editor.value = original
    editor.selected_index = 31
    changes = []
    editor.on("changed", changes.append)
    for i, color in enumerate(original.colors):
        thumb = editor._thumb_bounds(i / 31)
        x = round((thumb.x + thumb.width / 2) * window.scale) / window.scale
        _pointer(window, thumb, PlatformEventKind.POINTER_DOWN, x)
        _pointer(window, thumb, PlatformEventKind.POINTER_UP, x)
        assert editor.selected_index == i and editor.selected_color == color
    for key, indices in ((0x26, range(30, -1, -1)), (0x28, range(1, 32))):
        for i in indices:
            _key(window, key)
            assert editor.selected_index == i and editor.selected_offset == i / 31
    assert editor.value == original and not changes


def test_returning_to_an_implicit_stop_keeps_even_spacing_and_original_serialization(controls):
    window, editor, _ = controls
    editor.value = replace(_STYLE, offsets=None)
    thumb = editor._thumb_bounds(.5)
    x = thumb.x + thumb.width / 2
    _pointer(window, thumb, PlatformEventKind.POINTER_DOWN, x)
    _pointer(window, thumb, PlatformEventKind.POINTER_MOVE, x - 40)
    assert editor.value.offsets is not None
    _pointer(window, thumb, PlatformEventKind.POINTER_UP, x)
    assert editor.value.offsets is None
