from types import SimpleNamespace

import pytest

from swirui import (
    ClipboardError,
    CodeEditor,
    ColorPicker,
    Component,
    Input,
    MemoryClipboard,
    PasswordInput,
    TextArea,
    Window,
    mount,
)
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind
from swirui.rendering import Rect

BOUNDS = Rect(0, 0, 300, 100)


def key(window: Window, value: str, *, ctrl: bool = True) -> None:
    window._apply_platform_event(
        PlatformEvent(
            PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=ord(value), ctrl=ctrl
        )
    )


def test_command_clipboard_transfers_selection_and_preserves_password_text():
    clipboard = MemoryClipboard("prior")
    field = TextArea("A jade finish", bounds=BOUNDS)
    password = PasswordInput("private", bounds=BOUNDS)
    window = Window(clipboard=clipboard)
    runtime = mount(window, Component().add(field, password))

    def command(letter):
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=0x0C,
            meta=True, key_equivalent=letter,
        ))

    try:
        window._platform_backend = SimpleNamespace(name="cocoa")
        window.focus_component(field)
        field.select(2, 6)
        command("c")
        assert clipboard.read_text() == "jade" and field.value == "A jade finish"
        command("x")
        assert field.value == "A  finish" and clipboard.read_text() == "jade"
        command("v")
        assert field.value == "A jade finish"
        window.focus_component(password)
        password.select_all()
        command("c")
        command("x")
        assert clipboard.read_text() == "jade" and password.selected_text == "private"
        command("v")
        assert password.value == "jade"
    finally:
        window._platform_backend = None
        runtime.unmount()


@pytest.mark.parametrize("backend,letter,up,right", [
    ("cocoa", 0x26, 0x7E, 0x7C),  # J has the same position as Win32 Up.
    ("x11", ord("'"), 0xFF52, 0xFF53),  # Apostrophe collides with Win32 Right.
])
def test_picker_pastes_adjusts_opacity_and_copies_on_native_layouts(backend, letter, up, right):
    picker = ColorPicker(bounds=BOUNDS)
    clipboard = MemoryClipboard("#6C43C880")
    window = Window(clipboard=clipboard).set_root(picker)
    window.focus_component(picker)

    def press(code, equivalent=None, **modifiers):
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=code,
            key_equivalent=equivalent, **modifiers,
        ))

    try:
        window._platform_backend = SimpleNamespace(name=backend)
        initial = (picker.hex_value, picker.active_channel)
        press(letter)
        assert (picker.hex_value, picker.active_channel) == initial
        if backend == "cocoa":
            press(0x0C, "v", meta=True, shift=True)
            press(0x0C, "v", meta=True, alt=True)
            press(0x0C, "v", meta=True, ctrl=True)
            assert picker.hex_value == initial[0]
            press(0x0C, "v", meta=True)
        else:
            press(ord("v"), ctrl=True)
        assert picker.hex_value == "#6C43C880"
        press(up)
        assert picker.active_channel == "alpha"
        press(right)
        assert picker.hex_value == "#6C43C883"
        if backend == "cocoa":
            press(0x0C, "c", meta=True)
        else:
            press(ord("c"), ctrl=True)
        assert clipboard.read_text() == picker.hex_value
        assert window.focused_component is picker
    finally:
        window._platform_backend = None


@pytest.mark.parametrize("show_alpha,expected", [(True, "#6C43C880"), (False, "#6C43C8")])
def test_picker_pastes_and_copies_its_visible_hex(show_alpha, expected):
    clipboard = MemoryClipboard("  6c43c880\n")
    picker = ColorPicker(bounds=BOUNDS, show_alpha=show_alpha)
    window = Window(clipboard=clipboard).set_root(picker)
    window.focus_component(picker)
    picker.activate_channel("saturation")
    changes = []
    picker.on("color_changed", changes.append)
    key(window, "V")
    assert picker.hex_value == expected == picker.accessible_value_text
    assert picker.active_channel == "saturation" and window.focused_component is picker
    assert len(changes) == 1
    assert changes[0].data["input_event"].data["event"].kind is PlatformEventKind.KEY_DOWN
    key(window, "C")
    assert clipboard.read_text() == expected
    key(window, "V")
    assert len(changes) == 1
    clipboard.write_text("#808080")
    key(window, "V")
    assert picker.hex_value == ("#808080FF" if show_alpha else "#808080")
    assert len(changes) == 2


def test_picker_ignores_unusable_paste_and_reports_unavailable_clipboard():
    clipboard = MemoryClipboard()
    picker = ColorPicker(bounds=BOUNDS)
    window = Window(clipboard=clipboard).set_root(picker)
    window.focus_component(picker)
    old = picker.hex_value
    changes = []
    picker.on("color_changed", changes.append)
    key(window, "V")
    for invalid in ("#abc", "brand #ABCDEF", "#+12233", "AB CD EF", "#ABCDEF00 extra"):
        clipboard.write_text(invalid)
        key(window, "V")
    assert picker.hex_value == old and not changes
    clipboard.write_text("#ABCDEF")
    key(window, "V", ctrl=False)
    assert picker.hex_value == old
    missing = ColorPicker(bounds=BOUNDS)
    window = Window().set_root(missing)
    window.focus_component(missing)
    errors = []
    missing.on("clipboard_error", errors.append)
    key(window, "V")
    key(window, "C")
    assert [e.data["operation"] for e in errors] == ["paste", "copy"]
    assert all(isinstance(e.data["error"], ClipboardError) for e in errors)


def attach(field: Input | TextArea, clipboard: MemoryClipboard) -> Window:
    window = Window(clipboard=clipboard)
    window.set_root(field)
    window.focus_component(field)
    return window


def test_copy_cut_paste_preserve_unicode_and_selection() -> None:
    clipboard = MemoryClipboard()
    field = Input("Zażółć 🌍", bounds=BOUNDS)
    window = attach(field, clipboard)
    key(window, "A")
    key(window, "C")
    assert clipboard.read_text() == "Zażółć 🌍"
    assert field.selected_text == "Zażółć 🌍"
    key(window, "X")
    assert field.value == ""
    key(window, "V")
    assert field.value == "Zażółć 🌍"
    assert field.caret_index == len(field.value)
    assert not field.selected_text


def test_paste_replaces_only_selection_and_obeys_max_length() -> None:
    field = Input("abcdef", bounds=BOUNDS, max_length=8)
    window = attach(field, MemoryClipboard("123456789"))
    field._move_caret(2, extend=False)
    field._move_caret(4, extend=True)
    key(window, "V")
    assert field.value == "ab1234ef"
    assert field.caret_index == 6


@pytest.mark.parametrize("contents", [None, "", "\x01\x02"])
def test_non_text_empty_and_filtered_paste_do_not_delete_selection(contents: str | None) -> None:
    field = Input("keep", bounds=BOUNDS)
    window = attach(field, MemoryClipboard(contents))
    key(window, "A")
    key(window, "V")
    assert field.value == field.selected_text == "keep"


def test_read_only_can_copy_but_cannot_cut_or_paste() -> None:
    clipboard = MemoryClipboard("old")
    field = Input("read only", bounds=BOUNDS, read_only=True)
    window = attach(field, clipboard)
    key(window, "A")
    key(window, "X")
    assert clipboard.read_text() == "old"
    key(window, "V")
    assert field.value == "read only"
    key(window, "C")
    assert clipboard.read_text() == "read only"


def test_password_never_exports_secret_but_accepts_paste() -> None:
    clipboard = MemoryClipboard("replacement")
    field = PasswordInput("secret", bounds=BOUNDS)
    window = attach(field, clipboard)
    key(window, "A")
    for command in ("C", "X"):
        key(window, command)
        assert clipboard.read_text() == "replacement"
        assert field.value == "secret"
    key(window, "V")
    assert field.value == "replacement"


def test_multiline_paste_and_code_editor_undo_are_one_edit() -> None:
    clipboard = MemoryClipboard("one\r\n\ttwo\rthree")
    editor = CodeEditor("original", bounds=BOUNDS)
    window = attach(editor, clipboard)
    key(window, "A")
    key(window, "V")
    assert editor.value == "one\n\ttwo\nthree"
    key(window, "Z")
    assert editor.value == "original"
    key(window, "Y")
    assert editor.value == "one\n\ttwo\nthree"


def test_failed_cut_preserves_value_selection_and_reports_error() -> None:
    class BusyClipboard(MemoryClipboard):
        def write_text(self, text: str) -> None:
            raise ClipboardError("busy")

    field = Input("keep", bounds=BOUNDS)
    window = attach(field, BusyClipboard())
    errors = []
    field.on("clipboard_error", errors.append)
    key(window, "A")
    key(window, "X")
    assert field.value == field.selected_text == "keep"
    assert errors[0].data["operation"] == "cut"


def test_missing_provider_reports_unavailable_without_modifying_input() -> None:
    field = Input("keep", bounds=BOUNDS)
    window = Window().set_root(field)
    window.focus_component(field)
    errors = []
    field.on("clipboard_error", errors.append)
    key(window, "A")
    key(window, "X")
    assert field.selected_text == "keep"
    assert isinstance(errors[0].data["error"], ClipboardError)


def test_shared_clipboard_and_capture_cancellation() -> None:
    clipboard = MemoryClipboard("shared")
    first = attach(Input(bounds=BOUNDS), clipboard)
    second = attach(Input(bounds=BOUNDS), clipboard)
    first.set_clipboard_text("from first")
    key(second, "V")
    assert second.root.value == "from first"
    second.root.on("key_down", lambda event: event.stop_propagation(), capture=True)
    first.set_clipboard_text("cancelled")
    key(second, "V")
    assert second.root.value == "from first"


@pytest.mark.parametrize("text", ["bad\0text", "\ud800"])
def test_invalid_clipboard_text_does_not_replace_previous_contents(text: str) -> None:
    clipboard = MemoryClipboard("keep")
    with pytest.raises(ClipboardError):
        clipboard.write_text(text)
    assert clipboard.read_text() == "keep"
