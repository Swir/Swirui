from types import SimpleNamespace

import pytest

from swirui import CommandItem, CommandPalette, ContextMenu, Window, mount
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Rect


def send(window, kind, **kwargs):
    window._apply_platform_event(PlatformEvent(kind, NativeWindowHandle(1), **kwargs))


@pytest.mark.parametrize(
    "backend,letters,left,backspace,down,enter,escape",
    [
        ("cocoa", (0x0D, 0x1F, 0x0F, 0x28), 0x7B, 0x33, 0x7D, 0x24, 0x35),
        ("x11", tuple(map(ord, "work")), 0xFF51, 0xFF08, 0xFF54, 0xFF0D, 0xFF1B),
    ],
)
def test_typing_and_invoking_a_workspace_command(backend, letters, left, backspace,
                                                 down, enter, escape):
    palette = CommandPalette(
        [CommandItem("open", "Open workspace"), CommandItem("save", "Save workspace")],
        bounds=Rect(0, 0, 400, 160), dismiss_on_invoke=False,
    )
    window = Window(width=400, height=240)
    runtime = mount(window, palette)
    invoked = []
    palette.on("command_invoked", lambda e: invoked.append(e.data["key"]))
    try:
        window._platform_backend = SimpleNamespace(name=backend)
        window.focus_component(palette)
        for code, char in zip(letters, "work", strict=True):
            send(window, PlatformEventKind.KEY_DOWN, key_code=code)
            send(window, PlatformEventKind.TEXT_INPUT, text=char)
        assert not invoked and palette.active_item.key == "open"
        assert palette.query == "work"
        send(window, PlatformEventKind.KEY_DOWN, key_code=left)
        assert palette.caret_index == 3
        send(window, PlatformEventKind.KEY_DOWN, key_code=backspace)
        assert palette.query == "wok"
        send(window, PlatformEventKind.TEXT_INPUT, text="r")
        send(window, PlatformEventKind.KEY_DOWN, key_code=down)
        assert palette.active_item.key == "save" and not invoked
        send(window, PlatformEventKind.KEY_DOWN, key_code=enter)
        assert invoked == ["save"] and palette.query == "work"
        send(window, PlatformEventKind.KEY_DOWN, key_code=escape)
        assert not palette.visible
    finally:
        window._platform_backend = None
        runtime.unmount()


@pytest.mark.parametrize(
    "backend,letter,end,up,home,space,enter,escape",
    [
        ("cocoa", 0x0D, 0x77, 0x7E, 0x73, 0x31, 0x4C, 0x35),
        ("x11", ord("w"), 0xFF57, 0xFF52, 0xFF50, 0x20, 0xFF8D, 0xFF1B),
    ],
)
def test_menu_uses_native_navigation_and_activation_keys(backend, letter, end, up,
                                                         home, space, enter, escape):
    menu = ContextMenu(
        [CommandItem(i, f"Item {i}") for i in range(5)], bounds=Rect(0, 0, 240, 76),
        dismiss_on_invoke=False,
    )
    window = Window(width=300, height=200)
    runtime = mount(window, menu)
    invoked = []
    menu.on("command_invoked", lambda e: invoked.append(e.data["key"]))
    try:
        window._platform_backend = SimpleNamespace(name=backend)
        window.focus_component(menu)
        send(window, PlatformEventKind.KEY_DOWN, key_code=letter)
        send(window, PlatformEventKind.KEY_DOWN, key_code=end)
        assert not invoked and menu.active_item.key == 4
        send(window, PlatformEventKind.KEY_DOWN, key_code=up)
        send(window, PlatformEventKind.KEY_DOWN, key_code=space)
        send(window, PlatformEventKind.KEY_DOWN, key_code=home)
        send(window, PlatformEventKind.KEY_DOWN, key_code=enter)
        assert invoked == [3, 0]
        send(window, PlatformEventKind.KEY_DOWN, key_code=escape)
        assert not menu.visible
    finally:
        window._platform_backend = None
        runtime.unmount()


def test_typing_multiword_query_character_by_character_keeps_separator():
    palette = CommandPalette(
        [CommandItem("file", "Open File"), CommandItem("folder", "Open Folder")],
        bounds=Rect(0, 0, 400, 200),
    )
    window = Window(width=400, height=240)
    runtime = mount(window, palette)
    try:
        window.focus_component(palette)
        for char in "open file":
            send(window, PlatformEventKind.TEXT_INPUT, text=char)
        assert palette.query == "open file"
        assert [item.key for item in palette.filtered_items] == ["file"]
    finally:
        runtime.unmount()


@pytest.mark.parametrize("text", ["\x0b", "\b", "\x1b", "\r", "\n", "\t", "\x7f", "\x85"])
def test_palette_rejects_native_shortcut_and_editing_control_characters(text):
    palette = CommandPalette([CommandItem("a", "Action")], bounds=Rect(0, 0, 400, 200))
    window = Window(width=400, height=240)
    runtime = mount(window, palette)
    try:
        window.focus_component(palette)
        send(window, PlatformEventKind.TEXT_INPUT, text=text)
        assert palette.query == ""
        assert palette.active_item.key == "a"
    finally:
        runtime.unmount()


@pytest.mark.parametrize("kind", [ContextMenu, CommandPalette])
def test_keyboard_reveals_last_command_and_pointer_uses_visible_row(kind):
    control = kind(
        [CommandItem(i, f"Action {i}") for i in range(1000)],
        bounds=Rect(10, 10, 400, 180),
        dismiss_on_invoke=False,
        key="commands",
    )
    window = Window(width=440, height=240)
    runtime = mount(window, control)
    invoked = []
    control.on("command_invoked", lambda event: invoked.append(event.data["key"]))
    try:
        window.focus_component(control)
        send(window, PlatformEventKind.KEY_DOWN, key_code=0x23)
        assert control.active_item.key == 999
        scene = control.build_scene_node()
        labels = [node for node in scene.walk() if node.text == "Action 999"]
        assert len(labels) == 1 and labels[0].bounds.bottom <= control.bounds.bottom
        assert len(list(scene.walk())) < 60
        # A pointer invocation must refer to the rendered row, not its viewport position.
        row = control.row_bounds(999)
        send(
            window,
            PlatformEventKind.POINTER_DOWN,
            x=row.x + 20,
            y=row.y + 12,
            button=PointerButton.LEFT,
        )
        assert invoked == [999]
        send(window, PlatformEventKind.KEY_DOWN, key_code=0x24)
        assert control.active_item.key == 0
        assert any(node.text == "Action 0" for node in control.build_scene_node().walk())
    finally:
        runtime.unmount()
