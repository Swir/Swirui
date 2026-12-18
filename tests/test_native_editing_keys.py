"""Route native key codes and their editing equivalents through a mounted window."""

import pytest

from swirui import DataGrid, DataGridColumn, Inspector, PropertyItem, Terminal, Window, mount
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind
from swirui.platforms.linux import _EDITING_KEYS as X11
from swirui.platforms.macos import _EDITING_KEYS as COCOA
from swirui.rendering import Rect

_HANDLE = NativeWindowHandle(1)
_BOUNDS = Rect(0, 0, 420, 180)


def _press(window, mapping, code, text="", *, shift=False):
    window._apply_platform_event(
        PlatformEvent(
            PlatformEventKind.KEY_DOWN,
            _HANDLE,
            key_code=code,
            editing_code=mapping.get(code, 0),
            shift=shift,
        )
    )
    if text:
        window._apply_platform_event(
            PlatformEvent(PlatformEventKind.TEXT_INPUT, _HANDLE, text=text)
        )


def _mounted_grid():
    grid = DataGrid(
        (DataGridColumn("id", "ID"), DataGridColumn("name", "Name")),
        ({"id": 1, "name": "Alpha"}, {"id": 2, "name": "Beta"}),
        bounds=_BOUNDS,
        selection_mode="multiple",
        editable_columns=("name",),
    )
    window = Window()
    mount(window, grid)
    window.focus_component(grid)
    grid.activate_cell(0, "name")
    return window, grid


@pytest.mark.parametrize("mapping,code,text", [(COCOA, 8, "c"), (COCOA, 13, "w"), (X11, 46, ".")])
def test_printable_keys_never_delete_or_commit_a_grid_draft(mapping, code, text):
    window, grid = _mounted_grid()
    grid.begin_edit(0, "name")
    _press(window, mapping, code, text)
    assert grid.editing_cell == (0, "name", "Alpha" + text)


def test_x11_q_does_not_open_a_cell_editor():
    window, grid = _mounted_grid()
    _press(window, X11, ord("q"), "q")  # Shares the Win32 code for F2.
    assert not grid.is_editing


@pytest.mark.parametrize(
    "mapping,f2,backspace,enter,left,down",
    [(COCOA, 0x78, 0x33, 0x24, 0x7B, 0x7D), (X11, 0xFFBF, 0xFF08, 0xFF0D, 0xFF51, 0xFF54)],
)
def test_grid_routes_native_editing_and_selection_keys(mapping, f2, backspace, enter, left, down):
    window, grid = _mounted_grid()
    _press(window, mapping, f2)
    assert grid.editing_cell == (0, "name", "Alpha")
    _press(window, mapping, backspace)
    _press(window, mapping, enter)
    assert not grid.is_editing and grid.rows[0]["name"] == "Alph"
    _press(window, mapping, left)
    _press(window, mapping, down, shift=True)
    assert grid.active_cell == (1, "id", 2)
    assert grid.selected_indices == (0, 1)


@pytest.mark.parametrize(
    "mapping,code,text,enter", [(X11, 46, ".", 0xFF0D), (COCOA, 13, "w", 0x24)]
)
def test_inspector_retains_printable_characters_until_return(mapping, code, text, enter):
    window = Window()
    inspector = Inspector([PropertyItem("name", "Name", "Alpha")], bounds=_BOUNDS)
    mount(window, inspector)
    window.focus_component(inspector)
    inspector.begin_edit("name")
    _press(window, mapping, code, text)
    assert inspector.edit_buffer == "Alpha" + text
    _press(window, mapping, enter)
    assert inspector.editing_item is None
    assert inspector.items[0].value == "Alpha" + text


@pytest.mark.parametrize(
    "mapping,left,w_key,enter", [(COCOA, 0x7B, 13, 0x24), (X11, 0xFF51, ord("w"), 0xFF0D)]
)
def test_terminal_only_submits_on_return(mapping, left, w_key, enter):
    window = Window()
    terminal = Terminal(bounds=_BOUNDS)
    mount(window, terminal)
    window.focus_component(terminal)
    submitted = []
    terminal.on("submitted", lambda event: submitted.append(event.data["command"]))
    terminal.input_text = "echo ab"
    _press(window, mapping, left)
    _press(window, mapping, w_key, "w")
    assert submitted == []
    assert terminal.input_text == "echo awb"
    _press(window, mapping, enter)
    assert submitted == ["echo awb"]
