from __future__ import annotations

from itertools import pairwise

import pytest

from swirui import Input, Panel, TabItem, Tabs, Window, mount
from swirui.core import AccessibilityRole
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Rect
from swirui.widgets.measurement import measure_line_width


def _panel(name: str) -> Panel:
    return Panel(bounds=Rect(0.0, 0.0, 20.0, 20.0), accessible_name=name)


def test_tab_headers_share_spare_width_with_long_labels_and_follow_pointer_hits():
    name = "Accent color adjustments"
    items = (TabItem("id", "ID", _panel("ID")), TabItem("color", name, _panel("Color")),
             TabItem("notes", "Notes", _panel("Notes"), disabled=True))
    tabs = Tabs(items, bounds=Rect(16, 48, 330, 200), key="tabs")
    window = Window(width=400, height=300)
    runtime = mount(window, tabs)
    try:
        def headers():
            return [n.bounds for n in tabs.build_scene_node().children if ":tab:" in n.key]

        first, middle, last = headers()
        assert middle.width >= measure_line_width(name, 14, "Segoe UI", 1, None) + 20
        assert first.width >= 44 and last.width >= 44
        assert first.right == middle.x and middle.right == last.x and last.right == 346
        assert middle.x < tabs.bounds.x + tabs.bounds.width / 3

        def click(x):
            window._apply_platform_event(PlatformEvent(
                PlatformEventKind.POINTER_DOWN, NativeWindowHandle(1), x=x, y=54,
                button=PointerButton.LEFT))

        click(middle.x)
        assert tabs.selected_key == "color" and items[1].content.visible
        click(last.x)
        assert tabs.selected_key == "color"
        click(first.x + 1)
        assert tabs.selected_key == "id"
        tabs.bounds = Rect(16, 48, 720, 200)
        assert [b.width for b in headers()] == [240, 240, 240]
        tabs.bounds = Rect(16, 48, 90, 200)
        assert [b.width for b in headers()] == [30, 30, 30]
        tabs.bounds = Rect(16, 48, 330, 200)
        tabs.set_tabs((items[0], TabItem("color", "Ink", items[1].content), items[2]))
        assert [b.width for b in headers()] == [110, 110, 110]
    finally:
        runtime.unmount()


def test_two_overflowing_headers_share_space_without_squeezing_short_targets():
    labels = ("ID", "Printer color management", "Export compression settings", "OK")
    tabs = Tabs(tuple(TabItem(i, label, _panel(label)) for i, label in enumerate(labels)),
                bounds=Rect(0, 0, 320, 160), key="tabs")
    bounds = [n.bounds for n in tabs.build_scene_node().children if ":tab:" in n.key]
    assert bounds[0].width == pytest.approx(44)
    assert bounds[3].width == pytest.approx(44)
    assert bounds[2].width > bounds[1].width > 80
    assert bounds[-1].right == 320
    assert all(left.right == pytest.approx(right.x) for left, right in pairwise(bounds))


def test_tabs_selects_one_page_and_arranges_active_content() -> None:
    overview = _panel("Overview page")
    logs = _panel("Logs page")
    tabs = Tabs(
        (
            TabItem("overview", "Overview", overview),
            TabItem("logs", "Logs", logs),
        ),
        bounds=Rect(10.0, 20.0, 420.0, 260.0),
        key="workspace-tabs",
        header_height=44.0,
    )

    assert tabs.selected_key == "overview"
    assert overview.visible is True
    assert logs.visible is False

    tabs.prepare_layout(tabs.bounds)
    assert overview.bounds == Rect(10.0, 64.0, 420.0, 216.0)

    tabs.select_key("logs")
    tabs.prepare_layout(tabs.bounds)
    assert tabs.selected_index == 1
    assert overview.visible is False
    assert logs.visible is True
    assert logs.bounds == Rect(10.0, 64.0, 420.0, 216.0)
    assert tabs.accessible_value_text == "Logs selected, 2 of 2"


def test_tabs_preserves_selection_by_stable_key_across_replacement() -> None:
    first = _panel("First")
    selected = _panel("Selected")
    tabs = Tabs(
        (
            TabItem("first", "First", first),
            TabItem("selected", "Selected", selected),
        ),
        bounds=Rect(0.0, 0.0, 320.0, 180.0),
        selected_key="selected",
    )

    replacement_selected = _panel("Selected v2")
    extra = _panel("Extra")
    tabs.set_tabs(
        (
            TabItem("selected", "Selected v2", replacement_selected),
            TabItem("extra", "Extra", extra),
        )
    )

    assert tabs.selected_key == "selected"
    assert tabs.selected_index == 0
    assert replacement_selected.visible is True
    assert extra.visible is False
    assert first.parent is None
    assert selected.parent is None


def test_updating_tab_descriptors_keeps_live_pages_and_pointer_selection():
    field = Input("Northline", bounds=Rect(0, 0, 200, 40))
    keep = _panel("Keep")
    remove = _panel("Remove")
    added = _panel("New")
    tabs = Tabs((TabItem("brand", "Brand", field), TabItem("keep", "Keep", keep),
                 TabItem("remove", "Remove", remove)), bounds=Rect(10, 10, 320, 140))
    window = Window(width=360, height=200)
    mount(window, tabs)
    lifecycle = []
    for name, page in (("field", field), ("keep", keep), ("remove", remove), ("new", added)):
        for event in ("mounted", "unmounted"):
            page.on(event, lambda e, name=name: lifecycle.append((name, e.type)))

    def pointer(kind, x):
        window._apply_platform_event(PlatformEvent(
            kind, NativeWindowHandle(1), x=x, y=field.bounds.y + 12, button=PointerButton.LEFT,
        ))

    pointer(PlatformEventKind.POINTER_DOWN, field.bounds.x + 2)
    assert window.pointer_capture_component is field
    tabs.set_tabs((TabItem("keep", "Keep", keep), TabItem("brand", "Brand details", field),
                   TabItem("new", "New", added)))
    assert window.pointer_capture_component is field and window.focused_component is field
    assert tabs.children == [keep, field, added] and remove.parent is None
    assert sorted(lifecycle) == [("new", "mounted"), ("remove", "unmounted")]
    assert tabs.selected_index == 1
    assert tabs.accessible_value_text == "Brand details selected, 2 of 3"
    pointer(PlatformEventKind.POINTER_UP, field.bounds.right - 2)
    assert field.selected_text == "Northline" and window.pointer_capture_component is None


@pytest.mark.parametrize("change", ["disable", "replace", "switch", "clear"])
def test_inactive_page_gives_up_capture_and_focus(change):
    first = Input("Northline", bounds=Rect(0, 0, 200, 40))
    second = TabItem("notes", "Notes", _panel("Notes"))
    tabs = Tabs((TabItem("brand", "Brand", first), second), bounds=Rect(10, 10, 320, 140))
    window = Window(width=360, height=200)
    mount(window, tabs)
    window.focus_component(first)
    first.select(0, 5)
    window.capture_pointer(first)
    if change == "disable":
        tabs.set_tabs((TabItem("brand", "Brand", first, disabled=True), second))
    elif change == "replace":
        tabs.set_tabs((TabItem("brand", "Brand details", _panel("Brand details")), second))
    elif change == "switch":
        tabs.select_key("notes")
    else:
        tabs.set_tabs(())
    assert window.pointer_capture_component is None and window.focused_component is tabs
    assert first.selected_text == "North"


def test_rejected_tab_update_keeps_existing_pages_and_drops_partial_additions():
    current = TabItem("brand", "Brand", _panel("Brand"))
    tabs = Tabs((current,), bounds=Rect(0, 0, 240, 180))
    mount(Window(), tabs)
    fresh = TabItem("notes", "Notes", _panel("Notes"))
    previous_parent = _panel("Source")
    sibling = _panel("Sibling")
    previous_parent.add(fresh.content, sibling)
    with pytest.raises(ValueError, match="own child"):
        tabs.set_tabs((fresh, TabItem("invalid", "Invalid", tabs)))
    assert tabs.tabs == (current,) and tabs.selected_key == "brand"
    assert tabs.children == [current.content] and current.content.mounted
    assert fresh.content.parent is previous_parent and not fresh.content.mounted
    assert previous_parent.children == [fresh.content, sibling]


def test_tabs_skips_disabled_selection_and_rejects_invalid_descriptors() -> None:
    tabs = Tabs(
        (
            TabItem("a", "A", _panel("A")),
            TabItem("b", "B", _panel("B"), disabled=True),
            TabItem("c", "C", _panel("C")),
        ),
        bounds=Rect(0.0, 0.0, 300.0, 180.0),
    )

    tabs.select_index(1)
    assert tabs.selected_key == "a"
    tabs.select_key("c")
    assert tabs.selected_key == "c"

    with pytest.raises(KeyError, match="Unknown tab key"):
        tabs.select_key("missing")

    shared = _panel("Shared")
    with pytest.raises(ValueError, match="distinct content"):
        Tabs(
            (TabItem("one", "One", shared), TabItem("two", "Two", shared)),
            bounds=Rect(0.0, 0.0, 300.0, 180.0),
        )


@pytest.mark.parametrize(("selected", "updated", "disabled", "expected"), [
    ("accent", ("brand", "notes"), (), "notes"),
    ("accent", ("brand", "accent", "notes"), ("accent",), "notes"),
    ("notes", ("brand", "accent"), (), "accent"),
    ("notes", ("new", "accent", "brand"), ("accent",), "brand"),
    ("accent", ("new", "notes", "brand"), (), "notes"),
    ("notes", ("new", "brand"), ("brand",), "new"),
    ("notes", ("brand",), ("brand",), None),
])
def test_tab_update_selects_a_surviving_neighbor(selected, updated, disabled, expected):
    pages = {key: _panel(key) for key in ("brand", "accent", "notes", "new")}
    tabs = Tabs(
        [TabItem(key, key, pages[key]) for key in ("brand", "accent", "notes")],
        bounds=Rect(0, 0, 360, 240),
        selected_key=selected,
    )
    tabs.set_tabs([TabItem(key, key, pages[key], disabled=key in disabled) for key in updated])

    assert tabs.selected_key == expected
    visible = [key for key in updated if pages[key].visible]
    assert visible == ([] if expected is None else [expected])


def test_tabs_scene_and_accessibility_expose_selected_tab() -> None:
    overview = _panel("Overview content")
    settings = _panel("Settings content")
    tabs = Tabs(
        (
            TabItem("overview", "Overview", overview),
            TabItem("settings", "Settings", settings),
        ),
        bounds=Rect(0.0, 0.0, 400.0, 220.0),
        key="tabs",
        selected_key="settings",
    )

    scene = tabs.build_scene_node()
    header_nodes = [child for child in scene.children if child.key.startswith("tabs:tab:")]
    assert len(header_nodes) == 2
    assert any(
        grandchild.key == "tabs:tab:1:accent"
        for child in header_nodes
        for grandchild in child.children
    )

    snapshot = tabs.accessibility_snapshot(focused=tabs)
    assert snapshot.role is AccessibilityRole.GROUP
    assert snapshot.focused is True
    tab_nodes = [child for child in snapshot.children if child.role is AccessibilityRole.BUTTON]
    assert [child.name for child in tab_nodes] == ["Overview", "Settings"]
    assert tab_nodes[0].selected is False
    assert tab_nodes[1].selected is True
    assert tab_nodes[1].active is True
    assert any(child.name == "Settings content" for child in snapshot.children)
