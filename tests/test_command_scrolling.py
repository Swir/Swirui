from types import SimpleNamespace

import pytest

from swirui import FUTURE_LIGHT, CommandItem, CommandPalette, ContextMenu, Modal, Window, mount
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Rect


def send(window, kind, **kwargs):
    window._apply_platform_event(PlatformEvent(kind, NativeWindowHandle(1), **kwargs))


@pytest.mark.parametrize("close_first", [True, False])
def test_open_at_reveals_the_selected_command_after_manual_scrolling(close_first):
    menu = ContextMenu(
        [CommandItem(i, f"Action {i}") for i in range(20)], bounds=Rect(10, 10, 220, 76),
        key="menu", dismiss_on_invoke=False,
    )
    window = Window(width=400, height=240)
    runtime = mount(window, menu)
    invoked = []
    menu.on("command_invoked", lambda e: invoked.append(e.data["key"]))
    try:
        window.focus_component(menu)
        send(window, PlatformEventKind.KEY_DOWN, key_code=0x23)
        menu.scroll_by(-10_000)
        assert menu.active_item.key == 19 and menu.row_bounds(19).y >= menu.bounds.bottom
        if close_first:
            menu.close()
        menu.open_at(10, 10)
        accent = next(n for n in window.scene.walk() if n.key == "menu:item:19:accent")
        assert menu.bounds.y <= accent.bounds.y < accent.bounds.bottom <= menu.bounds.bottom
        assert menu.row_bounds(19).bottom == menu.bounds.bottom and not invoked
        send(window, PlatformEventKind.KEY_DOWN, key_code=0x0D)
        assert invoked == [19]
    finally:
        runtime.unmount()


def test_reopened_palette_shows_the_filtered_result_enter_will_invoke():
    palette = CommandPalette(
        [CommandItem(i, f"Action {i}") for i in range(30)],
        bounds=Rect(10, 10, 220, 128), key="palette", query="2", dismiss_on_invoke=False,
    )
    window = Window(width=400, height=240)
    runtime = mount(window, palette)
    invoked = []
    palette.on("command_invoked", lambda e: invoked.append(e.data["key"]))
    try:
        window.focus_component(palette)
        send(window, PlatformEventKind.KEY_DOWN, key_code=0x23)
        send(window, PlatformEventKind.POINTER_SCROLL, x=80, y=100, delta_y=-1000)
        palette.visible = True
        assert palette.scroll_offset == 0 and palette.active_item.key == 29
        send(window, PlatformEventKind.KEY_DOWN, key_code=0x1B)
        assert not palette.visible
        palette.set_visible(True)
        index = palette.active_index
        assert palette.query == "2" and palette.active_item.key == 29
        assert f"palette:result:{index}:accent" in {node.key for node in window.scene.walk()}
        assert palette.row_bounds(index).bottom == palette.bounds.bottom
        assert not invoked
        window.focus_component(palette)
        send(window, PlatformEventKind.KEY_DOWN, key_code=0x0D)
        assert invoked == [29]
    finally:
        runtime.unmount()


@pytest.mark.parametrize("kind", [ContextMenu, CommandPalette])
def test_wheel_scroll_reveals_later_commands_without_changing_selection(kind):
    control = kind(
        [CommandItem(i, f"Action {i}") for i in range(1000)],
        bounds=Rect(20, 20, 400, 240),
        dismiss_on_invoke=False,
    )
    window = Window(width=500, height=300)
    runtime = mount(window, control)
    try:
        send(window, PlatformEventKind.POINTER_SCROLL, x=80, y=140, delta_y=400.5)
        scene = control.build_scene_node()
        assert any(n.text == "Action 10" for n in scene.walk())
        assert control.scroll_offset == 400.5 and control.active_item.key == 0
        control.theme = FUTURE_LIGHT
        assert control.scroll_offset == 400.5
        assert len(list(control.build_scene_node().walk())) < 80
        window.focus_component(control)
        send(window, PlatformEventKind.KEY_DOWN, key_code=0x24)
        assert control.scroll_offset == 0 and control.active_item.key == 0
    finally:
        runtime.unmount()


@pytest.mark.parametrize("kind", [ContextMenu, CommandPalette])
def test_modal_scrollbar_drag_pages_and_clicks_exact_result(kind):
    control = kind(
        [CommandItem(i, f"Action {i}") for i in range(1000)],
        bounds=Rect(0, 0, 400, 240),
        dismiss_on_invoke=False,
    )
    modal = Modal(
        bounds=Rect(0, 0, 800, 600), dialog_bounds=Rect(180, 100, 400, 240), content=control
    )
    window = Window(width=800, height=600)
    runtime = mount(window, modal)
    invoked = []
    control.on("command_invoked", lambda e: invoked.append(e.data["key"]))
    try:
        thumb = next(n.bounds for n in window.scene.walk() if n.key.endswith(":scrollbar:thumb"))
        send(
            window,
            PlatformEventKind.POINTER_DOWN,
            x=thumb.x + 2,
            y=thumb.y + 4,
            button=PointerButton.LEFT,
        )
        assert window.pointer_capture_component is control and not invoked
        send(window, PlatformEventKind.POINTER_MOVE, x=thumb.x + 2, y=500)
        send(window, PlatformEventKind.POINTER_UP, x=thumb.x + 2, y=500, button=PointerButton.LEFT)
        assert window.pointer_capture_component is None
        row = control.row_bounds(999)
        send(
            window,
            PlatformEventKind.POINTER_DOWN,
            x=200,
            y=100 + row.y + 12,
            button=PointerButton.LEFT,
        )
        assert invoked == [999] and control.active_item.key == 999 and modal.is_open
        assert len(list(control.build_scene_node().walk())) < 80
    finally:
        runtime.unmount()


@pytest.mark.parametrize("kind", [ContextMenu, CommandPalette])
def test_scrollbar_drag_finishes_at_release_outside_the_popup(kind):
    control = kind(
        [CommandItem(i, f"Action {i}") for i in range(20)], bounds=Rect(10, 10, 280, 160)
    )
    window = Window(width=440, height=300)
    runtime = mount(window, control)
    invoked = []
    control.on("command_invoked", lambda e: invoked.append(e.data["key"]))
    try:
        thumb = next(n.bounds for n in window.scene.walk() if n.key.endswith(":scrollbar:thumb"))
        send(
            window, PlatformEventKind.POINTER_DOWN, x=thumb.x + 1, y=thumb.y + 4,
            button=PointerButton.LEFT,
        )
        assert window.pointer_capture_component is control
        # The release can carry the last position even without an intervening move.
        send(window, PlatformEventKind.POINTER_UP, x=320, y=250, button=PointerButton.LEFT)
        assert control.row_bounds(19).bottom == control.bounds.bottom
        assert control.active_item.key == 0 and not invoked
        assert window.pointer_capture_component is None
    finally:
        runtime.unmount()


def test_cancelled_scrollbar_drag_does_not_scroll_during_query_selection():
    palette = CommandPalette(
        [CommandItem(i, f"Action {i}") for i in range(20)], bounds=Rect(0, 0, 300, 170),
        query="Action",
    )
    window = Window(width=400, height=300)
    runtime = mount(window, palette)
    try:
        palette.scroll_by(200)
        thumb = next(n.bounds for n in window.scene.walk() if n.key.endswith(":scrollbar:thumb"))
        send(
            window, PlatformEventKind.POINTER_DOWN, x=thumb.x + 1, y=thumb.y + 4,
            button=PointerButton.LEFT,
        )
        assert window.pointer_capture_component is palette
        window.release_pointer_capture(palette)
        send(window, PlatformEventKind.POINTER_DOWN, x=12, y=20, button=PointerButton.LEFT)
        send(window, PlatformEventKind.POINTER_MOVE, x=170, y=20)
        send(window, PlatformEventKind.POINTER_UP, x=170, y=20, button=PointerButton.LEFT)
        assert palette.selected_text == "Action"
        assert palette.scroll_offset == 200
    finally:
        runtime.unmount()


def test_fractional_scroll_clips_rows_below_query_and_preserves_offset_on_resize():
    palette = CommandPalette(
        [CommandItem(i, f"Action {i}") for i in range(100)],
        bounds=Rect(10, 20, 400, 300),
        max_visible_rows=3,
    )
    palette.scroll_by(21.25)
    scene = palette.build_scene_node()
    rows = next(n for n in scene.children if n.key.endswith(":rows"))
    assert rows.clip_to_bounds and rows.bounds.y == 68 and rows.bounds.height == 120
    assert len(rows.children) == 4  # two partial rows plus two full rows
    assert rows.children[0].bounds.y < rows.bounds.y
    palette.bounds = Rect(10, 20, 440, 240)
    assert palette.scroll_offset == 21.25
    palette.set_query("Action 99")
    assert palette.scroll_offset == 0
    assert not any(":scrollbar:" in n.key for n in palette.build_scene_node().walk())


@pytest.mark.parametrize("kind", [ContextMenu, CommandPalette])
def test_scroll_boundary_bubbles_only_unconsumed_motion(kind):
    control = kind([CommandItem(i, f"Action {i}") for i in range(20)], bounds=Rect(0, 0, 400, 240))
    modal = Modal(
        bounds=Rect(0, 0, 800, 600), dialog_bounds=Rect(180, 100, 400, 240), content=control
    )
    remaining = []
    modal.on(
        "pointer_scroll",
        lambda e: remaining.append(
            (e.data["remaining_scroll_delta_y"], e.data["event"].x, e.data["event"].y)
        ),
    )
    window = Window(width=800, height=600)
    runtime = mount(window, modal)
    try:
        control.scroll_by(1_000_000)
        maximum = control.scroll_offset
        control.scroll_by(-10)
        send(window, PlatformEventKind.POINTER_SCROLL, x=200, y=250, delta_y=35)
        assert control.scroll_offset == maximum and remaining == [(25, 200, 250)]
    finally:
        runtime.unmount()


@pytest.mark.parametrize("kind", [ContextMenu, CommandPalette])
def test_keyboard_selection_is_kept_visible_after_viewport_shrinks(kind):
    control = kind(
        [CommandItem(i, f"Action {i}") for i in range(20)],
        bounds=Rect(0, 0, 400, 280),
        dismiss_on_invoke=False,
    )
    control.activate_key(19)
    control.bounds = Rect(0, 0, 400, 200)
    row = control.row_bounds(19)
    assert row.bottom <= 200 and row.y >= (48 if kind is CommandPalette else 0)


@pytest.mark.parametrize("kind", [ContextMenu, CommandPalette])
def test_page_keys_follow_the_actual_viewport_and_skip_unavailable_results(kind):
    header = 48 if kind is CommandPalette else 0
    items = [CommandItem(i, f"Action {i}", disabled=i in (3, 10, 11)) for i in range(12)]
    control = kind(items, bounds=Rect(0, 0, 300, header + 112), row_height=32,
                   dismiss_on_invoke=False)
    window = Window(width=500, height=300)
    runtime = mount(window, control)
    invoked = []
    control.on("command_invoked", lambda event: invoked.append(event.data["key"]))
    try:
        window.focus_component(control)
        for key, expected in ((0x22, 4), (0x22, 7), (0x22, 9), (0x22, 9),
                              (0x21, 6), (0x21, 2), (0x21, 0)):
            send(window, PlatformEventKind.KEY_DOWN, key_code=key)
            assert control.active_item.key == expected
            row = control.row_bounds(expected)
            assert header <= row.y and row.bottom <= control.bounds.bottom
            if expected == 4:
                assert row.y == header
        control.bounds = Rect(0, 0, 300, header + 64)
        send(window, PlatformEventKind.KEY_DOWN, key_code=0x22)
        assert control.active_item.key == 2
        assert not invoked and window.focused_component is control
        send(window, PlatformEventKind.KEY_DOWN, key_code=0x0D)
        assert invoked == [2]
    finally:
        runtime.unmount()


@pytest.mark.parametrize("backend,up,down", [("x11", 0xFF55, 0xFF56), ("cocoa", 0x74, 0x79)])
def test_page_keys_respect_the_backend_and_preserve_the_query_selection(backend, up, down):
    items = [CommandItem("other", "Menu"), *(CommandItem(i, f"Tool {i}") for i in range(8))]
    palette = CommandPalette(items, bounds=Rect(0, 0, 280, 128), query="Tool", row_height=40)
    window = Window(width=400, height=250)
    runtime = mount(window, palette)
    try:
        window.focus_component(palette)
        palette.select(1, 3)
        window._platform_backend = SimpleNamespace(name=backend)
        send(window, PlatformEventKind.KEY_DOWN, key_code=0x22)
        assert palette.active_item.key == 0
        send(window, PlatformEventKind.KEY_DOWN, key_code=down)
        assert palette.active_item.key == 2 and palette.selected_text == "oo"
        send(window, PlatformEventKind.KEY_DOWN, key_code=up)
        assert palette.active_item.key == 0 and palette.query == "Tool"
        palette.set_query("missing")
        send(window, PlatformEventKind.KEY_DOWN, key_code=down)
        assert palette.active_item is None and palette.query == "missing"
    finally:
        window._platform_backend = None
        runtime.unmount()
