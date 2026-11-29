import pytest

from swirui import Button, Component, Panel, TabItem, Tabs, TextArea, Window, mount
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind
from swirui.rendering import Rect

BOUNDS = Rect(0, 0, 400, 300)


def key(window, code, **modifiers):
    window._apply_platform_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=code, **modifiers)
    )


@pytest.mark.parametrize("code", [0x23, 0x24, 0x25, 0x27])
def test_unhandled_content_navigation_keys_do_not_activate_parent_tabs(code):
    button = Button("Content action", bounds=Rect(20, 20, 180, 40))
    tabs = Tabs(
        [
            TabItem("first", "First", Panel(bounds=BOUNDS)),
            TabItem("middle", "Middle", button),
            TabItem("last", "Last", Panel(bounds=BOUNDS)),
        ],
        selected_key="middle",
        bounds=BOUNDS,
    )
    window = Window(width=400, height=300)
    runtime = mount(window, tabs)
    try:
        window.focus_component(button)
        key(window, code)
        assert tabs.selected_key == "middle" and window.focused_component is button
        # These same keys still operate the tab header when it actually owns focus.
        window.focus_component(tabs)
        key(window, code)
        assert tabs.selected_key != "middle"
    finally:
        runtime.unmount()


def test_nested_tabs_consume_navigation_once_and_honor_prevented_default():
    inner = Tabs(
        [TabItem("a", "A", Panel(bounds=BOUNDS)), TabItem("b", "B", Panel(bounds=BOUNDS))],
        bounds=BOUNDS,
    )
    outer = Tabs(
        [TabItem("inner", "Inner", inner), TabItem("other", "Other", Panel(bounds=BOUNDS))],
        bounds=BOUNDS,
    )
    root = Component().add(outer)
    window = Window(width=400, height=300)
    runtime = mount(window, root)
    try:
        window.focus_component(inner)
        key(window, 0x27)
        assert inner.selected_key == "b" and outer.selected_key == "inner"
        root.on("key_down", lambda event: event.prevent_default(), capture=True)
        key(window, 0x25)
        assert inner.selected_key == "b" and outer.selected_key == "inner"
    finally:
        runtime.unmount()


def test_ctrl_page_switches_the_nearest_tabs_and_keeps_the_draft_and_selection():
    notes = TextArea("Keep this draft", bounds=BOUNDS)
    inner = Tabs([TabItem("notes", "Notes", notes),
                  TabItem("locked", "Locked", Panel(bounds=BOUNDS), disabled=True),
                  TabItem("ink", "Ink", Panel(bounds=BOUNDS))], bounds=BOUNDS)
    outer = Tabs([TabItem("book", "Book", inner),
                  TabItem("other", "Other", Panel(bounds=BOUNDS))], bounds=BOUNDS)
    window = Window(width=400, height=300)
    runtime = mount(window, outer)
    changes = []
    inner.on("selection_changed", lambda event: changes.append(event.data["key"]))
    try:
        window.focus_component(notes)
        notes.select(9, 5)
        key(window, 0x22, ctrl=True)
        assert inner.selected_key == "ink" and window.focused_component is inner
        key(window, 0x22, ctrl=True)
        assert inner.selected_key == "notes"
        key(window, 0x21, ctrl=True)
        assert inner.selected_key == "ink"
        key(window, 0x21, ctrl=True)
        assert inner.selected_key == "notes" and outer.selected_key == "book"
        key(window, 0x09)
        assert window.focused_component is notes and notes.selected_text == "this"
        assert notes.caret_index == 5
        assert notes.value == "Keep this draft" and changes == ["ink", "notes", "ink", "notes"]
        window.focus_component(inner)
        assert notes.selected_text == ""
    finally:
        runtime.unmount()


def test_page_shortcuts_respect_modifiers_child_handlers_and_single_available_page():
    child = Button("Action", bounds=BOUNDS)
    tabs = Tabs([TabItem("a", "A", child), TabItem("b", "B", Panel(bounds=BOUNDS))], bounds=BOUNDS)
    window = Window(width=400, height=300)
    runtime = mount(window, tabs)
    try:
        window.focus_component(child)
        for modifiers in ({}, {"ctrl": True, "shift": True}, {"ctrl": True, "alt": True},
                          {"ctrl": True, "meta": True}):
            key(window, 0x22, **modifiers)
            assert tabs.selected_key == "a" and window.focused_component is child
        unsubscribe = child.on("key_down", lambda event: event.prevent_default())
        key(window, 0x22, ctrl=True)
        assert tabs.selected_key == "a" and window.focused_component is child
        unsubscribe()
        tabs.set_tabs([TabItem("a", "A", child)])
        window.focus_component(child)
        key(window, 0x22, ctrl=True)
        assert tabs.selected_key == "a" and window.focused_component is child
    finally:
        runtime.unmount()
