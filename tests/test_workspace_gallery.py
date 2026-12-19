import runpy
from pathlib import Path

from swirui import FUTURE_LIGHT, Window, mount
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind

Workspace = runpy.run_path(str(Path(__file__).parents[1] / "examples/workspace_gallery.py"))[
    "Workspace"
]


def test_workspace_filters_navigates_and_switches_theme_with_persistent_state():
    workspace = Workspace()
    window = Window(width=1280, height=840)
    runtime = mount(window, workspace)
    try:
        workspace.search.value = "aurora"
        assert len(workspace.grid.rows) == 10
        workspace.grid.begin_edit(2, "name")
        workspace.grid.set_edit_text("My unfinished project")
        workspace.mode.emit("click")
        assert workspace.theme == FUTURE_LIGHT and workspace.search.value == "aurora"
        assert workspace.grid.editing_cell == (2, "name", "My unfinished project")
        workspace.sidebar.select_key("assets")
        assert workspace.tabs.selected_key == "assets" and workspace.assets.visible
        assert not workspace.search.visible and "Home / End" in workspace.hint.text
        window.focus_component(workspace.assets)
        window._apply_platform_event(
            PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=0x23)
        )
        assert workspace.tabs.selected_key == "assets"
        assert workspace.assets.selected_index == 1999
        offset = workspace.assets.scroll_offset
        workspace.tabs.select_key("files")
        assert workspace.sidebar.selected_key == "files"
        workspace.tabs.select_key("assets")
        assert workspace.assets.selected_index == 1999 and workspace.assets.scroll_offset == offset
    finally:
        runtime.unmount()


def palette_key(window, code, *, ctrl=False):
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=code, ctrl=ctrl,
    ))


def test_workspace_palette_cancel_and_theme_return_to_the_selected_filter_text():
    workspace = Workspace()
    window = Window(width=1280, height=840)
    runtime = mount(window, workspace)
    try:
        window.focus_component(workspace.search)
        workspace.search.value = "Aurora"
        workspace.search.select(1, 4)
        for close_key in (0x1B, 0x4B, 0x0D):  # Escape, toggle shortcut, run theme command.
            palette_key(window, 0x4B, ctrl=True)
            assert window.focused_component is workspace.palette
            palette_key(window, close_key, ctrl=close_key == 0x4B)
            assert not workspace.command_dialog.is_open
            assert window.focused_component is workspace.search
            assert workspace.search.selected_text == "uro"
        assert workspace.theme == FUTURE_LIGHT
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.TEXT_INPUT, NativeWindowHandle(1), text="X",
        ))
        assert workspace.search.value == "AXra"
    finally:
        runtime.unmount()


def test_workspace_palette_round_trip_preserves_an_uncommitted_cell_edit():
    workspace = Workspace()
    window = Window(width=1280, height=840)
    runtime = mount(window, workspace)
    grid = workspace.grid
    committed = []
    cancelled = []
    grid.on("cell_edit_committed", committed.append)
    grid.on("cell_edit_cancelled", cancelled.append)
    try:
        window.focus_component(grid)
        palette_key(window, 0x71)  # F2
        row, column, original = grid.editing_cell
        draft = original + " draft"
        grid.set_edit_text(draft)
        for code, ctrl, translated in ((0x1B, False, "\x1b"), (0x4B, True, "\x0b"),
                                       (0x0D, False, "\r")):
            palette_key(window, 0x4B, ctrl=True)
            assert workspace.command_dialog.is_open
            assert grid.editing_cell == (row, column, draft)
            palette_key(window, code, ctrl=ctrl)
            window._apply_platform_event(PlatformEvent(
                PlatformEventKind.TEXT_INPUT, NativeWindowHandle(1), text=translated,
            ))
            assert window.focused_component is grid and not workspace.command_dialog.is_open
            assert grid.editing_cell == (row, column, draft)
            assert grid.rows[row][column] == original
            assert not cancelled and not committed

        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.TEXT_INPUT, NativeWindowHandle(1), text=" – Ł",
        ))
        palette_key(window, 0x0D)
        assert not grid.is_editing and grid.rows[row][column] == draft + " – Ł"
        assert [event.data["value"] for event in committed] == [draft + " – Ł"]
        assert not cancelled
    finally:
        runtime.unmount()


def test_workspace_suspended_grid_edit_obeys_filter_changes_and_ordinary_blur():
    workspace = Workspace()
    window = Window(width=1280, height=840)
    runtime = mount(window, workspace)
    grid = workspace.grid
    reasons = []
    grid.on("cell_edit_cancelled", lambda e: reasons.append(e.data["reason"]))
    try:
        window.focus_component(grid)
        palette_key(window, 0x71)
        original = grid.rows[1]["name"]
        grid.set_edit_text("Before filter")
        workspace.open_commands()
        grid.set_filter(lambda row: row["name"] != original)
        palette_key(window, 0x1B)
        assert window.focused_component is grid and not grid.is_editing
        assert reasons == ["filter_changed"]

        grid.set_filter(None)
        grid.begin_edit(1, "name").set_edit_text("Ordinary blur")
        window.focus_component(workspace.search)
        assert not grid.is_editing and grid.rows[1]["name"] == original
        assert reasons == ["filter_changed", "focus_lost"]
    finally:
        runtime.unmount()


def test_workspace_can_revisit_and_discard_a_draft_after_an_asset_command():
    workspace = Workspace()
    window = Window(width=1280, height=840)
    runtime = mount(window, workspace)
    grid = workspace.grid
    try:
        window.focus_component(grid)
        grid.begin_edit(1, "name").set_edit_text("Unpublished")
        original = grid.rows[1]["name"]
        workspace.open_commands()
        workspace.palette.activate_key(40)
        assert window.focused_component is workspace.assets
        assert grid.editing_cell == (1, "name", "Unpublished")
        workspace.open_commands()
        workspace.palette.activate_key("projects")
        assert window.focused_component is grid and grid.editing_cell == (1, "name", "Unpublished")
        palette_key(window, 0x1B)
        assert not grid.is_editing and grid.rows[1]["name"] == original
    finally:
        runtime.unmount()


def test_workspace_palette_falls_back_when_previous_focus_is_unavailable():
    workspace = Workspace()
    window = Window(width=1280, height=840)
    runtime = mount(window, workspace)
    try:
        for previous in (None, workspace.search):
            window.focus_component(previous)
            workspace.open_commands()
            workspace.tabs.select_key("files")
            palette_key(window, 0x1B)
            assert window.focused_component is workspace.commands
            workspace.tabs.select_key("projects")
    finally:
        runtime.unmount()


def test_page_commands_focus_the_destination_before_the_next_key():
    workspace = Workspace()
    window = Window(width=1280, height=840)
    runtime = mount(window, workspace)
    try:
        for query, page in (
            ("Show project files", workspace.tree),
            ("Show asset library", workspace.assets),
            ("Show projects", workspace.grid),
        ):
            palette_key(window, 0x4B, ctrl=True)
            workspace.palette.set_query(query)
            palette_key(window, 0x0D)
            assert not workspace.command_dialog.is_open and window.focused_component is page
            palette_key(window, 0x23)
            assert page.selected_index is not None and page.selected_index > 0
    finally:
        runtime.unmount()


def test_workspace_command_palette_restores_focus_and_invokes_last_asset_bookmark():
    workspace = Workspace()
    window = Window(width=1280, height=840)
    runtime = mount(window, workspace)
    try:
        # Window-wide shortcuts must also work before any child has focus.
        assert window.focused_component is None
        window._apply_platform_event(
            PlatformEvent(
                PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=0x4B, ctrl=True
            )
        )
        assert workspace.command_dialog.is_open and window.focused_component is workspace.palette
        for char in "open asset":
            window._apply_platform_event(
                PlatformEvent(PlatformEventKind.TEXT_INPUT, NativeWindowHandle(1), text=char)
            )
        assert len(workspace.palette.filtered_items) == 50
        for code in (0x23, 0x0D):
            window._apply_platform_event(
                PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=code)
            )
        assert workspace.assets.selected_index == 1960 and workspace.tabs.selected_key == "assets"
        assert not workspace.command_dialog.is_open and window.focused_component is workspace.assets
        palette_key(window, 0x28)
        assert workspace.assets.selected_index == 1961
        workspace.open_commands()
        window._apply_platform_event(
            PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=0x09)
        )
        assert window.focused_component is workspace.palette
        window._apply_platform_event(
            PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=0x1B)
        )
        assert not workspace.command_dialog.is_open and window.focused_component is workspace.assets
    finally:
        runtime.unmount()
