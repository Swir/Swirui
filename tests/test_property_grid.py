from __future__ import annotations

import pytest

from swirui import Inspector, PropertyEditorKind, PropertyGrid, PropertyItem, Window, mount
from swirui.core import AccessibilityRole
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind
from swirui.rendering import Rect


def _items() -> tuple[PropertyItem, ...]:
    return (
        PropertyItem("title", "Title", "Canvas", category="General"),
        PropertyItem("visible", "Visible", True, category="General"),
        PropertyItem(
            "opacity",
            "Opacity",
            0.75,
            category="Appearance",
            editor=PropertyEditorKind.FLOAT,
        ),
        PropertyItem("id", "Object ID", "node-7", category="Metadata", read_only=True),
    )


def test_property_grid_preserves_selection_by_stable_key() -> None:
    grid = PropertyGrid(_items(), bounds=Rect(0.0, 0.0, 520.0, 220.0), key="props")

    grid.select_key("opacity")
    grid.set_items(
        (
            PropertyItem("visible", "Visible", False),
            PropertyItem("opacity", "Opacity", 0.9, category="Appearance"),
            PropertyItem("title", "Title", "Scene"),
        )
    )

    assert grid.selected_index == 1
    assert grid.selected_item is not None
    assert grid.selected_item.key == "opacity"
    assert grid.selected_item.value == 0.9
    assert grid.accessible_value_text == "Opacity, property 2 of 3"


def test_entering_an_active_property_editor_preserves_the_draft_and_start_event():
    grid = Inspector(_items(), bounds=Rect(0, 0, 420, 220))
    starts = []
    grid.on("edit_started", lambda event: starts.append(event.data["key"]))
    grid.begin_edit("title").set_edit_buffer("North studio")
    grid.begin_edit("title").begin_edit()
    assert starts == ["title"]
    assert grid.edit_buffer == "North studio"
    grid.cancel_edit().begin_edit("title")
    assert grid.edit_buffer == "Canvas" and starts == ["title", "title"]


@pytest.mark.parametrize("key", ["gain", None])
def test_property_refresh_keeps_a_numeric_draft_with_its_key(key):
    gain = PropertyItem(key, "Gain", 10)
    grid = PropertyGrid([gain, PropertyItem("mode", "Mode", "Local")], bounds=Rect(0, 0, 400, 160))
    grid.begin_edit().set_edit_buffer("-")
    grid.set_items([PropertyItem("mode", "Mode", "Preview"), PropertyItem(key, "Volume", 10)])
    assert grid.editing_index == grid.selected_index == 1
    assert grid.edit_buffer == "-"
    assert grid.accessibility_snapshot().children[1].children[1].value_text == "-"
    grid.set_edit_buffer("-12").commit_edit()
    assert grid.items[1].value == -12


def test_property_refresh_honors_external_values_and_editor_changes():
    grid = Inspector([PropertyItem("n", "Count", 0)], bounds=Rect(0, 0, 400, 160))
    grid.begin_edit().set_edit_buffer("9")
    grid.set_items([PropertyItem("n", "Count", 1)])
    assert grid.edit_buffer == "1"
    grid.set_edit_buffer("99")
    grid.set_items([PropertyItem("n", "Count", True)])
    assert grid.editing_item is None and grid.edit_buffer == ""
    assert grid.items[0].value is True
    grid.set_items([PropertyItem("n", "Count", 2)]).begin_edit().set_edit_buffer("8")
    grid.set_items([PropertyItem("n", "Count", 2, read_only=True)])
    assert grid.editing_item is None and grid.edit_buffer == ""
    grid.set_items([PropertyItem("n", "Count", 2)]).begin_edit().set_edit_buffer("7")
    grid.set_items([])
    assert grid.editing_item is None and grid.edit_buffer == ""


def test_property_grid_edits_typed_values_and_reports_changes() -> None:
    grid = PropertyGrid(_items(), bounds=Rect(0.0, 0.0, 520.0, 220.0))
    changes: list[tuple[object, object]] = []
    grid.on(
        "property_changed",
        lambda event: changes.append((event.data["key"], event.data["value"])),
    )

    grid.begin_edit("title").set_edit_buffer("SwirUI").commit_edit()
    assert next(item for item in grid.items if item.key == "title").value == "SwirUI"

    grid.begin_edit("opacity").set_edit_buffer("0.625").commit_edit()
    assert next(item for item in grid.items if item.key == "opacity").value == 0.625
    assert changes == [("title", "SwirUI"), ("opacity", 0.625)]

    grid.begin_edit("opacity").set_edit_buffer("not-a-number")
    with pytest.raises(ValueError, match="valid number"):
        grid.commit_edit()
    assert grid.editing_item is not None
    grid.cancel_edit()
    assert grid.editing_item is None


def test_inspector_commits_number_corrected_with_backspace() -> None:
    grid = Inspector(_items(), bounds=Rect(0, 0, 520, 220))
    window = Window(width=600, height=300)
    runtime = mount(window, grid)
    handle = NativeWindowHandle(1)
    changed = []
    errors = []
    grid.on("property_changed", changed.append)
    grid.on("edit_error", errors.append)
    try:
        window.focus_component(grid)
        grid.begin_edit("opacity")
        window._apply_platform_event(PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=8))
        for text in ("\b", "\x7f", "\x018", "ignored\nline"):
            window._apply_platform_event(
                PlatformEvent(PlatformEventKind.TEXT_INPUT, handle, text=text)
            )
        assert grid.edit_buffer == "0.78"
        window._apply_platform_event(PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=13))
        assert grid.editing_item is None
        assert grid.selected_item is not None and grid.selected_item.value == 0.78
        assert [event.data["value"] for event in changed] == [0.78] and not errors
    finally:
        runtime.unmount()


def test_property_grid_boolean_read_only_scene_and_accessibility() -> None:
    grid = Inspector(
        _items(),
        bounds=Rect(8.0, 10.0, 540.0, 220.0),
        key="inspector",
    )

    grid.select_key("visible").toggle_selected()
    assert next(item for item in grid.items if item.key == "visible").value is False

    grid.begin_edit("id")
    assert grid.editing_item is None
    assert grid.selected_item is not None
    assert grid.selected_item.key == "id"
    with pytest.raises(PermissionError, match="read-only"):
        grid.set_value("id", "replacement")

    scene = grid.build_scene_node()
    texts = [node.text for node in scene.walk() if node.kind.value == "text"]
    assert "General / Visible" in texts
    assert "False" in texts
    assert "Metadata / Object ID" in texts
    assert any(node.key == "inspector:row:3:accent" for node in scene.walk())

    snapshot = grid.accessibility_snapshot(focused=grid)
    assert snapshot.role is AccessibilityRole.TABLE
    assert snapshot.focused is True
    assert snapshot.row_count == 4
    assert snapshot.column_count == 2
    assert snapshot.children[1].role is AccessibilityRole.ROW
    assert snapshot.children[1].selected is False
    assert snapshot.children[1].children[1].role is AccessibilityRole.CELL
    assert snapshot.children[1].children[1].value_text == "False"
    assert snapshot.children[3].selected is True
    assert snapshot.children[3].children[1].enabled is False
    assert snapshot.name == "Inspector"


def test_property_grid_validates_identity_and_editor_contract() -> None:
    with pytest.raises(ValueError, match="Duplicate property key"):
        PropertyGrid(
            (PropertyItem("same", "A", "x"), PropertyItem("same", "B", "y")),
            bounds=Rect(0.0, 0.0, 320.0, 100.0),
        )

    with pytest.raises(TypeError, match="Integer property values"):
        PropertyItem(
            "bad",
            "Bad",
            "one",
            editor=PropertyEditorKind.INTEGER,
        )

    grid = PropertyGrid(
        (PropertyItem("only", "Only", "value"),),
        bounds=Rect(0.0, 0.0, 320.0, 60.0),
    )
    with pytest.raises(KeyError, match="Unknown property key"):
        grid.select_key("missing")
