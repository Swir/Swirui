"""Retained pane state, geometry and input in a center-only workspace."""

from swirui import (
    FUTURE_LIGHT,
    Button,
    DataGrid,
    DataGridColumn,
    DockPane,
    DockWorkspace,
    Input,
    Panel,
    Window,
    mount,
)
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Rect


def _workspace(*, center_only=False):
    box = Rect(0, 0, 0, 0)
    panes = (
        DockPane("tools", "Tools", Input("draft", bounds=box), dock="left", extent=160),
        DockPane("edit", "Editor", Input("title", bounds=box, accessible_name="Text field")),
        DockPane("run", "Preview", Button("Run", bounds=box)),
    )
    return DockWorkspace(panes, bounds=Rect(20, 30, 660, 400), key="desk",
                         center_only=center_only, theme=FUTURE_LIGHT)


def test_center_uses_canvas_and_no_tab_or_edge_header_targets() -> None:
    desk = _workspace(center_only=True)
    tools, editor, run = (pane.content for pane in desk.panes)
    desk.prepare_layout(desk.bounds)
    assert desk.active_key == desk.active_center_key == "edit"
    assert editor.visible and not tools.visible and not run.visible
    assert editor.bounds == desk.content_bounds("edit") == desk.bounds
    assert desk.pane_bounds("tools") == Rect(20, 30, 0, 0)
    assert desk.header_height == 0
    node = desk.build_scene_node()
    assert node.fill == FUTURE_LIGHT.surface_color("canvas")
    assert not node.children and not node.hit_testable
    tree = desk.accessibility_snapshot()
    assert tree.value_text == "Editor" and not tree.focusable
    assert [c.name for c in tree.children] == ["Text field"]
    handle = NativeWindowHandle(1)
    for code in (0x24, 0x23, 0x25, 0x27):
        event = PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=code)
        assert not desk.emit("key_down", event=event).default_prevented
    for x in (27, 650):
        event = PlatformEvent(PlatformEventKind.POINTER_DOWN, handle,
                              x=x, y=35, button=PointerButton.LEFT)
        assert not desk.emit("pointer_down", event=event).default_prevented
    assert desk.active_key == "edit" and desk.center_only


def test_reversible_toggle_preserves_content_focus_and_selection() -> None:
    desk = _workspace()
    window = Window(width=760, height=480)
    runtime = mount(window, desk)
    try:
        tools, editor, run = (pane.content for pane in desk.panes)
        assert not desk.center_only and desk.active_key == "tools"
        assert editor.bounds == Rect(180, 64, 500, 366)
        window.focus_component(tools)
        tools.select(1, 4)
        generation = runtime.generation
        desk.center_only = True
        assert runtime.generation == generation + 1
        desk.center_only = True
        assert runtime.generation == generation + 1
        assert window.focused_component is editor
        assert tools.mounted and not window.can_focus(tools)
        assert window.focus_next() is editor and window.focus_next(reverse=True) is editor
        assert editor.bounds == desk.bounds
        desk.bounds = Rect(10, 12, 570, 350)
        assert editor.bounds == desk.bounds
        editor.select(0, 3)
        desk.activate_pane("run")
        assert window.focused_component is run and run.bounds == desk.bounds
        desk.activate_pane("edit")
        assert window.focused_component is editor and editor.selected_text == "tit"
        desk.center_only = False
        assert window.focused_component is editor and editor.bounds == Rect(170, 46, 410, 316)
        assert tools.visible and tools.selected_text == "raf"
        assert desk.header_height == 34 and desk.focusable
        assert any(n.key == "desk:pane:tools:header" for n in window.scene.walk())
    finally:
        runtime.unmount()


def test_explicit_edge_activation_restores_chrome_and_custom_focusability() -> None:
    desk = _workspace()
    desk.focusable = False
    desk.center_only = True
    desk.activate_pane("tools")
    assert not desk.center_only and not desk.focusable
    assert desk.active_key == "tools" and desk.active_center_key == "edit"
    assert desk.panes[0].content.visible


def test_hiding_inspector_keeps_uncommitted_grid_edit() -> None:
    desk = _workspace()
    grid = DataGrid(
        (DataGridColumn("title", "Title"),), ({"title": "First"},),
        bounds=desk.bounds, editable_columns=("title",),
    )
    desk.set_panes((DockPane("grid", "Inspector", grid, dock="right"), desk.panes[1]))
    window = Window(width=760, height=480)
    runtime = mount(window, desk)
    try:
        window.focus_component(grid)
        grid.begin_edit(0, "title").set_edit_text("Draft")
        desk.center_only = True
        assert window.focused_component is desk.panes[1].content
        desk.center_only = False
        assert grid.editing_cell == (0, "title", "Draft")
        assert grid.rows[0]["title"] == "First"
    finally:
        runtime.unmount()


def test_redocking_and_removing_last_center_reveal_regular_layout() -> None:
    desk = _workspace(center_only=True)
    desk.dock_pane("edit", "bottom", extent=120)
    assert desk.center_only and desk.active_key == desk.active_center_key == "run"
    assert desk.content_bounds("run") == desk.bounds and not desk.panes[1].content.visible
    desk.dock_pane("run", "right", extent=180)
    assert not desk.center_only and desk.active_center_key is None
    assert all(pane.content.visible for pane in desk.panes)
    assert desk.content_bounds("edit").height == 86
    desk.center_only = True
    assert not desk.center_only and desk.header_height == 34


def test_replacing_panes_keeps_focus_on_visible_content() -> None:
    desk = _workspace(center_only=True)
    window = Window(width=760, height=480)
    runtime = mount(window, desk)
    try:
        window.focus_component(desk.panes[1].content)
        tools, _, run = desk.panes
        desk.set_panes((tools, run))
        assert desk.center_only and desk.active_key == "run"
        assert window.focused_component is run.content
        desk.set_panes((tools,))
        assert not desk.center_only and tools.content.visible and desk.focusable
        assert window.focused_component is desk
        desk.set_panes(())
        assert desk.active_key is None
    finally:
        runtime.unmount()


def test_empty_center_and_no_focusable_content() -> None:
    desk = DockWorkspace((), bounds=Rect(0, 0, 600, 300), center_only=True)
    assert not desk.center_only
    desk.set_panes((DockPane("view", "View", Panel(bounds=desk.bounds)),))
    window = Window(width=760, height=480)
    runtime = mount(window, desk)
    try:
        window.focus_component(desk)
        desk.center_only = True
        assert window.focused_component is None
    finally:
        runtime.unmount()
