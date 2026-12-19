from __future__ import annotations

import pytest

from swirui import AccessibilityRole, Button, CodeEditor, Component, Window, mount
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering.geometry import Color, Rect
from swirui.rendering.scene import SceneNodeKind

_WINDOW = NativeWindowHandle(1)


def _event(
    kind: PlatformEventKind,
    *,
    key_code: int | None = None,
    text: str | None = None,
    delta_y: float = 0.0,
    x: float | None = None,
    y: float | None = None,
    button: PointerButton | None = None,
    shift: bool = False,
    ctrl: bool = False,
) -> PlatformEvent:
    return PlatformEvent(
        kind=kind,
        window=_WINDOW,
        key_code=key_code,
        text=text,
        delta_y=delta_y,
        x=x,
        y=y,
        button=button,
        shift=shift,
        ctrl=ctrl,
    )


def _syntax_nodes(editor: CodeEditor):
    return [
        node
        for node in editor.build_scene_node().walk()
        if node.kind is SceneNodeKind.TEXT and ":syntax:" in node.key
    ]


def test_code_editor_renders_gutter_current_line_and_accessibility() -> None:
    editor = CodeEditor(
        "alpha\nbeta\ngamma",
        bounds=Rect(12.0, 24.0, 520.0, 180.0),
        font_size=12.0,
        accessible_name="Source editor",
    )
    editor.select(len("alpha\nbe"), len("alpha\nbe"))
    editor.emit("focus_gained")
    scene = editor.build_scene_node()

    keys = {node.key for node in scene.walk()}
    line_numbers = [
        node
        for node in scene.walk()
        if node.kind is SceneNodeKind.TEXT and ":line-number:" in node.key
    ]

    assert f"{editor.key}:gutter" in keys
    assert f"{editor.key}:gutter-separator" in keys
    assert f"{editor.key}:current-line" in keys
    assert [node.text for node in line_numbers[:3]] == ["1", "2", "3"]
    assert editor.line_count == 3
    assert editor.first_visible_line == 1
    assert editor.accessibility_role is AccessibilityRole.TEXT_BOX
    assert editor.accessible_name == "Source editor"
    assert "caret line 2" in (editor.accessible_value_text or "")


def test_code_editor_tab_shift_tab_undo_and_redo() -> None:
    original = "def render():\nreturn 1"
    editor = CodeEditor(
        original,
        bounds=Rect(0.0, 0.0, 620.0, 220.0),
        tab_size=4,
    )
    line_two = original.index("return")
    editor.select(line_two, line_two)
    editor.emit("key_down", event=PlatformEvent(
        PlatformEventKind.KEY_DOWN, _WINDOW, key_code=0x09, native_tab=False,
    ))
    assert editor.value == original and not editor.can_undo

    tab = editor.emit(
        "key_down",
        event=_event(PlatformEventKind.KEY_DOWN, key_code=0x09),
    )
    assert tab.default_prevented
    assert editor.value == "def render():\n    return 1"
    assert editor.can_undo

    undo = editor.emit(
        "key_down",
        event=_event(
            PlatformEventKind.KEY_DOWN,
            key_code=0x5A,
            ctrl=True,
        ),
    )
    assert undo.default_prevented
    assert editor.value == original
    assert editor.can_redo

    redo = editor.emit(
        "key_down",
        event=_event(
            PlatformEventKind.KEY_DOWN,
            key_code=0x59,
            ctrl=True,
        ),
    )
    assert redo.default_prevented
    assert editor.value == "def render():\n    return 1"

    editor.select(editor.value.index("    return"), editor.value.index("    return"))
    unindent = editor.emit(
        "key_down",
        event=_event(
            PlatformEventKind.KEY_DOWN,
            key_code=0x09,
            shift=True,
        ),
    )
    assert unindent.default_prevented
    assert editor.value == original


@pytest.mark.parametrize("read_only", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
def test_tab_leaves_read_only_or_escaped_editor(read_only: bool, reverse: bool) -> None:
    window = Window()
    root = Component("root")
    before = Button("Before", bounds=Rect(0, 0, 100, 40))
    editor = CodeEditor("pass", bounds=Rect(0, 50, 300, 100), read_only=read_only)
    after = Button("After", bounds=Rect(0, 160, 100, 40))
    root.add(before, editor, after)
    mount(window, root)
    window.focus_component(editor)
    if not read_only:
        window._apply_platform_event(_event(PlatformEventKind.KEY_DOWN, key_code=0x1B))
        window._apply_platform_event(_event(PlatformEventKind.TEXT_INPUT, text="\x1b"))
    if reverse:
        window._apply_platform_event(_event(PlatformEventKind.KEY_DOWN, key_code=0x10, shift=True))
    window._apply_platform_event(_event(PlatformEventKind.KEY_DOWN, key_code=0x09, shift=reverse))
    assert window.focused_component is (before if reverse else after)
    assert editor.value == "pass" and not editor.can_undo

    window._apply_platform_event(
        _event(PlatformEventKind.KEY_DOWN, key_code=0x09, shift=not reverse)
    )
    assert window.focused_component is editor
    if not read_only:
        window._apply_platform_event(_event(PlatformEventKind.KEY_DOWN, key_code=0x09))
        assert window.focused_component is editor and editor.value == "pass    "


def test_editing_or_refocusing_cancels_escape_before_tab() -> None:
    window = Window()
    editor = CodeEditor("draft", bounds=Rect(0, 0, 300, 100), insert_spaces=False)
    mount(window, editor)
    window.focus_component(editor)

    def press(key: int) -> None:
        window._apply_platform_event(_event(PlatformEventKind.KEY_DOWN, key_code=key))

    press(0x1B)
    press(0x25)  # Left resumes caret navigation.
    press(0x09)
    assert editor.value == "draf\tt"
    press(0x1B)
    window._apply_platform_event(_event(PlatformEventKind.TEXT_INPUT, text="x"))
    press(0x09)
    assert editor.value == "draf\tx\tt"
    press(0x1B)
    window.focus_component(None)
    window.focus_component(editor)
    press(0x09)
    assert editor.value == "draf\tx\t\tt"


def test_code_editor_indents_selected_lines_as_one_edit() -> None:
    editor = CodeEditor(
        "first\nsecond\nthird",
        bounds=Rect(0.0, 0.0, 500.0, 160.0),
        tab_size=2,
    )
    editor.select(0, len("first\nsecond"))
    editor.emit(
        "key_down",
        event=_event(PlatformEventKind.KEY_DOWN, key_code=0x09),
    )

    assert editor.value == "  first\n  second\nthird"
    assert editor.can_undo
    assert editor.undo()
    assert editor.value == "first\nsecond\nthird"


@pytest.mark.parametrize("shift", [False, True])
@pytest.mark.parametrize("backwards", [False, True])
def test_undo_block_indent_restores_partial_selection_and_active_end(shift, backwards):
    original = "before\n    first\n    second\nafter"
    editor = CodeEditor(original, bounds=Rect(0, 0, 500, 160), tab_size=2)
    start, end = original.index("irs"), original.index("cond")
    anchor, caret = (end, start) if backwards else (start, end)
    editor.select(anchor, caret)
    editor.emit("key_down", event=_event(PlatformEventKind.KEY_DOWN, key_code=9, shift=shift))
    indent = "  " if shift else "      "
    block = f"{indent}first\n{indent}second"
    assert editor.selected_text == block
    assert editor.undo() and not editor.can_undo
    assert editor.value == original
    assert editor.selected_text == original[start:end] and editor.caret_index == caret
    assert editor.redo() and editor.selected_text == block


def test_undo_single_line_outdent_restores_caret_without_a_selection():
    original = "for item in rows:\n    print(item)"
    editor = CodeEditor(original, bounds=Rect(0, 0, 500, 160))
    caret = original.index("item)")
    editor.select(caret, caret)
    editor.emit("key_down", event=_event(PlatformEventKind.KEY_DOWN, key_code=9, shift=True))
    assert editor.value == original.replace("    print", "print")
    assert editor.caret_index == caret - 4
    assert editor.undo() and editor.value == original
    assert editor.caret_index == caret and not editor.selected_text


@pytest.mark.parametrize("extra", [0, 3, 4])
def test_block_indent_at_length_limit_preserves_source_and_history(extra):
    original = "a()\nb()\nc()"
    editor = CodeEditor(original, bounds=Rect(0, 0, 500, 160), tab_size=2,
                        max_length=len(original) + extra)
    editor.select(0, 1)
    editor.emit("key_down", event=_event(PlatformEventKind.KEY_DOWN, key_code=0x2E))
    assert editor.undo() and editor.can_redo
    editor.select(7, 1)
    changes = []
    editor.on("changed", changes.append)
    editor.emit("key_down", event=_event(PlatformEventKind.KEY_DOWN, key_code=9))
    if extra == 4:
        assert editor.value == "  a()\n  b()\nc()" and len(changes) == 1
        assert editor.can_undo and not editor.can_redo
    else:
        assert editor.value == original and not changes
        assert editor.selected_text == original[1:7] and editor.caret_index == 1
        assert not editor.can_undo and editor.redo() and editor.value == original[1:]


def test_code_editor_virtualizes_large_document_and_scrolls_by_line() -> None:
    document = "\n".join(f"line {index:05d}" for index in range(10_000))
    editor = CodeEditor(
        document,
        bounds=Rect(0.0, 0.0, 720.0, 150.0),
        font_size=10.0,
        padding=6.0,
    )

    assert editor.scroll_to_line(5_000)
    assert editor.first_visible_line == 5_000
    scene = editor.build_scene_node()
    line_numbers = [
        node
        for node in scene.walk()
        if node.kind is SceneNodeKind.TEXT and ":line-number:" in node.key
    ]

    assert 1 <= len(line_numbers) <= 12
    assert line_numbers[0].text == "5000"
    assert len(list(scene.walk())) <= 32
    assert editor.visible_line_range[0] == 5_000

    before = editor.first_visible_line
    scroll = editor.emit(
        "pointer_scroll",
        event=_event(
            PlatformEventKind.POINTER_SCROLL,
            delta_y=editor._line_height() * 3.0,
        ),
    )
    assert scroll.default_prevented
    assert editor.first_visible_line == before + 3


def test_code_editor_can_hide_line_numbers_without_losing_editing_surface() -> None:
    editor = CodeEditor(
        "alpha\nbeta",
        bounds=Rect(0.0, 0.0, 420.0, 120.0),
        show_line_numbers=False,
    )
    scene = editor.build_scene_node()

    assert all(":gutter" not in node.key for node in scene.walk())
    editor.emit(
        "text_input",
        event=_event(PlatformEventKind.TEXT_INPUT, text="\ngamma"),
    )
    assert editor.value.endswith("\ngamma")


def test_scroll_reuses_indexed_source_and_refreshes_it_after_edits():
    source = "item = 1\n" * 100
    editor = CodeEditor(source, bounds=Rect(0, 0, 500, 160), language="python", show_minimap=True)
    editor.build_scene_node()

    class IndexedSource(str):
        def count(self, *args, **kwargs):
            raise AssertionError("Scrolling recounted the entire document")

        def split(self, *args, **kwargs):
            raise AssertionError("Scrolling split the entire document again")

    editor._value = IndexedSource(source)
    assert editor.scroll_to_line(50)
    editor.bounds = Rect(0, 0, 500, 120)
    scene = editor.build_scene_node()
    assert editor.visible_line_range[0] == 50
    assert any(node.key.endswith(":line-number:50") for node in scene.walk())

    editor.value = "return 1\r\n"
    assert editor.line_count == 2
    editor.select(len(editor.value), len(editor.value))
    editor.emit("text_input", event=_event(PlatformEventKind.TEXT_INPUT, text="\n"))
    assert editor.line_count == 3
    assert editor.undo() and editor.line_count == 2
    assert editor.redo() and editor.line_count == 3
    editor.value = ""
    assert editor.line_count == 1


def test_python_syntax_highlighting_colors_core_tokens_and_multiline_strings() -> None:
    source = (
        "@decorator\n"
        "def render(value: int = 42):\n"
        "    text = \"\"\"alpha\n"
        "beta\"\"\"\n"
        "    return True  # ready\n"
    )
    editor = CodeEditor(
        source,
        bounds=Rect(0.0, 0.0, 760.0, 260.0),
        language="python",
    )
    nodes = _syntax_nodes(editor)
    texts = {node.text for node in nodes}
    kinds = {node.key.rsplit(":", 1)[-1] for node in nodes}

    assert {"decorator", "def", "render", "42", "return", "True", "# ready"} <= texts
    assert "beta\"\"\"" in texts
    assert {"decorator", "keyword", "definition", "number", "string", "literal", "comment"} <= kinds
    assert "syntax python" in (editor.accessible_value_text or "")


def test_json_syntax_highlighting_distinguishes_keys_values_and_literals() -> None:
    editor = CodeEditor(
        '{"name": "SwirUI", "ready": true, "count": 68}',
        bounds=Rect(0.0, 0.0, 760.0, 120.0),
        language="json",
    )
    nodes = _syntax_nodes(editor)
    by_text = {node.text: node.key.rsplit(":", 1)[-1] for node in nodes}

    assert by_text['"name"'] == "key"
    assert by_text['"SwirUI"'] == "string"
    assert by_text['"ready"'] == "key"
    assert by_text["true"] == "literal"
    assert by_text["68"] == "number"


def test_syntax_highlighting_can_toggle_change_language_and_override_colors() -> None:
    custom_keyword = Color.from_hex("#FFFFFF")
    editor = CodeEditor(
        "def build():\n    return None",
        bounds=Rect(0.0, 0.0, 540.0, 160.0),
        language="py",
        syntax_colors={"keyword": custom_keyword},
    )
    keyword_nodes = [
        node for node in _syntax_nodes(editor) if node.key.endswith(":keyword")
    ]
    assert keyword_nodes
    assert all(node.fill == custom_keyword for node in keyword_nodes)
    assert editor.language == "python"

    editor.syntax_highlighting = False
    assert not _syntax_nodes(editor)
    editor.syntax_highlighting = True
    editor.language = "json"
    editor.value = '{"ok": false}'
    assert any(node.text == "false" for node in _syntax_nodes(editor))


def test_syntax_highlighting_is_viewport_bounded_for_large_python_document() -> None:
    document = "\n".join(
        f"def generated_{index:05d}(): return {index}" for index in range(10_000)
    )
    editor = CodeEditor(
        document,
        bounds=Rect(0.0, 0.0, 720.0, 150.0),
        font_size=10.0,
        padding=6.0,
        language="python",
    )
    editor.scroll_to_line(5_000)
    scene = editor.build_scene_node()
    syntax_nodes = [node for node in scene.walk() if ":syntax:" in node.key]

    assert syntax_nodes
    assert len(syntax_nodes) <= 64
    assert all(
        5_000
        <= int(node.key.split(":syntax:", 1)[1].split(":", 1)[0])
        <= 5_012
        for node in syntax_nodes
    )
    assert len(list(scene.walk())) <= 96


def test_incomplete_python_source_keeps_successful_highlights_without_raising() -> None:
    editor = CodeEditor(
        "def unfinished(\n    value = \"open",
        bounds=Rect(0.0, 0.0, 620.0, 180.0),
        language="python",
    )
    nodes = _syntax_nodes(editor)

    assert any(node.text == "def" for node in nodes)
    assert any(node.text == "unfinished" for node in nodes)


def test_code_editor_minimap_is_bounded_for_large_documents_and_accessible() -> None:
    document = "\n".join(
        f"    value_{index:05d} = {index}" if index % 3 else ""
        for index in range(20_000)
    )
    editor = CodeEditor(
        document,
        bounds=Rect(0.0, 0.0, 900.0, 320.0),
        font_size=11.0,
        padding=6.0,
        show_minimap=True,
        minimap_width=84.0,
    )

    editor.scroll_to_line(10_000)
    scene = editor.build_scene_node()
    nodes = list(scene.walk())
    minimap_nodes = [node for node in nodes if ":minimap:" in node.key]
    bucket_nodes = [node for node in minimap_nodes if ":minimap:bucket:" in node.key]

    assert f"{editor.key}:minimap:background" in {node.key for node in minimap_nodes}
    assert f"{editor.key}:minimap:viewport" in {node.key for node in minimap_nodes}
    assert len(bucket_nodes) <= 96
    assert len(minimap_nodes) <= 99
    assert editor._content_bounds().right <= editor._minimap_bounds().x
    assert "minimap on" in (editor.accessible_value_text or "")
    assert editor.visible_line_range[0] == 10_000


def test_code_editor_minimap_click_and_drag_scroll_without_moving_caret() -> None:
    document = "\n".join(f"line {index:04d}" for index in range(1_000))
    editor = CodeEditor(
        document,
        bounds=Rect(0.0, 0.0, 760.0, 240.0),
        font_size=12.0,
        show_minimap=True,
    )
    editor.select(7, 7)
    caret_before = editor.caret_index
    minimap = editor._minimap_bounds()
    x = minimap.x + (minimap.width * 0.5)

    down = editor.emit(
        "pointer_down",
        event=_event(
            PlatformEventKind.POINTER_DOWN,
            x=x,
            y=minimap.y + (minimap.height * 0.80),
            button=PointerButton.LEFT,
        ),
    )
    assert down.default_prevented
    assert editor.caret_index == caret_before
    assert editor.first_visible_line > 700

    move = editor.emit(
        "pointer_move",
        event=_event(
            PlatformEventKind.POINTER_MOVE,
            x=x,
            y=minimap.y + (minimap.height * 0.20),
        ),
    )
    assert move.default_prevented
    assert editor.caret_index == caret_before
    assert 100 < editor.first_visible_line < 300

    up = editor.emit(
        "pointer_up",
        event=_event(
            PlatformEventKind.POINTER_UP,
            x=x,
            y=minimap.y + (minimap.height * 0.20),
            button=PointerButton.LEFT,
        ),
    )
    assert up.default_prevented
    assert editor.caret_index == caret_before


@pytest.mark.parametrize("line_count", [60, 12_000])
@pytest.mark.parametrize("grip_fraction", [0.15, 0.85])
def test_dragging_the_minimap_viewport_keeps_the_grab_point(line_count, grip_fraction):
    window = Window(width=500, height=260)
    editor = CodeEditor("\n".join(str(i) for i in range(line_count)),
                        bounds=Rect(10, 10, 470, 220), show_minimap=True)
    mount(window, editor)
    window.focus_component(editor)
    editor.select(1, 0)
    editor.scroll_to_line(line_count // 3)
    window._apply_platform_event(_event(PlatformEventKind.POINTER_SCROLL, x=120, y=100,
                                        delta_y=2.5))

    def viewport():
        return next(n.bounds for n in window.scene.walk() if n.key.endswith(":minimap:viewport"))

    initial = viewport()
    original_offset = editor._scroll_offset
    x = initial.x + initial.width / 2
    y = initial.y + initial.height * grip_fraction

    def pointer(kind, py):
        button = None if kind is PlatformEventKind.POINTER_MOVE else PointerButton.LEFT
        window._apply_platform_event(_event(kind, x=x, y=py, button=button))

    pointer(PlatformEventKind.POINTER_DOWN, y)
    assert editor._scroll_offset == original_offset
    pointer(PlatformEventKind.POINTER_MOVE, y + 14)
    assert viewport().y == pytest.approx(initial.y + 14)
    pointer(PlatformEventKind.POINTER_MOVE, window.height + 100)
    assert editor.visible_line_range[1] == line_count
    pointer(PlatformEventKind.POINTER_MOVE, -100)
    assert editor.first_visible_line == 1
    pointer(PlatformEventKind.POINTER_UP, y)
    assert editor._scroll_offset == pytest.approx(original_offset)
    assert editor.selected_text == "0" and window.pointer_capture_component is None


def test_minimap_drag_tracks_outside_the_editor_then_ignores_hover() -> None:
    window = Window(width=500, height=240)
    editor = CodeEditor("\n".join(str(i) for i in range(300)),
                        bounds=Rect(220, 20, 260, 160), show_minimap=True)
    notes = Button("Notes", bounds=Rect(0, 0, 200, 240))
    mount(window, Component().add(notes, editor))
    editor.select(1, 0)
    track = editor._minimap_bounds()
    x = track.x + track.width / 2
    down, move, up = (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_MOVE,
                      PlatformEventKind.POINTER_UP)
    window._apply_platform_event(_event(down, x=x, y=track.y + 20, button=PointerButton.LEFT))
    first = editor.first_visible_line
    window._apply_platform_event(_event(move, x=100, y=track.y + 90))
    assert editor.first_visible_line > first
    window._apply_platform_event(_event(up, x=-20, y=300, button=PointerButton.LEFT))
    last_range = editor.visible_line_range
    assert last_range[1] == 300 and window.pointer_capture_component is None
    window._apply_platform_event(_event(move, x=x, y=track.y))
    assert editor.visible_line_range == last_range
    assert editor.selected_text == "0" and editor.caret_index == 0


def test_minimap_releases_capture_on_cancel_and_keeps_text_drag_separate() -> None:
    window = Window()
    editor = CodeEditor("\n".join(str(i) for i in range(300)),
                        bounds=Rect(0, 0, 300, 150), show_minimap=True)
    other = Button("Other", bounds=Rect(0, 160, 100, 40))
    root = Component().add(editor, other)
    mount(window, root)
    track = editor._minimap_bounds()
    x = track.x + track.width / 2

    def begin_drag() -> None:
        window._apply_platform_event(_event(PlatformEventKind.POINTER_DOWN, x=x, y=track.y + 32,
                                            button=PointerButton.LEFT))
        assert window.pointer_capture_component is editor

    begin_drag()
    window.capture_pointer(other)
    window.release_pointer_capture(other)
    first = editor.first_visible_line
    window._apply_platform_event(_event(PlatformEventKind.POINTER_MOVE, x=x, y=track.bottom))
    assert editor.first_visible_line == first
    begin_drag()
    editor.show_minimap = False
    assert window.pointer_capture_component is None
    editor.show_minimap = True
    begin_drag()
    window.focus_component(other)
    assert window.pointer_capture_component is None
    begin_drag()
    editor.enabled = False
    assert window.pointer_capture_component is None
    editor.enabled = True
    editor.focusable = False
    begin_drag()
    root.remove(editor)
    assert window.pointer_capture_component is None
    root.add(editor)
    editor.focusable = True
    window._apply_platform_event(_event(PlatformEventKind.POINTER_DOWN, x=90, y=30,
                                        button=PointerButton.LEFT))
    editor.show_minimap = False
    assert window.pointer_capture_component is editor
    window._apply_platform_event(_event(PlatformEventKind.POINTER_UP, x=90, y=30,
                                        button=PointerButton.LEFT))
    assert window.pointer_capture_component is None


def test_code_editor_minimap_can_toggle_without_changing_document_state() -> None:
    editor = CodeEditor(
        "alpha\nbeta\ngamma",
        bounds=Rect(0.0, 0.0, 540.0, 180.0),
        show_minimap=False,
    )
    editor.select(8, 8)
    before = (editor.value, editor.caret_index, editor.visible_line_range)

    assert all(":minimap:" not in node.key for node in editor.build_scene_node().walk())
    editor.show_minimap = True
    assert any(":minimap:viewport" in node.key for node in editor.build_scene_node().walk())
    editor.show_minimap = False

    assert (editor.value, editor.caret_index, editor.visible_line_range) == before
    assert "minimap on" not in (editor.accessible_value_text or "")


def test_code_editor_rejects_invalid_configuration() -> None:
    bounds = Rect(0.0, 0.0, 400.0, 160.0)

    try:
        CodeEditor(bounds=bounds, tab_size=0)
    except ValueError as exc:
        assert "tab_size" in str(exc)
    else:
        raise AssertionError("tab_size=0 should fail")

    try:
        CodeEditor(bounds=bounds, undo_limit=0)
    except ValueError as exc:
        assert "undo_limit" in str(exc)
    else:
        raise AssertionError("undo_limit=0 should fail")

    try:
        CodeEditor(bounds=bounds, language="javascript")
    except ValueError as exc:
        assert "language" in str(exc)
    else:
        raise AssertionError("unsupported language should fail")
