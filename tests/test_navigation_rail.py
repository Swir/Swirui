from __future__ import annotations

import pytest

from swirui import NavigationItem, NavigationRail, Sidebar, Window, mount
from swirui.core import AccessibilityRole
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Rect


def test_navigation_rail_selects_and_preserves_stable_key() -> None:
    rail = NavigationRail(
        (
            NavigationItem("home", "Home", "HM"),
            NavigationItem("settings", "Settings", "ST"),
        ),
        bounds=Rect(8.0, 12.0, 88.0, 240.0),
        key="rail",
    )

    assert rail.selected_key == "home"
    rail.select_key("settings")
    assert rail.selected_index == 1
    assert rail.accessible_value_text == "Settings selected, 2 of 2"

    rail.set_items(
        (
            NavigationItem("settings", "Settings v2", "SV"),
            NavigationItem("logs", "Logs", "LG"),
        )
    )
    assert rail.selected_key == "settings"
    assert rail.selected_index == 0
    assert rail.selected_item is not None
    assert rail.selected_item.label == "Settings v2"


def test_navigation_rail_skips_disabled_items_and_validates_identity() -> None:
    rail = NavigationRail(
        (
            NavigationItem("home", "Home"),
            NavigationItem("disabled", "Disabled", disabled=True),
            NavigationItem("logs", "Logs"),
        ),
        bounds=Rect(0.0, 0.0, 96.0, 240.0),
    )

    rail.select_index(1)
    assert rail.selected_key == "home"
    rail.select_key("logs")
    assert rail.selected_key == "logs"

    with pytest.raises(KeyError, match="Unknown navigation key"):
        rail.select_key("missing")

    with pytest.raises(ValueError, match="Duplicate navigation key"):
        NavigationRail(
            (NavigationItem("same", "A"), NavigationItem("same", "B")),
            bounds=Rect(0.0, 0.0, 96.0, 200.0),
        )


def test_navigation_rail_scene_compact_and_expanded_labels() -> None:
    rail = NavigationRail(
        (NavigationItem("dashboard", "Dashboard", "DB"),),
        bounds=Rect(10.0, 20.0, 92.0, 180.0),
        key="nav",
    )

    compact_scene = rail.build_scene_node()
    compact_labels = [node for node in compact_scene.walk() if node.kind.value == "text"]
    assert [node.text for node in compact_labels] == ["DB"]
    assert any(node.key == "nav:item:0:accent" for node in compact_scene.walk())

    rail.set_expanded(True)
    expanded_scene = rail.build_scene_node()
    expanded_labels = [node for node in expanded_scene.walk() if node.kind.value == "text"]
    assert [node.text for node in expanded_labels] == ["Dashboard"]


def test_navigation_rail_accessibility_and_sidebar_defaults() -> None:
    sidebar = Sidebar(
        (
            NavigationItem("home", "Home"),
            NavigationItem("settings", "Settings", disabled=True),
            NavigationItem("about", "About"),
        ),
        bounds=Rect(0.0, 0.0, 220.0, 260.0),
        key="sidebar",
    )

    assert sidebar.expanded is True
    snapshot = sidebar.accessibility_snapshot(focused=sidebar)
    assert snapshot.role is AccessibilityRole.LIST
    assert snapshot.focused is True
    assert snapshot.row_count == 3
    assert [child.role for child in snapshot.children] == [
        AccessibilityRole.LIST_ITEM,
        AccessibilityRole.LIST_ITEM,
        AccessibilityRole.LIST_ITEM,
    ]
    assert snapshot.children[0].selected is True
    assert snapshot.children[1].enabled is False
    assert snapshot.children[2].selected is False


@pytest.mark.parametrize("control", [NavigationRail, Sidebar])
def test_short_rail_reveals_selection_and_hits_the_scrolled_row(control):
    items = [NavigationItem(i, f"Page {i}", disabled=i == 3) for i in range(6)]
    rail = control(items, bounds=Rect(20, 24, 180, 85), item_height=40, selected_key=4)
    window = Window()
    mount(window, rail)
    window.focus_component(rail)
    handle = NativeWindowHandle(1)

    def send(kind, **kwargs):
        window._apply_platform_event(PlatformEvent(kind, handle, **kwargs))

    assert rail.item_bounds(4).bottom == rail.bounds.bottom
    send(PlatformEventKind.KEY_DOWN, key_code=0x26)
    assert rail.selected_key == 2 and rail.item_bounds(2).y == rail.bounds.y
    send(PlatformEventKind.KEY_DOWN, key_code=0x23)
    assert rail.selected_key == 5 and rail.item_bounds(5).bottom == rail.bounds.bottom
    send(PlatformEventKind.POINTER_SCROLL, delta_y=-80, x=45, y=38)
    assert rail.selected_key == 5
    send(PlatformEventKind.POINTER_DOWN, button=PointerButton.LEFT, x=45, y=50)
    assert rail.selected_key == 2
    assert rail.accessibility_snapshot().children[2].selected

    rail.set_items(list(reversed(items)))
    assert rail.selected_key == 2 and rail.selected_index == 3
    rail.bounds = Rect(20, 24, 180, 48)
    selected = rail.item_bounds(3)
    assert rail.bounds.y <= selected.y and selected.bottom <= rail.bounds.bottom
    rail.bounds = Rect(20, 24, 180, 240)
    assert rail.item_bounds(0) == Rect(20, 24, 180, 40)
    assert all("scrollbar" not in node.key for node in rail.build_scene_node().walk())


def test_sidebar_drag_uses_final_thumb_position_without_switching_pages():
    sidebar = Sidebar([NavigationItem(i, f"Page {i}") for i in range(8)],
                      bounds=Rect(20, 24, 180, 100), item_height=40)
    window = Window()
    mount(window, sidebar)
    thumb = next(node.bounds for node in window.scene.walk()
                 if node.key.endswith("scrollbar:thumb"))
    handle = NativeWindowHandle(1)
    window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_DOWN, handle,
                                              x=thumb.x + 2, y=thumb.y + 2,
                                              button=PointerButton.LEFT))
    assert window.pointer_capture_component is sidebar
    window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_UP, handle,
                                              x=220, y=180, button=PointerButton.LEFT))
    assert window.pointer_capture_component is None
    assert sidebar.item_bounds(7).bottom == sidebar.bounds.bottom and sidebar.selected_key == 0
    window._apply_platform_event(PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=0x24))
    assert sidebar.item_bounds(0).y == sidebar.bounds.y


def test_reselecting_a_row_taller_than_the_sidebar_keeps_its_label_centered():
    rail = NavigationRail([NavigationItem(i, f"Page {i}") for i in range(3)],
                          bounds=Rect(8, 12, 96, 20), item_height=48)
    for _ in range(2):
        rail.select_key(1)
        row = rail.item_bounds(1)
        assert row.y + row.height / 2 == rail.bounds.y + rail.bounds.height / 2
