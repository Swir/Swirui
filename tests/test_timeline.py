from __future__ import annotations

from dataclasses import replace

import pytest

from swirui import (
    FUTURE_DARK,
    FUTURE_LIGHT,
    Component,
    ScrollView,
    Timeline,
    TimelineItem,
    TimelineOrientation,
    Window,
    mount,
)
from swirui.core import AccessibilityRole
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Rect


def _items() -> tuple[TimelineItem, ...]:
    return (
        TimelineItem("plan", "Plan", "09:00", "Define the retained widget contract."),
        TimelineItem("build", "Build", "10:30", "Compile the GPU-backed scene.", disabled=True),
        TimelineItem("verify", "Verify", "12:00", "Run native qualification."),
    )


def test_timeline_preserves_selection_by_stable_key_and_skips_disabled() -> None:
    timeline = Timeline(
        _items(),
        bounds=Rect(0.0, 0.0, 520.0, 240.0),
        key="timeline",
        selected_key="verify",
    )

    timeline.set_items(
        (
            TimelineItem("verify", "Verify", "12:15", "Run exact-head qualification."),
            TimelineItem("plan", "Plan", "09:15"),
            TimelineItem("ship", "Ship", "14:00"),
        )
    )

    assert timeline.selected_index == 0
    assert timeline.selected_item is not None
    assert timeline.selected_item.key == "verify"
    assert timeline.selected_item.timestamp == "12:15"
    assert timeline.accessible_value_text == "Verify, 12:15, item 1 of 3"

    timeline.select_key("ship")
    assert timeline.selected_item is not None
    assert timeline.selected_item.key == "ship"


def test_timeline_activation_scene_and_accessibility_contract() -> None:
    timeline = Timeline(
        _items(),
        bounds=Rect(8.0, 10.0, 560.0, 234.0),
        key="history",
    )
    activated: list[object] = []
    timeline.on("item_activated", lambda event: activated.append(event.data["key"]))

    timeline.activate_selected()
    assert activated == ["plan"]

    scene = timeline.build_scene_node()
    keys = {node.key for node in scene.walk()}
    texts = [node.text for node in scene.walk() if node.kind.value == "text"]
    assert "history:axis" in keys
    assert "history:item:0:marker" in keys
    assert "history:item:2:title" in keys
    assert "Plan" in texts
    assert "12:00" in texts

    snapshot = timeline.accessibility_snapshot(focused=timeline)
    assert snapshot.role is AccessibilityRole.LIST
    assert snapshot.focused is True
    assert snapshot.row_count == 3
    assert snapshot.children[0].role is AccessibilityRole.LIST_ITEM
    assert snapshot.children[0].selected is True
    assert snapshot.children[0].value_text == "09:00"
    assert snapshot.children[1].enabled is False
    assert snapshot.children[2].description == "12:00. Run native qualification."


@pytest.mark.parametrize(("height", "show_time", "show_description"), [
    (8, False, False), (36, True, False), (48, True, False), (64, True, True), (78, True, True),
])
def test_dense_vertical_timeline_keeps_labels_in_their_own_row(height, show_time, show_description):
    timeline = Timeline(_items(), bounds=Rect(10, 20, 300, 240), item_extent=height)
    nodes = list(timeline.build_scene_node().walk())
    for index, item in enumerate(timeline.items):
        labels = {n.key.rsplit(":", 1)[-1]: n for n in nodes
                  if n.text and n.key.startswith(f"{timeline.key}:item:{index}:")}
        assert labels["title"].text == item.title
        assert ("time" in labels) == show_time
        assert ("description" in labels) == show_description
        cell = timeline.item_bounds(index)
        for name, node in labels.items():
            assert node.bounds.intersection(cell) == node.bounds
            assert all(node.bounds.intersection(other.bounds) is None
                       for key, other in labels.items() if key != name)
    assert timeline.accessibility_snapshot().children[0].description.endswith(
        "Define the retained widget contract."
    )


def test_dense_timeline_gives_the_title_space_when_the_timestamp_will_not_fit():
    window = Window()
    wide = Rect(0, 0, 300, 120)
    timeline = Timeline(_items(), key="history", bounds=wide, item_extent=32)
    mount(window, timeline)
    window.focus_component(timeline)
    timeline.select_key("verify")
    timeline.bounds = Rect(0, 0, 90, 120)
    keys = {n.key for n in window.scene.walk()}
    assert "history:item:0:title" in keys and "history:item:0:time" not in keys
    assert timeline.accessibility_snapshot().children[0].value_text == "09:00"
    timeline.bounds = wide
    assert any(n.key == "history:item:0:time" for n in window.scene.walk())
    assert window.focused_component is timeline and timeline.selected_key == "verify"


def test_horizontal_timeline_uses_orientation_specific_geometry() -> None:
    timeline = Timeline(
        _items(),
        bounds=Rect(20.0, 30.0, 360.0, 120.0),
        key="horizontal-history",
        orientation=TimelineOrientation.HORIZONTAL,
        item_extent=120.0,
    )

    second = timeline.item_bounds(1)
    assert second == Rect(140.0, 30.0, 120.0, 120.0)

    scene = timeline.build_scene_node()
    axis = next(node for node in scene.walk() if node.key == "horizontal-history:axis")
    assert axis.bounds.width > axis.bounds.height
    assert any(node.key == "horizontal-history:item:1:marker" for node in scene.walk())


@pytest.mark.parametrize("orientation", list(TimelineOrientation))
def test_connector_is_visible_between_markers_and_stops_at_the_endpoints(orientation):
    vertical = orientation is TimelineOrientation.VERTICAL
    bounds = Rect(10, 20, 300, 300)
    timeline = Timeline(_items(), key="history", bounds=bounds, orientation=orientation,
                        line_thickness=4, item_extent=72)
    nodes = list(timeline.build_scene_node().walk())
    keys = [node.key for node in nodes]
    axis = keys.index("history:axis")
    assert max(keys.index(f"history:item:{i}") for i in range(3)) < axis
    assert axis < min(keys.index(f"history:item:{i}:marker") for i in range(3))
    assert nodes[axis].bounds == (Rect(36, 56, 4, 144) if vertical else Rect(46, 48, 144, 4))

    timeline.bounds = Rect(10, 20, 90, 90)
    timeline.select_key("verify")
    line = next(node for node in timeline.build_scene_node().walk() if node.key == "history:axis")
    assert line.bounds == (Rect(36, 20, 4, 54) if vertical else Rect(10, 48, 54, 4))
    timeline.set_items((_items()[0],))
    assert all(node.key != "history:axis" for node in timeline.build_scene_node().walk())


@pytest.mark.parametrize("orientation", list(TimelineOrientation))
def test_compact_timeline_draws_and_picks_visible_items_after_resize(orientation):
    items = tuple(TimelineItem(i, f"Event {i}", f"10:0{i}") for i in range(6))
    timeline = Timeline(items, bounds=Rect(12, 20, 460, 460), orientation=orientation,
                        item_extent=72, selected_key=5)
    window = Window()
    mount(window, timeline)
    vertical = orientation is TimelineOrientation.VERTICAL
    frame = Rect(12, 20, 310, 170) if vertical else Rect(12, 20, 170, 130)
    timeline.bounds = frame

    cell = timeline.item_bounds(5)
    assert frame.intersection(cell) == cell
    assert [n.text for n in window.scene.walk() if n.key.endswith(":title")] == [
        "Event 3", "Event 4", "Event 5",
    ]
    # The first visible item has only its trailing 26 DIPs in view.
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.POINTER_DOWN, NativeWindowHandle(1), button=PointerButton.LEFT,
        x=frame.x + 10, y=frame.y + 10,
    ))
    assert timeline.selected_key == 3
    cell = timeline.item_bounds(3)
    assert frame.intersection(cell) == cell
    assert (cell.x, cell.y) == (frame.x, frame.y)

    timeline.set_items((items[5], items[3]))
    assert timeline.selected_key == 3 and timeline.selected_index == 1
    first = timeline.item_bounds(0)
    assert (first.x, first.y) == (frame.x, frame.y)


@pytest.mark.parametrize("orientation", list(TimelineOrientation))
def test_wheel_browses_without_selecting_and_keyboard_reveals_selected_event(orientation):
    window = Window()
    items = tuple(TimelineItem(i, f"Event {i}", f"12:0{i}") for i in range(5))
    frame = Rect(8, 12, 128, 128)
    timeline = Timeline(items, bounds=frame, item_extent=64, orientation=orientation)
    mount(window, timeline)
    changes = []
    timeline.on("selection_changed", changes.append)
    horizontal = orientation is TimelineOrientation.HORIZONTAL
    handle = NativeWindowHandle(1)

    def wheel(delta):
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.POINTER_SCROLL, handle, x=30, y=30, delta_y=delta, shift=horizontal,
        ))

    wheel(12.5)
    first = timeline.item_bounds(0)
    assert (frame.x - first.x if horizontal else frame.y - first.y) == 12.5
    wheel(250)
    last = timeline.item_bounds(4)
    assert frame.intersection(last) == last
    assert timeline.selected_key == 0 and changes == [] and window.focused_component is None
    timeline.set_items((*items, TimelineItem(5, "Later event", "13:00")))
    assert timeline.item_bounds(4) == last
    timeline.set_items(items)

    window.focus_component(timeline)
    window._apply_platform_event(PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=0x24))
    assert frame.intersection(timeline.item_bounds(0)) == timeline.item_bounds(0)
    assert changes == []
    wheel(250)
    activated = []
    timeline.on("item_activated", lambda event: activated.append(event.data["key"]))
    window._apply_platform_event(PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=0x0D))
    assert activated == [0]
    first = timeline.item_bounds(0)
    assert frame.intersection(first) == first
    wheel(250)
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.POINTER_DOWN, handle, x=28, y=32, button=PointerButton.LEFT,
    ))
    assert timeline.selected_key == 3 and len(changes) == 1


def test_timeline_passes_unused_wheel_motion_to_the_parent():
    window = Window()
    outer = ScrollView(bounds=Rect(0, 0, 220, 150), content_width=260, content_height=320)
    timeline = Timeline(_items(), bounds=Rect(10, 10, 160, 90), item_extent=50)
    outer.add(timeline)
    mount(window, outer)
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.POINTER_SCROLL, NativeWindowHandle(1), x=40, y=40,
        delta_x=7.5, delta_y=82.25,
    ))
    assert timeline.item_bounds(2).bottom == timeline.bounds.bottom
    assert (outer.scroll_x, outer.scroll_y) == (7.5, 22.25)
    assert timeline.selected_key == "plan"


@pytest.mark.parametrize("orientation", list(TimelineOrientation))
def test_live_refresh_keeps_manually_browsed_events_in_place(orientation):
    window = Window()
    items = tuple(TimelineItem(i, str(i), "12:00") for i in range(8))
    timeline = Timeline(items, bounds=Rect(12, 12, 128, 128), item_extent=64,
                        orientation=orientation)
    mount(window, timeline)
    window.focus_component(timeline)
    handle = NativeWindowHandle(1)
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.POINTER_SCROLL, handle, x=45, y=48, delta_y=145.5,
        shift=orientation is TimelineOrientation.HORIZONTAL,
    ))
    first, second = timeline.item_bounds(2), timeline.item_bounds(3)
    assert timeline.bounds.intersection(first) != first
    earlier = TimelineItem(-1, "Earlier", "09:00")
    timeline.set_items((earlier, *items))
    assert timeline.item_bounds(3) == first
    assert timeline.item_bounds(4) == second
    assert timeline.selected_key == 0 and window.focused_component is timeline

    # Both the offscreen selection and the partly visible leading event expire.
    timeline.set_items((earlier, items[1], *items[3:]))
    assert timeline.selected_key == -1
    assert timeline.item_bounds(2) == second
    assert window.focused_component is timeline
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.POINTER_DOWN, handle, button=PointerButton.LEFT,
        x=second.x + 20, y=second.y + 20,
    ))
    assert timeline.selected_key == 3


def test_refresh_clamps_to_shorter_history_and_preserves_a_none_item_key():
    window = Window()
    items = tuple(TimelineItem(i, str(i), "12:00") for i in (0, None, 2, 3, 4, 5, 6))
    timeline = Timeline(items, bounds=Rect(0, 0, 200, 120), item_extent=60)
    mount(window, timeline)
    timeline.select_index(1)
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.POINTER_SCROLL, NativeWindowHandle(1), x=20, y=20, delta_y=175.5,
    ))
    timeline.set_items(items[:3])
    assert timeline.selected_item == items[1]
    assert timeline.item_bounds(2).bottom == timeline.bounds.bottom
    timeline.set_items(())
    assert timeline.selected_item is None
    timeline.set_items(items)
    assert timeline.selected_item == items[0] and timeline.item_bounds(0).y == 0


@pytest.mark.parametrize("orientation", list(TimelineOrientation))
def test_page_keys_move_by_visible_items_and_keep_the_parent_in_place(orientation):
    window = Window()
    outer = ScrollView(bounds=Rect(0, 0, 350, 320), content_height=700)
    vertical = orientation is TimelineOrientation.VERTICAL
    frame = Rect(8, 12, 280, 150) if vertical else Rect(8, 12, 150, 280)
    items = tuple(TimelineItem(i, str(i), "12:00", disabled=i in (0, 3, 7, 8)) for i in range(9))
    timeline = Timeline(items, bounds=frame, item_extent=64, orientation=orientation)
    outer.add(timeline)
    mount(window, outer)
    window.focus_component(timeline)
    selected = []
    timeline.on("selection_changed", lambda event: selected.append(event.data["key"]))

    def press(key, **modifiers):
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=key, **modifiers,
        ))
        return timeline.selected_key

    assert press(0x22, ctrl=True) == 1
    assert press(0x22) == 4  # Two slots forward, then skip disabled item 3.
    assert press(0x22) == 6
    assert press(0x22) == 6
    cell = timeline.item_bounds(6)
    assert frame.intersection(cell) == cell
    assert press(0x21) == 4
    assert press(0x21) == 2
    assert press(0x21) == 1
    assert press(0x21) == 1
    timeline.bounds = Rect(8, 12, 880, 880)
    assert press(0x22) == 6  # A page past the end lands on the last enabled item.
    timeline.bounds = Rect(8, 12, 30, 30)
    assert press(0x21) == 5
    assert selected == [4, 6, 4, 2, 1, 6, 5]
    assert window.focused_component is timeline and outer.scroll_y == 0


@pytest.mark.parametrize("orientation", list(TimelineOrientation))
def test_timeline_inherits_live_theme_without_moving_selection_or_focus(orientation):
    window = Window()
    timeline = Timeline(_items(), key="history", bounds=Rect(8, 10, 120, 120),
                        selected_key="verify", orientation=orientation)
    root = Component().add(timeline)
    mount(window, root)
    window.focus_component(timeline)

    def nodes():
        return {n.key: n for n in window.scene.walk()}

    def styles():
        return [(n.key, n.fill, n.corner_radius, n.font_family) for n in nodes().values()]

    original = styles()
    position = timeline.item_bounds(2)
    theme = replace(FUTURE_LIGHT.with_accent("#087967"), font_family="Arial", control_radius=7)
    root.theme = theme
    scene = nodes()
    assert scene["history"].fill == theme.surface_color("surface")
    assert scene["history:item:2"].fill == theme.surface_color("selection")
    assert scene["history:item:2"].corner_radius.top_left == 7
    assert scene["history:item:2:marker"].fill == theme.surface_color("accent")
    assert scene["history:item:2:title"].fill == theme.text_color("text")
    assert scene["history:item:2:time"].fill == theme.text_color("text")
    assert scene["history:item:2:title"].font_family == "Arial"
    assert scene["history:item:1:title"].fill == theme.text_color("disabled_text")
    assert scene["history:item:1:marker"].fill == theme.surface_color("disabled_text")
    assert scene["history:theme-focus:0"].fill == theme.surface_color("focus")
    assert timeline.item_bounds(2) == position
    assert timeline.selected_key == "verify" and window.focused_component is timeline

    timeline.theme = FUTURE_DARK
    root.theme = None
    assert nodes()["history:item:2"].fill == FUTURE_DARK.surface_color("selection")
    timeline.theme = None
    assert styles() == original


def test_timeline_explicit_font_survives_a_local_theme_switch():
    timeline = Timeline(_items(), bounds=Rect(0, 0, 300, 240), theme=FUTURE_LIGHT,
                        font_family="Consolas")
    timeline.theme = FUTURE_DARK
    assert {n.font_family for n in timeline.build_scene_node().walk() if n.text} == {"Consolas"}


def test_timeline_validates_identity_and_selection_contract() -> None:
    with pytest.raises(ValueError, match="Duplicate timeline key"):
        Timeline(
            (
                TimelineItem("same", "A", "09:00"),
                TimelineItem("same", "B", "10:00"),
            ),
            bounds=Rect(0.0, 0.0, 320.0, 160.0),
        )

    with pytest.raises(ValueError, match="title must not be empty"):
        TimelineItem("bad", " ", "09:00")

    with pytest.raises(ValueError, match="disabled timeline item"):
        Timeline(
            _items(),
            bounds=Rect(0.0, 0.0, 320.0, 160.0),
            selected_key="build",
        )

    timeline = Timeline(
        _items(),
        bounds=Rect(0.0, 0.0, 320.0, 160.0),
    )
    with pytest.raises(KeyError, match="Unknown timeline key"):
        timeline.select_key("missing")


def test_select_key_looks_up_equal_keys_without_scanning_the_history():
    comparisons = 0

    class EventKey(int):
        __hash__ = int.__hash__

        def __eq__(self, other):
            nonlocal comparisons
            comparisons += 1
            return super().__eq__(other)

    items = tuple(TimelineItem(EventKey(i), str(i), "12:00") for i in range(256))
    timeline = Timeline(items, bounds=Rect(12, 12, 300, 120))
    comparisons = 0
    timeline.select_key(EventKey(255))
    assert timeline.selected_index == 255
    assert comparisons < 5

    timeline.set_items(tuple(reversed(items[1:])))
    with pytest.raises(ValueError, match="Duplicate timeline key"):
        timeline.set_items((items[0], items[1], items[0]))
    with pytest.raises(KeyError):
        timeline.select_key(EventKey(0))
    comparisons = 0
    timeline.select_key(EventKey(1))
    assert timeline.selected_index == 254
    assert comparisons < 5
