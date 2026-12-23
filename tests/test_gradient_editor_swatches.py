"""Exercise the optional gradient swatches through the retained scene and routed input."""

import pytest

from swirui import App, ButtonStyle, Component, GradientEditor, Window, mount
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import NullRenderer, Rect

_BOUNDS = Rect(19, 13, 385, 74)
_STYLE = ButtonStyle(("#130742", "#29DDF0A5", "#EA007F"), angle=17, gloss=.75)
_DENSE = ButtonStyle(
    tuple(f"#{i * 8:02X}66BB" for i in range(32)),
    offsets=tuple(.45 + i / 100_000 for i in range(32)),
)


@pytest.fixture
def controls():
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window(width=480, height=200))
    editor = GradientEditor(_STYLE, bounds=_BOUNDS, show_swatches=True)
    mount(window, Component().add(editor))
    with app:
        yield window, editor


def _pointer(window, kind, target, button=PointerButton.LEFT):
    window._apply_platform_event(PlatformEvent(
        kind, window.native_handle,
        x=round((target.x + target.width / 2) * window.scale),
        y=round((target.y + target.height / 2) * window.scale),
        button=button,
    ))


def _key(window, code):
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.KEY_DOWN, window.native_handle, key_code=code,
    ))


@pytest.mark.parametrize("scale", [1, 1.25, 1.5, 2])
def test_every_stop_can_be_selected_when_all_handles_share_one_pixel(controls, scale):
    window, editor = controls
    window._set_scale(scale)
    editor.value = _DENSE
    editor.selected_index = 31
    events = []
    editor.on("changed", events.append)
    editor.on("pointer_capture_gained", events.append)
    editor.on("selection_changed", lambda e: events.append(e.data["index"]))
    for i, color in enumerate(_DENSE.colors):
        target = editor.swatch_bounds(i)
        _pointer(window, PlatformEventKind.POINTER_DOWN, target)
        assert window.pointer_capture_component is None
        _pointer(window, PlatformEventKind.POINTER_UP, target)
        assert window.focused_component is editor
        assert editor.selected_index == i and editor.selected_color == color
        assert editor.selected_offset == _DENSE.offsets[i]
        assert color in editor.accessible_value_text
    # A second click on the active swatch is a no-op.
    _pointer(window, PlatformEventKind.POINTER_DOWN, target)
    _pointer(window, PlatformEventKind.POINTER_UP, target)
    _key(window, 0x26)  # Up
    assert editor.selected_index == 30
    _key(window, 0x28)  # Down
    assert editor.selected_index == 31
    assert events == [*range(32), 30, 31]
    assert editor.value is _DENSE


def test_crossing_the_rail_after_a_swatch_press_never_starts_a_drag(controls):
    window, editor = controls
    changes = []
    editor.on("changed", changes.append)
    target = editor.swatch_bounds(1)
    _pointer(window, PlatformEventKind.POINTER_DOWN, target)
    assert editor.selected_index == 1 and window.pointer_capture_component is None
    for fraction in (.1, .5, .85):
        _pointer(window, PlatformEventKind.POINTER_MOVE, editor._thumb_bounds(fraction))
    _pointer(window, PlatformEventKind.POINTER_UP, editor._thumb_bounds(.85))
    assert editor.value is _STYLE and editor.selected_index == 1 and not changes
    # A fresh gesture on the rail can still edit the chosen stop.
    _pointer(window, PlatformEventKind.POINTER_DOWN, editor._thumb_bounds(.5))
    assert window.pointer_capture_component is editor
    _pointer(window, PlatformEventKind.POINTER_UP, editor._thumb_bounds(.85))
    assert editor.selected_offset == pytest.approx(.85, abs=.005) and changes


@pytest.mark.parametrize("case", ["disabled", "prevented", "secondary"])
def test_unavailable_or_cancelled_swatch_does_not_select_or_edit(controls, case):
    window, editor = controls
    events = []
    for name in ("changed", "selection_changed", "pointer_capture_gained"):
        editor.on(name, events.append)
    target = editor.swatch_bounds(2)
    if case == "disabled":
        editor.enabled = False
    if case == "prevented":
        window.root.on("pointer_down", lambda e: e.prevent_default(), capture=True)
    button = PointerButton.RIGHT if case == "secondary" else PointerButton.LEFT
    _pointer(window, PlatformEventKind.POINTER_DOWN, target, button)
    _pointer(window, PlatformEventKind.POINTER_UP, target, button)
    assert window.pointer_capture_component is None and not events
    assert editor.value is _STYLE and editor.selected_index == 0


@pytest.mark.parametrize("swatches", [True, False])
def test_hover_previews_offset_without_editing_and_yields_to_keyboard(controls, swatches):
    window, editor = controls
    editor.bounds = Rect(19, 13, 385, 96)
    editor.show_swatches = swatches
    editor.value_tip = lambda value: f"{value:.0%}"
    editor.value = _DENSE
    window.focus_component(editor)

    def tip():
        bubble, = (n for n in window.scene.walk() if n.key.endswith(":tip"))
        return bubble.children[0].text

    def hover(index):
        target = editor.swatch_bounds(index) or editor._thumb_bounds(editor.value.offsets[index])
        _pointer(window, PlatformEventKind.POINTER_MOVE, target, None)

    if swatches:
        editor.value_tip = lambda v: f"{v:.5f}"
        hover(20)
        assert tip() == "0.45020"
        assert editor.selected_index == 0 and editor.value is _DENSE

    editor.value = ButtonStyle(_STYLE.colors, offsets=(0., .3, 1.))
    editor.value_tip = lambda value: f"{value:.0%}"
    hover(1)
    assert tip() == "30%"
    _key(window, 0x24)  # Home is clamped. It still returns the preview to the first color.
    assert tip() == "0%"
    hover(1)
    assert tip() == "0%"  # A duplicate move at the same coordinates is not a new gesture.
    hover(2)
    assert tip() == "100%"
    _key(window, 0x28)
    assert tip() == "30%" and editor.selected_index == 1
    assert editor.value.offsets == (0., .3, 1.)


def test_press_on_selected_swatch_clears_stale_preview_in_retained_scene(controls):
    window, editor = controls
    editor.bounds = Rect(19, 13, 385, 96)
    editor.value_tip = lambda v: f"{v:.0%}"
    window.focus_component(editor)

    def tip():
        return next(n.text for n in window.scene.walk() if n.key.endswith(":tip:text"))

    _pointer(window, PlatformEventKind.POINTER_MOVE, editor.swatch_bounds(2), None)
    assert tip() == "100%"
    _pointer(window, PlatformEventKind.POINTER_DOWN, editor.swatch_bounds(0))
    _pointer(window, PlatformEventKind.POINTER_UP, editor.swatch_bounds(0))
    assert tip() == "0%" and editor.selected_index == 0


@pytest.mark.parametrize(("width", "height", "visible"), [
    (0, 0, False), (0, 76, False), (385, 0, False), (385, 55.9, False),
    (255, 72, False), (256, 56, True), (385, 74, True), (512, 120, True),
])
def test_swatch_strip_fits_the_editor_or_falls_back_to_the_rail(width, height, visible):
    bounds = Rect(19, 13, width, height)
    editor = GradientEditor(_DENSE, bounds=bounds, show_swatches=True)
    rects = [editor.swatch_bounds(i) for i in range(32)]
    if visible:
        for box in rects:
            assert box.width == pytest.approx(rects[0].width)
            assert bounds.x <= box.x < box.right <= bounds.right + 1e-9
            assert bounds.y < box.y < box.bottom <= bounds.bottom + 1e-9
        assert all(a.right <= b.x + 1e-9 for a, b in zip(rects, rects[1:], strict=False))
    else:
        assert rects == [None] * 32
    children = editor.build_scene_node().children
    assert len({child.key for child in children}) == len(children)
    for child in children:
        assert not child.hit_testable
        assert bounds.x <= child.bounds.x <= child.bounds.right <= bounds.right + 1e-9
        assert bounds.y <= child.bounds.y <= child.bounds.bottom <= bounds.bottom + 1e-9


def test_swatch_press_replaces_stale_hover_and_marks_transparency(controls):
    window, editor = controls
    _pointer(window, PlatformEventKind.POINTER_MOVE, editor.swatch_bounds(2), None)
    _pointer(window, PlatformEventKind.POINTER_DOWN, editor.swatch_bounds(1))
    _pointer(window, PlatformEventKind.POINTER_UP, editor.swatch_bounds(1))
    keys = [n.key for n in editor.build_scene_node().children]
    assert editor.selected_index == 1
    assert [k for k in keys if k.endswith(":rim")] == [f"{editor.key}:swatch:1:rim"]
    assert len([k for k in keys if ":tile:" in k]) == 4
    assert keys.index(f"{editor.key}:swatch:1:base") < keys.index(f"{editor.key}:swatch:1")
    assert f"{editor.key}:swatch:0:base" not in keys


def test_swatches_are_opt_in_and_reflow_after_style_or_size_changes():
    editor = GradientEditor(_STYLE, bounds=_BOUNDS, selected_index=1)
    assert editor.show_swatches is False and editor.swatch_bounds(1) is None
    editor.show_swatches = True
    box = editor.swatch_bounds(1)
    editor.value = _DENSE
    assert editor.swatch_bounds(1).width < box.width
    editor.bounds = Rect(10, 10, 200, 74)
    assert editor.swatch_bounds(1) is None
    editor.value = _STYLE
    assert editor.swatch_bounds(1) is not None
    editor.show_swatches = False
    assert editor.swatch_bounds(1) is None
    assert editor.selected_index == 1 and editor.value is _STYLE


def test_swatch_validation_never_changes_the_existing_state():
    editor = GradientEditor(_STYLE, bounds=_BOUNDS, show_swatches=True)
    for index in (-1, 3, True, .5):
        with pytest.raises(ValueError):
            editor.swatch_bounds(index)
    for invalid in (None, 0, 1, "yes"):
        with pytest.raises(TypeError):
            GradientEditor(_STYLE, bounds=_BOUNDS, show_swatches=invalid)
        with pytest.raises(TypeError):
            editor.show_swatches = invalid
        assert editor.show_swatches is True
    assert editor.value is _STYLE and editor.selected_index == 0
