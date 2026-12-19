from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from swirui import (
    FUTURE_DARK,
    FUTURE_LIGHT,
    FileFilter,
    FilePicker,
    FolderPicker,
    Panel,
    ScrollView,
    Window,
    mount,
)
from swirui.core import AccessibilityRole
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Rect
from swirui.widgets.measurement import measure_line_width


def test_file_picker_filters_sorts_and_preserves_selection(tmp_path: Path) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "beta.txt").write_text("beta", encoding="utf-8")
    (tmp_path / "alpha.txt").write_text("alpha", encoding="utf-8")
    (tmp_path / "image.png").write_bytes(b"png")
    (tmp_path / ".secret.txt").write_text("hidden", encoding="utf-8")

    picker = FilePicker(
        bounds=Rect(0.0, 0.0, 620.0, 360.0),
        directory=tmp_path,
        filters=(FileFilter("Text", ("*.txt",)),),
        key="files",
    )

    assert [entry.name for entry in picker.entries] == ["assets", "alpha.txt", "beta.txt"]
    picker.select_path(tmp_path / "beta.txt")
    assert picker.selected_path == (tmp_path / "beta.txt").absolute()

    (tmp_path / "gamma.txt").write_text("gamma", encoding="utf-8")
    picker.refresh()
    assert picker.selected_path == (tmp_path / "beta.txt").absolute()
    assert [entry.name for entry in picker.entries] == [
        "assets",
        "alpha.txt",
        "beta.txt",
        "gamma.txt",
    ]

    picker.set_show_hidden(True)
    assert ".secret.txt" in {entry.name for entry in picker.entries}


def test_file_picker_navigation_confirmation_and_filter_switch(tmp_path: Path) -> None:
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "readme.md").write_text("# demo", encoding="utf-8")
    (folder / "notes.txt").write_text("notes", encoding="utf-8")

    picker = FilePicker(
        bounds=Rect(0.0, 0.0, 600.0, 330.0),
        directory=tmp_path,
        filters=(
            FileFilter("Markdown", ("*.md",)),
            FileFilter("Text", ("*.txt",)),
        ),
        key="file-picker",
    )
    picker.select_path(folder)
    picker.activate_selected()
    assert picker.current_directory == folder.absolute()
    assert [entry.name for entry in picker.entries] == ["readme.md"]

    picker.set_active_filter(1)
    assert [entry.name for entry in picker.entries] == ["notes.txt"]
    picker.select_path(folder / "notes.txt")
    confirmed: list[Path] = []
    picker.on("selection_confirmed", lambda event: confirmed.append(event.data["path"]))
    picker.confirm_selection()
    assert confirmed == [(folder / "notes.txt").absolute()]

    picker.navigate_parent()
    assert picker.current_directory == tmp_path.absolute()


@pytest.mark.parametrize("picker_type", [FilePicker, FolderPicker])
def test_return_to_parent_reveals_the_folder_just_left(tmp_path, picker_type):
    for index in range(10):
        (tmp_path / f"project-{index}").mkdir()
    child = tmp_path / "project-9"
    picker = picker_type(directory=child, bounds=Rect(0, 0, 400, 180))
    selections = []
    for event in ("entries_changed", "directory_changed"):
        picker.on(event, lambda e: selections.append((e.type, picker.selected_path)))

    picker.navigate_parent()
    assert selections == [("entries_changed", child), ("directory_changed", child)]
    assert picker.scroll_row > 0
    assert picker.selected_index in picker.visible_range()
    assert picker.row_bounds(picker.selected_index).bottom <= picker.body_bounds().bottom
    assert any(row.selected and row.name == child.name
               for row in picker.accessibility_snapshot().children)
    picker.activate_selected()
    assert picker.current_directory == child


def test_return_to_parent_falls_back_when_child_is_hidden_or_removed(tmp_path):
    visible = tmp_path / "Samples"
    hidden = tmp_path / ".draft"
    visible.mkdir()
    hidden.mkdir()
    picker = FolderPicker(directory=hidden, bounds=Rect(0, 0, 400, 180))
    picker.navigate_parent()
    assert picker.selected_folder == visible
    picker.navigate_to(visible)
    visible.rmdir()
    picker.navigate_parent()
    assert picker.entries == () and picker.selected_folder == tmp_path


def test_folder_picker_only_lists_folders_and_confirms_current_directory(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    (tmp_path / "file.txt").write_text("not a folder", encoding="utf-8")

    picker = FolderPicker(
        bounds=Rect(0.0, 0.0, 600.0, 320.0),
        directory=tmp_path,
        key="folders",
    )
    assert [entry.name for entry in picker.entries] == ["first", "second"]
    assert picker.selected_folder == first.absolute()

    picker.select_path(second)
    assert picker.selected_folder == second.absolute()
    confirmed: list[Path] = []
    picker.on("selection_confirmed", lambda event: confirmed.append(event.data["path"]))
    picker.confirm_selection()
    assert confirmed == [second.absolute()]

    empty = tmp_path / "empty"
    empty.mkdir()
    picker.navigate_to(empty)
    assert picker.entries == ()
    assert picker.selected_folder == empty.absolute()


def test_file_picker_scene_virtualization_and_accessibility(tmp_path: Path) -> None:
    for index in range(40):
        (tmp_path / f"item-{index:02d}.txt").write_text(str(index), encoding="utf-8")

    picker = FilePicker(
        bounds=Rect(10.0, 20.0, 560.0, 260.0),
        directory=tmp_path,
        filters=(FileFilter("Text", ("*.txt",)),),
        row_height=28.0,
        key="browser",
    )
    scene = picker.build_scene_node()
    row_keys = [
        node.key
        for node in scene.walk()
        if ":row:" in node.key and node.key.count(":") == 2
    ]
    assert 0 < len(row_keys) < len(picker.entries)
    assert "browser:header" in {node.key for node in scene.walk()}
    assert "browser:action" in {node.key for node in scene.walk()}

    picker.select_index(30)
    assert picker.scroll_row > 0
    assert picker.row_bounds(30).bottom <= picker.body_bounds().bottom
    rows = next(node for node in picker.build_scene_node().walk() if node.key == "browser:body")
    assert rows.clip_to_bounds and rows.bounds == picker.body_bounds()
    assert any(node.key == "browser:row:30:name" for node in rows.children)
    snapshot = picker.accessibility_snapshot(focused=picker)
    assert snapshot.role is AccessibilityRole.LIST
    assert snapshot.focused is True
    assert snapshot.row_count == 40
    assert snapshot.children
    assert any(child.selected for child in snapshot.children)


def test_file_picker_validates_filters_and_directory(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="patterns"):
        FileFilter("Empty", ())
    with pytest.raises(IndexError, match="active_filter_index"):
        FilePicker(
            bounds=Rect(0.0, 0.0, 320.0, 200.0),
            directory=tmp_path,
            filters=(FileFilter("Text", ("*.txt",)),),
            active_filter_index=3,
        )
    with pytest.raises(FileNotFoundError):
        FilePicker(
            bounds=Rect(0.0, 0.0, 320.0, 200.0),
            directory=tmp_path / "missing",
        )


@pytest.mark.parametrize("picker_type", [FilePicker, FolderPicker])
def test_picker_tracks_precision_scroll_and_clicks_the_visible_entry(tmp_path, picker_type):
    for index in range(12):
        (tmp_path / f"set-{index:02}").mkdir()
    picker = picker_type(bounds=Rect(0, 0, 240, 175), directory=tmp_path, row_height=30)
    window = Window()
    mount(window, picker)
    body = picker.body_bounds()
    handle = NativeWindowHandle(1)
    for _ in range(8):
        window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_SCROLL, handle,
                                                  x=30, y=body.y + 20, delta_y=6))
    assert picker.row_bounds(0).y == body.y - 48 and picker.scroll_row == 1
    assert list(picker.visible_range()) == [1, 2, 3, 4]
    assert [node.row_index for node in picker.accessibility_snapshot().children] == [1, 2, 3, 4]
    window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_DOWN, handle,
                                              x=30, y=body.y + 20, button=PointerButton.LEFT))
    assert picker.selected_index == 2
    picker.select_index(0)
    window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_SCROLL, handle,
                                              x=30, y=body.y + 20, delta_y=48))
    assert picker.row_bounds(0).y == body.y - 48
    window._apply_platform_event(PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=0x24))
    assert picker.selected_index == 0 and picker.row_bounds(0).y == body.y


def test_picker_passes_only_unused_scroll_to_its_parent(tmp_path):
    for index in range(4):
        (tmp_path / f"set-{index}").mkdir()
    picker = FilePicker(bounds=Rect(0, 0, 240, 175), directory=tmp_path, row_height=30)
    parent = ScrollView(bounds=Rect(0, 0, 320, 240), content_height=500, content_width=600)
    parent.add(picker)
    window = Window()
    mount(window, parent)
    handle = NativeWindowHandle(1)
    window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_SCROLL, handle,
                                              x=30, y=70, delta_y=48))
    assert picker.row_bounds(3).bottom == picker.body_bounds().bottom
    assert parent.scroll_y == 13
    window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_SCROLL, handle,
                                              x=30, y=70, delta_y=11, shift=True))
    assert parent.scroll_x == 11 and parent.scroll_y == 13
    picker.bounds = Rect(0, 0, 240, 300)
    assert picker.scroll_row == 0 and picker.row_bounds(0).y == picker.body_bounds().y


@pytest.mark.parametrize("picker_type", [FilePicker, FolderPicker])
def test_picker_inherits_appearance_without_rescanning_or_moving_selection(tmp_path, picker_type):
    for i in range(12):
        (tmp_path / f"set-{i:02}").mkdir()
    target = tmp_path / "set-11"
    options = {}
    if picker_type is FilePicker:
        target = tmp_path / "paper.json"
        target.touch()
        options["filters"] = (FileFilter("Theme", ("*.json",)),)
    bounds = Rect(0, 0, 460, 200)
    picker = picker_type(bounds=bounds, directory=tmp_path, key="picker", **options)
    picker.select_path(target)
    entries, scroll, active_filter = picker.entries, picker.scroll_row, picker.active_filter
    assert scroll > 0
    parent = Panel(bounds=bounds)
    parent.add(picker)
    for theme in (FUTURE_DARK, replace(FUTURE_LIGHT.with_accent("#126D58"), font_family="Arial")):
        parent.theme = theme
        nodes = {node.key: node for node in picker.build_scene_node().walk()}
        assert nodes["picker:header"].fill == theme.surface_color("raised")
        assert nodes[f"picker:row:{picker.selected_index}"].fill == theme.surface_color("selection")
        assert nodes["picker:action"].fill == theme.surface_color("accent")
        assert nodes["picker:action-label"].fill == theme.text_color("on_accent")
        assert nodes["picker:path"].font_family == theme.font_family
        icon = nodes[f"picker:row:{picker.selected_index}:icon"]
        assert not icon.hit_testable
        assert icon.fill == theme.surface_color("focus" if picker_type is FolderPicker else "muted")
        assert icon.bounds.right < nodes[f"picker:row:{picker.selected_index}:name"].bounds.x
        assert picker.selected_path == target and picker.scroll_row == scroll
        assert picker.entries is entries and picker.active_filter is active_filter
    picker.enabled = False
    nodes = {node.key: node for node in picker.build_scene_node().walk()}
    assert nodes["picker:action"].fill == theme.surface_color("disabled")
    assert nodes["picker:action-label"].fill == theme.text_color("disabled_text")


def test_file_picker_keeps_explicit_font_and_theme_scope(tmp_path):
    (tmp_path / "folder").mkdir()
    bounds = Rect(0, 0, 440, 200)
    picker = FilePicker(bounds=bounds, directory=tmp_path, theme=FUTURE_LIGHT, font_family="Arial")
    parent = Panel(bounds=bounds, theme=FUTURE_DARK)
    parent.add(picker)
    assert picker.effective_theme is FUTURE_LIGHT
    for theme in (FUTURE_LIGHT, FUTURE_DARK):
        nodes = {node.key: node for node in picker.build_scene_node().walk()}
        assert nodes[picker.key + ":path"].font_family == "Arial"
        assert nodes[picker.key + ":action"].fill == theme.surface_color("disabled")
        picker.theme = None


@pytest.mark.parametrize("picker_type", [FilePicker, FolderPicker])
def test_narrow_picker_shows_distinct_endings_and_retains_full_paths(tmp_path, picker_type):
    directory = tmp_path / "Editorial workspace" / "Approved palettes"
    directory.mkdir(parents=True)
    prefix = "Northline custom material library for publication - "
    names = [prefix + ending for ending in ("Midnight", "Sunrise")]
    if picker_type is FilePicker:
        names = [name + ".json" for name in names]
    for name in names:
        entry = directory / name
        if picker_type is FolderPicker:
            entry.mkdir()
        else:
            entry.touch()
    picker = picker_type(bounds=Rect(0, 0, 235, 200), directory=directory, key="picker")
    picker.select_path(directory / names[1])
    confirmed = []
    picker.on("selection_confirmed", lambda event: confirmed.append(event.data["path"]))

    def labels():
        nodes = {n.key: n for n in picker.build_scene_node().walk()}
        return [nodes["picker:path"], nodes["picker:row:0:name"], nodes["picker:row:1:name"]]

    path, first, second = labels()
    assert "…" in path.text and path.text.endswith(directory.name)
    for label, name in zip((first, second), names, strict=True):
        assert label.text.startswith("N") and "…" in label.text
        assert label.text.endswith(name.rsplit(" ", 1)[1])
    for label in (path, first, second):
        assert measure_line_width(label.text, 12, label.font_family, 1, None) <= label.bounds.width
    assert [item.name for item in picker.accessibility_snapshot().children] == names
    picker.confirm_selection()
    assert confirmed == [directory / names[1]]
    picker.bounds = Rect(0, 0, 3, 200)
    assert all(label.text == "" for label in labels())
    picker.bounds = Rect(0, 0, 3200, 200)
    assert [label.text for label in labels()] == [str(directory), *names]
    renamed = directory / "Renamed"
    (directory / names[1]).rename(renamed)
    picker.refresh()
    assert [label.text for label in labels()] == [str(directory), names[0], renamed.name]
