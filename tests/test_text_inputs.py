from dataclasses import replace
from types import SimpleNamespace

import pytest

from swirui import (
    CodeEditor,
    CommandPalette,
    Component,
    Input,
    PasswordInput,
    TextArea,
    Window,
    mount,
)
from swirui.core import AccessibilityRole, Event
from swirui.platforms import (
    NativeWindowHandle,
    PlatformEvent,
    PlatformEventKind,
    PointerButton,
)
from swirui.rendering import Point, Rect, Scene, SceneNode, SceneNodeKind
from swirui.widgets import compile_component_scene


def _node(scene: Scene, key: str) -> SceneNode:
    return next(node for node in scene.walk() if node.key == key)


def _send(
    window: Window,
    kind: PlatformEventKind,
    *,
    key_code: int | None = None,
    text: str | None = None,
    shift: bool = False,
    ctrl: bool = False,
) -> None:
    window._apply_platform_event(
        PlatformEvent(
            kind,
            NativeWindowHandle(1),
            key_code=key_code,
            text=text,
            shift=shift,
            ctrl=ctrl,
        )
    )


@pytest.mark.parametrize("kind", [Input, PasswordInput, TextArea])
@pytest.mark.parametrize(
    "backend,letters,left,backspace,enter",
    [
        ("cocoa", (0x08, 0x2F, 0x0D), 0x7B, 0x33, 0x24),
        ("x11", tuple(map(ord, "c.w")), 0xFF51, 0xFF08, 0xFF0D),
        ("win32", (0x43, 0xBE, 0x57), 0x25, 0x08, 0x0D),
    ],
)
def test_native_keys_edit_inside_text_before_submitting_or_starting_a_line(
    kind, backend, letters, left, backspace, enter,
):
    field = kind("az", bounds=Rect(0, 0, 320, 140))
    window = Window()
    runtime = mount(window, field)
    submitted = []
    field.on("submitted", lambda event: submitted.append(event.data["value"]))
    try:
        window._platform_backend = SimpleNamespace(name=backend)
        window.focus_component(field)
        field.select(1, 1)
        for code, char in zip(letters, "c.w", strict=True):
            _send(window, PlatformEventKind.KEY_DOWN, key_code=code)
            _send(window, PlatformEventKind.TEXT_INPUT, text=char)
        assert field.value == "ac.wz" and not submitted

        _send(window, PlatformEventKind.KEY_DOWN, key_code=left)
        _send(window, PlatformEventKind.KEY_DOWN, key_code=backspace)
        assert field.value == "acwz" and field.caret_index == 2
        _send(window, PlatformEventKind.KEY_DOWN, key_code=enter)
        if backend == "win32":
            _send(window, PlatformEventKind.TEXT_INPUT, text="\r")
        if kind is TextArea:
            assert field.value == "ac\nwz" and not submitted
        else:
            assert field.value == "acwz" and submitted == ["acwz"]
    finally:
        window._platform_backend = None
        runtime.unmount()


@pytest.mark.parametrize("kind", [Input, PasswordInput, TextArea, CommandPalette])
def test_cocoa_select_all_respects_modifier_and_capture_handlers(kind):
    bounds = Rect(0, 0, 320, 100)
    field = CommandPalette([], bounds=bounds) if kind is CommandPalette else kind(bounds=bounds)
    field.value = "Draft notes"
    window = Window()
    root = Component().add(field)
    runtime = mount(window, root)
    try:
        window._platform_backend = SimpleNamespace(name="cocoa")
        window.focus_component(field)
        field.select(0, 5)
        command_a = PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1),
                                  key_code=0x0C, meta=True, key_equivalent="a")
        for modifier in ("alt", "ctrl", "shift"):
            window._apply_platform_event(replace(command_a, **{modifier: True}))
            assert field.selected_text == "Draft"
        unsubscribe = root.on("key_down", lambda e: e.prevent_default(), capture=True)
        window._apply_platform_event(command_a)
        assert field.selected_text == "Draft"
        unsubscribe()
        window._apply_platform_event(command_a)
        assert field.selected_text == field.value == "Draft notes"
    finally:
        window._platform_backend = None
        runtime.unmount()


@pytest.mark.parametrize("field", [Input, PasswordInput])
def test_compact_single_line_reserves_text_before_vertical_padding(field):
    window = Window()
    bounds = Rect(8, 18, 98, 26)
    edit = field("Księżyc", key="hex", bounds=bounds, font_size=14, padding=9)
    mount(window, edit)
    window.focus_component(edit)
    edit.select(1, 3)
    viewport = _node(window.scene, "hex:text-viewport").bounds
    assert viewport.x == 17 and viewport.width == 80
    assert viewport.height == pytest.approx(14 * 1.3)
    assert viewport.y + viewport.height / 2 == pytest.approx(bounds.y + bounds.height / 2)
    for key in ("hex:text", "hex:caret", "hex:selection"):
        item = _node(window.scene, key).bounds
        assert (item.y, item.height) == (viewport.y, viewport.height)
    edit.bounds = Rect(8, 18, 98, 14)
    small = _node(window.scene, "hex:text-viewport").bounds
    assert edit.bounds.y <= small.y < small.bottom <= edit.bounds.bottom


def test_input_compiles_retained_textbox_placeholder_and_semantics() -> None:
    root = Component("root")
    field = Input(
        key="username",
        bounds=Rect(20.0, 24.0, 240.0, 44.0),
        placeholder="Username",
        accessible_name="User name",
    )
    root.add(field)

    scene = compile_component_scene(root, width=420.0, height=220.0)

    assert scene is not None
    input_node = _node(scene, "username")
    text_node = _node(scene, "username:text")
    assert input_node.kind is SceneNodeKind.RECTANGLE
    assert input_node.hit_testable is True
    assert text_node.kind is SceneNodeKind.TEXT
    assert text_node.text == "Username"
    assert text_node.hit_testable is False
    assert scene.hit_test(Point(40.0, 40.0)) is input_node
    assert field.focusable is True
    assert field.accessibility_role is AccessibilityRole.TEXT_BOX
    assert field.accessible_name == "User name"


def test_input_routes_text_editing_selection_delete_and_submit() -> None:
    window = Window(width=420, height=220)
    root = Component("root")
    field = Input(
        key="query",
        bounds=Rect(20.0, 24.0, 240.0, 44.0),
        max_length=6,
    )
    root.add(field)
    runtime = mount(window, root)
    changed: list[Event] = []
    submitted: list[Event] = []
    field.on("changed", changed.append)
    field.on("submitted", submitted.append)
    handle = NativeWindowHandle(1)

    window._apply_platform_event(
        PlatformEvent(
            PlatformEventKind.POINTER_DOWN,
            handle,
            x=40.0,
            y=40.0,
            button=PointerButton.LEFT,
        )
    )
    assert window.focused_component is field
    assert field.focused is True

    _send(window, PlatformEventKind.TEXT_INPUT, text="hello")
    assert field.value == "hello"
    assert len(changed) == 1

    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x25, shift=True)
    assert field.selected_text == "o"
    _send(window, PlatformEventKind.TEXT_INPUT, text="!")
    assert field.value == "hell!"

    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x41, ctrl=True)
    assert field.selected_text == "hell!"
    _send(window, PlatformEventKind.TEXT_INPUT, text="SwirUI rocks")
    assert field.value == "SwirUI"
    assert field.selected_text == ""

    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x08)
    assert field.value == "SwirU"
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x0D)
    assert len(submitted) == 1
    assert submitted[0].data["value"] == "SwirU"
    assert runtime.generation >= 7


@pytest.mark.parametrize("control", [Input, PasswordInput, TextArea])
@pytest.mark.parametrize("start,end", [(1, 2), (2, 1)])
def test_retyping_selected_character_repaints_without_changing_value(control, start, end):
    window = Window()
    field = control("Atlas", key="field", bounds=Rect(10, 10, 220, 80))
    mount(window, field)
    window.focus_component(field)
    field.select(start, end)
    assert any(n.key.startswith("field:selection") for n in window.scene.walk())
    changed = []
    field.on("changed", changed.append)

    _send(window, PlatformEventKind.TEXT_INPUT, text="t")

    assert field.value == "Atlas" and changed == []
    assert field.caret_index == 2 and field.selected_text == ""
    assert not any(n.key.startswith("field:selection") for n in window.scene.walk())


def test_password_input_never_places_plaintext_in_scene_nodes() -> None:
    field = PasswordInput(
        "secret",
        key="password",
        bounds=Rect(10.0, 10.0, 220.0, 44.0),
        accessible_name="Password",
    )

    node = field.build_scene_node()
    texts = [child.text for child in node.walk() if child.kind is SceneNodeKind.TEXT]

    assert field.value == "secret"
    assert field.accessibility_role is AccessibilityRole.PASSWORD_BOX
    assert texts == ["••••••"]
    assert all("secret" not in (text or "") for text in texts)


def test_textarea_accepts_newlines_scrolls_to_caret_and_renders_selection() -> None:
    window = Window(width=420, height=220)
    root = Component("root")
    area = TextArea(
        "one\ntwo\nthree\nfour",
        key="notes",
        bounds=Rect(20.0, 20.0, 300.0, 76.0),
        font_size=16.0,
        padding=8.0,
    )
    root.add(area)
    mount(window, root)
    window.focus_component(area)

    assert window.scene is not None
    focused_text = "\n".join(
        node.text or "" for node in window.scene.walk() if node.key.startswith("notes:text:")
    )
    assert "four" in focused_text
    assert "one" not in focused_text

    area.select(4, 7)
    assert window.scene is not None
    selection_nodes = [
        node for node in window.scene.walk() if node.key.startswith("notes:selection:")
    ]
    assert selection_nodes

    area.select(len(area.value), len(area.value))
    _send(window, PlatformEventKind.TEXT_INPUT, text="\nfive")
    assert area.value.endswith("four\nfive")
    assert window.scene is not None
    assert any(node.text == "five" for node in window.scene.walk())

    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x26)
    assert area.caret_index < len(area.value)


def test_textarea_pages_by_visible_rows_and_keeps_the_selected_passage() -> None:
    window = Window(width=420, height=220)
    lines = ["abcd", "abcd", "abcd", "abcd", "x", "abcd", "abcd", "abcd", "abcd"]
    area = TextArea("\n".join(lines), key="notes", bounds=Rect(0, 0, 240, 50),
                    padding=5, font_size=10, read_only=True)
    field = Input(bounds=Rect(0, 100, 240, 40))
    root = Component("root")
    root.add(area, field)
    mount(window, root)
    window.focus_component(area)
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x24, ctrl=True)
    area.select(8, 8)  # Second line, column three.

    def visible_rows() -> list[int]:
        assert window.scene is not None
        return [int(node.key.rsplit(":", 1)[1]) for node in window.scene.walk()
                if node.key.startswith("notes:text:")]

    assert visible_rows() == [0, 1, 2]
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x22, shift=True)
    assert (area.selection_start, area.caret_index) == (8, 21)
    assert visible_rows() == [3, 4, 5]
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x22, shift=True)
    assert area.caret_index == 35  # Original shaped column after a short line.
    assert visible_rows() == [6, 7, 8]
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x21, shift=True)
    assert area.selected_text == area.value[8:21]
    assert visible_rows() == [3, 4, 5]
    window.focus_component(field)
    assert visible_rows() == [3, 4, 5]
    window.focus_component(area)
    area.bounds = Rect(0, 0, 240, 23)  # One complete row now fits.
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x21)
    assert visible_rows() == [3] and area.caret_index == 18
    assert area.selected_text == "" and area.value == "\n".join(lines)
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x22, ctrl=True)
    assert visible_rows() == [3] and area.caret_index == 18
    area.value = "x"
    for key in (0x21, 0x22):
        _send(window, PlatformEventKind.KEY_DOWN, key_code=key)
        assert visible_rows() == [0] and area.caret_index == 1


def test_read_only_input_allows_focus_and_selection_but_rejects_mutation() -> None:
    window = Window(width=360, height=180)
    root = Component("root")
    field = Input(
        "locked",
        key="locked",
        bounds=Rect(20.0, 20.0, 220.0, 44.0),
        read_only=True,
    )
    root.add(field)
    mount(window, root)
    window.focus_component(field)

    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x41, ctrl=True)
    assert field.selected_text == "locked"
    _send(window, PlatformEventKind.TEXT_INPUT, text="changed")
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x08)

    assert field.value == "locked"
    assert window.focused_component is field


def test_word_jumps_follow_the_same_stops_in_both_directions():
    window = Window()
    parts = ("  ", "żółty_2", "::", "cafe\u0301  ", "❤️   ", "notes")
    field = Input("".join(parts), bounds=Rect(0, 0, 120, 36))
    mount(window, field)
    window.focus_component(field)
    field.select(0, 0)
    stops = [0]
    for part in parts:
        stops.append(stops[-1] + len(part))
    for key, expected in ((0x27, stops[1:]), (0x25, stops[-2::-1])):
        for index in expected:
            _send(window, PlatformEventKind.KEY_DOWN, key_code=key, ctrl=True)
            assert field.caret_index == index
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x25, ctrl=True)
    assert field.caret_index == 0


@pytest.mark.parametrize("control", [TextArea, CodeEditor])
def test_keyboard_extends_reverses_and_collapses_word_selection_across_lines(control):
    window = Window()
    field = control("one two\n  three", bounds=Rect(0, 0, 180, 60), read_only=True)
    mount(window, field)
    window.focus_component(field)
    field.select(4, 4)
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x27, ctrl=True, shift=True)
    assert field.selected_text == "two\n  "
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x25, ctrl=True, shift=True)
    assert not field.selected_text and field.caret_index == 4
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x24, ctrl=True, shift=True)
    assert field.selected_text == "one " and field.caret_index == 0
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x23, ctrl=True, shift=True)
    assert field.selected_text == "two\n  three"
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x25, ctrl=True)
    assert not field.selected_text and field.caret_index == 4
    assert field.value == "one two\n  three"


def test_word_selection_in_a_password_field_uses_the_visible_mask_as_one_run():
    window = Window()
    field = PasswordInput("ab c:d", bounds=Rect(0, 0, 160, 36))
    mount(window, field)
    window.focus_component(field)
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x25, ctrl=True, shift=True)
    assert (field.selection_start, field.selection_end) == (0, len(field.value))
    _send(window, PlatformEventKind.TEXT_INPUT, text="new")
    assert field.value == "new"


def test_word_shortcut_replaces_only_the_selection_and_leaves_other_modifiers_available():
    window = Window()
    field = Input("Field notes", bounds=Rect(0, 0, 200, 40))
    mount(window, field)
    window.focus_component(field)
    for modifiers in ({"ctrl": True, "alt": True}, {"ctrl": True, "meta": True}):
        arrow = PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1),
                              key_code=0x25, **modifiers)
        assert not field.emit("key_down", event=arrow).default_prevented
        assert field.caret_index == len(field.value)
    changed = []
    field.on("changed", changed.append)
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x25, ctrl=True, shift=True)
    assert field.selected_text == "notes" and not changed
    _send(window, PlatformEventKind.TEXT_INPUT, text="guide")
    assert field.value == "Field guide" and len(changed) == 1


@pytest.mark.parametrize(("control", "gap"), [(Input, "  "), (TextArea, "\n  "),
                                               (CodeEditor, "\n  ")])
def test_delete_word_uses_navigation_stops_and_retains_editor_history(control, gap):
    window = Window()
    first = "cafe\u0301_2"
    field = control(first + "::" + gap + "next", bounds=Rect(0, 0, 220, 72))
    mount(window, field)
    window.focus_component(field)
    field.select(len(first), len(first))
    changes = []
    field.on("changed", changes.append)
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x2E, ctrl=True)
    assert field.value == first + "next" and field.caret_index == len(first)
    if isinstance(field, CodeEditor):
        assert field.undo() and field.value == first + "::" + gap + "next"
        assert not field.selected_text and field.caret_index == len(first)
        assert field.redo() and field.value == first + "next"
    changes.clear()
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x08, ctrl=True)
    _send(window, PlatformEventKind.TEXT_INPUT, text="\x7f")
    assert field.value == "next" and field.caret_index == 0 and len(changes) == 1
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x08, ctrl=True)
    assert len(changes) == 1
    field.select(3, 1)
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x2E, ctrl=True)
    assert field.value == "nt" and not field.selected_text and field.caret_index == 1
    assert len(changes) == 2


def test_word_deletion_respects_read_only_fields_and_masked_boundaries():
    window = Window()
    field = PasswordInput("one:two three", bounds=Rect(0, 0, 200, 40))
    mount(window, field)
    window.focus_component(field)
    field.select(4, 4)
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x2E, ctrl=True)
    assert field.value == "one:"
    field.read_only = True
    field.select(3, 1)
    _send(window, PlatformEventKind.KEY_DOWN, key_code=0x08, ctrl=True)
    assert field.value == "one:" and field.selected_text == "ne"


def test_text_input_validation_and_programmatic_normalization() -> None:
    field = Input("a\nb", bounds=Rect(0.0, 0.0, 120.0, 36.0), max_length=2)
    assert field.value == "ab"

    field.value = "xyz"
    assert field.value == "xy"

    with pytest.raises(ValueError, match="max_length"):
        Input(bounds=Rect(0.0, 0.0, 120.0, 36.0), max_length=-1)
    with pytest.raises(ValueError, match="mask_character"):
        PasswordInput(bounds=Rect(0.0, 0.0, 120.0, 36.0), mask_character="\n")


def _pointer(window, kind, x, y, *, shift=False):
    window._apply_platform_event(PlatformEvent(
        kind, NativeWindowHandle(1), x=x * window.scale, y=y * window.scale,
        button=None if kind is PlatformEventKind.POINTER_MOVE else PointerButton.LEFT,
        shift=shift,
    ))


@pytest.mark.parametrize("shift", [False, True])
def test_first_click_in_long_textarea_uses_the_row_shown_before_focus(shift):
    window = Window(width=300, height=160)
    notes = TextArea("Title\n\nFirst draft\nReview\nRevise\nProof\nArchive",
                     key="notes", bounds=Rect(20, 20, 220, 50), padding=5, font_size=10)
    name = Input(bounds=Rect(20, 90, 180, 36))
    root = Component("form")
    root.add(name, notes)
    mount(window, root)
    window.focus_component(name)
    assert window.scene is not None
    assert _node(window.scene, "notes:text:0").text == "Title"
    end = len(notes.value)
    assert notes.caret_index == end
    # The blank second row is visible even though it has no text scene node.
    for kind in (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_UP):
        _pointer(window, kind, 25, 44, shift=shift)

    assert window.focused_component is notes and window.pointer_capture_component is None
    assert notes.caret_index == len("Title\n")
    assert notes.selected_text == (notes.value[notes.caret_index:end] if shift else "")
    assert _node(window.scene, "notes:text:0").text == "Title"


def test_offscreen_long_last_line_does_not_hide_the_start_of_an_unfocused_textarea():
    window = Window(width=300, height=160)
    notes = TextArea("Title\nFirst draft\n\nReview\n" + "W" * 100, key="notes",
                     bounds=Rect(20, 20, 110, 50), padding=5, font_size=10, read_only=True)
    mount(window, notes)
    assert window.scene is not None
    assert _node(window.scene, "notes:text:0").bounds.x == 25
    for kind in (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_UP):
        _pointer(window, kind, 25, 44)
    assert notes.caret_index == len("Title\n")
    assert _node(window.scene, "notes:text:1").bounds.x == 25


def test_drag_selects_backwards_outside_read_only_input_and_keeps_shift_anchor():
    window = Window(width=400, height=180)
    field = Input("abcdef", bounds=Rect(20, 20, 150, 44), read_only=True)
    mount(window, field)
    down, move, up = (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_MOVE,
                      PlatformEventKind.POINTER_UP)
    _pointer(window, down, 160, 40)
    assert window.pointer_capture_component is field
    _pointer(window, move, 49, 40)
    assert field.selected_text == "cdef"
    _pointer(window, up, -10, 40)
    assert field.selected_text == "abcdef" and field.caret_index == 0
    assert window.pointer_capture_component is None
    _pointer(window, move, 140, 40)
    assert field.caret_index == 0
    _pointer(window, down, 49, 40, shift=True)
    _pointer(window, up, 58, 40)
    assert field.selected_text == "def" and field.value == "abcdef"


def test_multiline_drag_ends_on_capture_loss_and_unmount():
    window = Window(width=400, height=180)
    root = Component("root")
    area = TextArea("one\ntwo\nthree", bounds=Rect(20, 20, 220, 120))
    root.add(area)
    mount(window, root)
    _pointer(window, PlatformEventKind.POINTER_DOWN, 39, 32)
    _pointer(window, PlatformEventKind.POINTER_MOVE, 49, 73)
    assert area.selected_text == "ne\ntwo\nth"
    window.release_pointer_capture()
    _pointer(window, PlatformEventKind.POINTER_MOVE, 90, 32)
    assert area.selected_text == "ne\ntwo\nth"
    _pointer(window, PlatformEventKind.POINTER_DOWN, 39, 32)
    root.remove(area)
    assert window.pointer_capture_component is None
