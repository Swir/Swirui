from swirui import Button, CodeEditor, Component, Dialog, RadioButton, Window, mount
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind
from swirui.rendering import Rect


def tab(window, *, reverse=False):
    window._apply_platform_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=9, shift=reverse)
    )


def test_modal_tab_wraps_skips_unavailable_descendants_and_respects_prevention():
    bounds = Rect(0, 0, 120, 40)
    outside = Button("Outside", bounds=bounds)
    first, last = Button("First", bounds=bounds), Button("Last", bounds=bounds)
    hidden = Component().add(Button("Hidden", bounds=bounds))
    hidden.visible = False
    disabled = Button("Disabled", bounds=bounds)
    disabled.enabled = False
    content = Component().add(first, hidden, disabled, last)
    dialog = Dialog(
        bounds=Rect(0, 0, 500, 400),
        dialog_bounds=Rect(50, 50, 400, 300),
        content=content,
        dismiss_on_escape=False,
    )
    window = Window(width=500, height=400)
    runtime = mount(window, Component().add(outside, dialog))
    try:
        window.focus_component(first)
        window._apply_platform_event(
            PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1),
                          key_code=9, native_tab=False)
        )
        assert window.focused_component is first
        tab(window, reverse=True)
        assert window.focused_component is last
        tab(window)
        assert window.focused_component is first
        tab(window)
        assert window.focused_component is last
        last.on("key_down", lambda event: event.prevent_default())
        tab(window)
        assert window.focused_component is last
        first.enabled = last.enabled = False
        window.focus_component(dialog)
        tab(window)
        assert window.focused_component is dialog
    finally:
        runtime.unmount()


def test_modal_traversal_returns_to_the_checked_radio_without_changing_the_selection():
    bounds = Rect(0, 0, 120, 40)
    outside = RadioButton("Outside", bounds=bounds, checked=True)
    first = RadioButton("Low", bounds=bounds)
    selected = RadioButton("High", bounds=bounds, checked=True)
    done = Button("Done", bounds=bounds)
    dialog = Dialog(bounds=Rect(0, 0, 500, 400), dialog_bounds=Rect(40, 40, 400, 300),
                    content=Component().add(first, selected, done))
    window = Window()
    mount(window, Component().add(outside, dialog))
    window.focus_component(done)
    tab(window)
    assert window.focused_component is selected
    tab(window, reverse=True)
    assert window.focused_component is done
    first.visible = False
    tab(window, reverse=True)
    assert window.focused_component is selected
    assert outside.checked and selected.checked and not first.checked


def test_nested_dialog_owns_tab_without_outer_dialog_moving_focus_again():
    bounds = Rect(0, 0, 120, 40)
    outer_button = Button("Outer", bounds=bounds)
    inner_button = Button("Inner", bounds=bounds)
    inner = Dialog(
        bounds=Rect(0, 0, 400, 300), dialog_bounds=Rect(20, 20, 360, 260), content=inner_button
    )
    outer = Dialog(
        bounds=Rect(0, 0, 500, 400),
        dialog_bounds=Rect(20, 20, 460, 360),
        content=Component().add(outer_button, inner),
    )
    window = Window(width=500, height=400)
    runtime = mount(window, outer)
    try:
        window.focus_component(inner_button)
        for reverse in (False, True):
            tab(window, reverse=reverse)
            assert window.focused_component is inner_button
    finally:
        runtime.unmount()


def test_escape_then_tab_from_code_reaches_dialog_action_without_dismissing():
    bounds = Rect(0, 0, 150, 40)
    editor = CodeEditor("pass", bounds=bounds)
    save = Button("Save", bounds=bounds)
    dialog = Dialog(bounds=Rect(0, 0, 500, 400), dialog_bounds=Rect(20, 20, 440, 340),
                    content=Component().add(editor, save))
    window = Window()
    mount(window, Component().add(Button("Outside", bounds=bounds), dialog))
    window.focus_component(editor)

    def escape(kind):
        window._apply_platform_event(PlatformEvent(kind, NativeWindowHandle(1), key_code=0x1B))

    escape(PlatformEventKind.KEY_DOWN)
    escape(PlatformEventKind.KEY_DOWN)  # Autorepeat from holding Escape.
    escape(PlatformEventKind.KEY_UP)
    tab(window, reverse=True)
    assert dialog.is_open and window.focused_component is save and editor.value == "pass"
    tab(window)
    assert window.focused_component is editor
    escape(PlatformEventKind.KEY_DOWN)
    escape(PlatformEventKind.KEY_UP)
    assert dialog.is_open
    escape(PlatformEventKind.KEY_DOWN)
    assert not dialog.is_open
