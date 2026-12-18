from __future__ import annotations

from swirui import AccessibilityRole, Button, Panel, Terminal, Window, mount
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering.geometry import Rect
from swirui.rendering.scene import SceneNodeKind

_WINDOW = NativeWindowHandle(1)


def _event(
    kind: PlatformEventKind,
    *,
    key_code: int | None = None,
    text: str | None = None,
) -> PlatformEvent:
    return PlatformEvent(kind=kind, window=_WINDOW, key_code=key_code, text=text)


def test_terminal_scrollback_is_bounded_and_clear_buffer_preserves_component_api() -> None:
    terminal = Terminal(bounds=Rect(0.0, 0.0, 420.0, 180.0), max_lines=3)

    for index in range(5):
        terminal.writeln(f"line-{index}")

    assert terminal.lines == ("line-2", "line-3", "line-4")
    terminal.clear_buffer()
    assert terminal.lines == ()

    # Terminal intentionally keeps Component.clear() available for child management.
    terminal.clear()
    assert terminal.children == []


def test_terminal_handles_ansi_spans_without_leaking_escape_sequences() -> None:
    terminal = Terminal(bounds=Rect(0.0, 0.0, 500.0, 120.0), font_size=12.0)
    terminal.write("\x1b[31mred")
    terminal.write("\x1b[0m normal")
    scene = terminal.build_scene_node()

    text_nodes = [
        node
        for node in scene.walk()
        if node.kind is SceneNodeKind.TEXT and ":line:" in node.key
    ]
    assert [node.text for node in text_nodes] == ["red", " normal"]
    assert text_nodes[0].fill != text_nodes[1].fill
    assert all("\x1b" not in (node.text or "") for node in text_nodes)


def test_terminal_edit_submit_and_history_navigation() -> None:
    terminal = Terminal(bounds=Rect(0.0, 0.0, 480.0, 180.0), prompt="$ ")
    submitted: list[str] = []
    terminal.on("submitted", lambda event: submitted.append(str(event.data["command"])))

    terminal.emit(
        "text_input",
        platform_event=_event(PlatformEventKind.TEXT_INPUT, text="echo hello"),
    )
    assert terminal.input_text == "echo hello"

    terminal.emit(
        "key_down",
        platform_event=_event(PlatformEventKind.KEY_DOWN, key_code=0x25),
    )
    terminal.emit(
        "key_down",
        platform_event=_event(PlatformEventKind.KEY_DOWN, key_code=0x08),
    )
    assert terminal.input_text == "echo helo"
    assert terminal.caret_index == len("echo hel")

    terminal.input_text = "echo hello"
    enter = terminal.emit(
        "key_down",
        platform_event=_event(PlatformEventKind.KEY_DOWN, key_code=0x0D),
    )
    assert enter.default_prevented
    assert submitted == ["echo hello"]
    assert terminal.lines[-1] == "$ echo hello"
    assert terminal.input_text == ""

    terminal.emit(
        "key_down",
        platform_event=_event(PlatformEventKind.KEY_DOWN, key_code=0x26),
    )
    assert terminal.input_text == "echo hello"
    terminal.emit(
        "key_down",
        platform_event=_event(PlatformEventKind.KEY_DOWN, key_code=0x28),
    )
    assert terminal.input_text == ""


def test_window_routes_console_edits_submission_and_history() -> None:
    window = Window(width=400, height=230)
    terminal = Terminal(bounds=Rect(10, 10, 380, 150), prompt="> ")
    button = Button("Continue", bounds=Rect(10, 170, 100, 40))
    panel = Panel(bounds=Rect(0, 0, 400, 230))
    panel.add(terminal, button)
    mount(window, panel)
    commands: list[str] = []
    terminal.on("submitted", lambda event: commands.append(event.data["command"]))

    def key(code: int) -> None:
        window._apply_platform_event(_event(PlatformEventKind.KEY_DOWN, key_code=code))

    def type_text(text: str) -> None:
        window._apply_platform_event(_event(PlatformEventKind.TEXT_INPUT, text=text))

    click = PlatformEvent(
        PlatformEventKind.POINTER_DOWN, _WINDOW, x=50, y=90, button=PointerButton.LEFT
    )
    window._apply_platform_event(click)
    assert window.focused_component is terminal
    type_text("staus")
    key(0x25)
    key(0x25)
    type_text("t")
    assert terminal.input_text == "status" and terminal.caret_index == 4
    window._apply_platform_event(click)
    assert terminal.caret_index == len("status")
    key(0x0D)
    type_text("\r")
    assert commands == ["status"] and terminal.lines == ("> status",)
    type_text("he")
    key(0x26)
    assert terminal.input_text == "status"
    key(0x28)
    assert terminal.input_text == "he"
    key(0x09)
    assert window.focused_component is button


def test_backspace_updates_the_displayed_caret_and_edit_event_together() -> None:
    window = Window(width=400, height=200)
    terminal = Terminal(bounds=Rect(0, 0, 400, 200), key="console")
    mount(window, terminal)
    window.focus_component(terminal)
    terminal.input_text = "staxtus"

    def caret_x():
        return next(n.bounds.x for n in window.scene.walk() if n.key == "console:caret")

    left = _event(PlatformEventKind.KEY_DOWN, key_code=0x25)
    for _ in range(4):
        window._apply_platform_event(left)
    insertion_x = caret_x()
    window._apply_platform_event(_event(PlatformEventKind.KEY_DOWN, key_code=0x27))
    edits = []
    terminal.on("changed", lambda e: edits.append((
        e.data["old_value"], e.data["value"], terminal.caret_index, e.data["input_event"],
    )))
    backspace = _event(PlatformEventKind.KEY_DOWN, key_code=0x08)
    delete = _event(PlatformEventKind.KEY_DOWN, key_code=0x2E)
    typed = _event(PlatformEventKind.TEXT_INPUT, text="X")
    window._apply_platform_event(backspace)
    assert caret_x() == insertion_x
    window._apply_platform_event(delete)
    assert caret_x() == insertion_x
    window._apply_platform_event(typed)

    assert [edit[:3] for edit in edits] == [
        ("staxtus", "status", 3), ("status", "staus", 3), ("staus", "staXus", 4),
    ]
    assert [edit[3].data["event"] for edit in edits] == [backspace, delete, typed]


def test_backspace_respects_a_changed_listener_replacing_the_draft() -> None:
    terminal = Terminal(bounds=Rect(0, 0, 400, 200))
    terminal.input_text = "ab"

    def clear_draft(event):
        if event.data["value"] == "a":
            terminal.input_text = ""

    terminal.on("changed", clear_draft)
    terminal.emit("key_down", platform_event=_event(PlatformEventKind.KEY_DOWN, key_code=0x08))
    assert terminal.input_text == "" and terminal.caret_index == 0
    terminal.emit("text_input", platform_event=_event(PlatformEventKind.TEXT_INPUT, text="xy"))
    assert terminal.input_text == "xy" and terminal.caret_index == 2


def test_terminal_scene_virtualizes_scrollback_and_exposes_accessibility() -> None:
    terminal = Terminal(
        bounds=Rect(12.0, 24.0, 360.0, 92.0),
        max_lines=500,
        font_size=10.0,
        padding=4.0,
        accessible_name="Build console",
    )
    for index in range(120):
        terminal.writeln(f"build line {index:03d}")

    terminal.emit("focus_gained")
    scene = terminal.build_scene_node()
    output_nodes = [
        node
        for node in scene.walk()
        if node.kind is SceneNodeKind.TEXT and ":line:" in node.key
    ]

    assert 1 <= len(output_nodes) <= 5
    assert output_nodes[-1].text == "build line 119"
    assert terminal.focusable
    assert terminal.focused
    assert terminal.accessibility_role is AccessibilityRole.TEXT_BOX
    assert terminal.accessible_name == "Build console"
    assert "build line 119" in (terminal.accessible_value_text or "")
    assert any(node.key.endswith(":caret") for node in scene.walk())


def test_terminal_preserves_incomplete_ansi_sequence_across_writes() -> None:
    terminal = Terminal(bounds=Rect(0.0, 0.0, 420.0, 100.0))
    terminal.write("\x1b[3")
    terminal.write("2mgreen")

    assert terminal.lines == ("green",)
    scene = terminal.build_scene_node()
    assert all("\x1b" not in (node.text or "") for node in scene.walk())


def test_terminal_appends_contiguous_output_without_per_character_updates() -> None:
    from unittest.mock import patch

    terminal = Terminal(bounds=Rect(0, 0, 480, 180))
    chunk = "build/zażółć/" * 100
    with patch.object(terminal, "_append_span", wraps=terminal._append_span) as append:
        terminal.write(chunk)
        terminal.writeln(chunk)
    assert terminal.lines == (chunk * 2,)
    assert append.call_count <= 2


def test_terminal_preserves_text_and_colors_around_output_controls() -> None:
    terminal = Terminal(bounds=Rect(0, 0, 600, 220))
    terminal.write("temporary\rdone\t42\x07!\r\n\bα\x1b[3")
    terminal.write("2m✓X\b\x1b[0m\x00 ready\n")
    assert terminal.lines == ("done    42!", "α✓ ready")
    spans = [
        node for node in terminal.build_scene_node().walk()
        if node.kind is SceneNodeKind.TEXT and ":line:1:span:" in node.key
    ]
    assert [node.text for node in spans] == ["α", "✓", " ready"]
    assert spans[0].fill == spans[2].fill != spans[1].fill
