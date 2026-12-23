from __future__ import annotations

from datetime import date, time

import pytest

from swirui import Calendar, DatePicker, TimePicker, Window, mount
from swirui.core import AccessibilityRole
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind
from swirui.rendering import Rect
from swirui.widgets.measurement import measure_line_width


def test_calendar_visible_grid_selection_and_month_navigation() -> None:
    calendar = Calendar(
        bounds=Rect(0.0, 0.0, 420.0, 360.0),
        selected_date=date(2026, 9, 21),
        displayed_month=date(2026, 9, 1),
        key="calendar",
    )

    visible = calendar.visible_dates()
    assert len(visible) == 42
    assert visible[0] == date(2026, 8, 31)
    assert calendar.date_at_cell(0, 0) == date(2026, 8, 31)
    assert calendar.cell_bounds(5, 6).right == pytest.approx(420.0)

    changes: list[date] = []
    calendar.on("date_changed", lambda event: changes.append(event.data["value"]))
    calendar.set_selected_date(date(2026, 10, 2))
    assert calendar.selected_date == date(2026, 10, 2)
    assert calendar.displayed_month == date(2026, 10, 1)
    assert changes == [date(2026, 10, 2)]

    calendar.previous_month()
    assert calendar.displayed_month == date(2026, 9, 1)
    calendar.next_month()
    assert calendar.displayed_month == date(2026, 10, 1)


def test_calendar_scene_and_accessibility_contract() -> None:
    calendar = Calendar(
        bounds=Rect(12.0, 20.0, 490.0, 380.0),
        selected_date=date(2026, 9, 21),
        min_date=date(2026, 9, 10),
        max_date=date(2026, 10, 15),
        key="schedule",
    )

    scene = calendar.build_scene_node()
    keys = {node.key for node in scene.walk()}
    texts = [node.text for node in scene.walk() if node.kind.value == "text"]
    assert "schedule:month-title" in keys
    assert "schedule:cell:21:label" in keys
    assert "September 2026" in texts
    assert "21" in texts

    snapshot = calendar.accessibility_snapshot(focused=calendar)
    assert snapshot.role is AccessibilityRole.TABLE
    assert snapshot.focused is True
    assert snapshot.row_count == 6
    assert snapshot.column_count == 7
    assert len(snapshot.children) == 42
    selected = next(child for child in snapshot.children if child.selected)
    assert selected.value_text == "2026-09-21"
    assert selected.role is AccessibilityRole.CELL
    disabled = next(child for child in snapshot.children if child.value_text == "2026-09-01")
    assert disabled.enabled is False


def test_calendar_range_validation_and_clamping() -> None:
    with pytest.raises(ValueError, match="min_date"):
        Calendar(
            bounds=Rect(0.0, 0.0, 420.0, 360.0),
            min_date=date(2026, 10, 1),
            max_date=date(2026, 9, 1),
        )

    calendar = Calendar(
        bounds=Rect(0.0, 0.0, 420.0, 360.0),
        selected_date=date(2026, 9, 1),
        min_date=date(2026, 9, 10),
        max_date=date(2026, 9, 30),
    )
    assert calendar.selected_date == date(2026, 9, 10)
    with pytest.raises(ValueError, match="outside"):
        calendar.set_selected_date(date(2026, 10, 1))
    with pytest.raises(IndexError, match="cell"):
        calendar.date_at_cell(6, 0)


@pytest.mark.parametrize(("width", "month", "year"), [
    (336, "September 2026", None),
    (168, "Sep 2026", None),
    (100, "Sep", "2026"),
])
def test_calendar_keeps_the_year_between_month_navigation_buttons(width, month, year):
    calendar = Calendar(
        bounds=Rect(11, 17, width, 246), selected_date=date(2026, 9, 21), key="date",
    )
    nodes = {node.key: node for node in calendar.build_scene_node().walk()}
    title = nodes["date:month-title"]
    assert title.text == month
    labels = [title]
    if year is None:
        assert "date:month-year" not in nodes
    else:
        year_label = nodes["date:month-year"]
        assert year_label.text == year and title.bounds.bottom <= year_label.bounds.y
        labels.append(year_label)
    for label in labels:
        assert nodes["date:prev"].bounds.right <= label.bounds.x
        assert label.bounds.right <= nodes["date:next"].bounds.x
        assert label.bounds.x + label.bounds.width / 2 == pytest.approx(11 + width / 2)
        assert measure_line_width(label.text, label.font_size, label.font_family, 1, None) <= (
            label.bounds.width
        )


@pytest.mark.parametrize("width", [196, 392])
def test_calendar_centers_grid_labels_in_their_own_columns(width: int) -> None:
    calendar = Calendar(
        bounds=Rect(13, 17, width, 246), selected_date=date(2026, 10, 28),
        first_weekday=6, key="month",
    )
    nodes = {node.key: node for node in calendar.build_scene_node().walk()}
    for index, day in enumerate(calendar.visible_dates()):
        row, column = divmod(index, 7)
        cell = calendar.cell_bounds(row, column)
        label = nodes[f"month:cell:{index}:label"]
        assert label.text == str(day.day)
        assert label.bounds.x + label.bounds.width / 2 == pytest.approx(cell.x + cell.width / 2)
        assert label.bounds.y + label.bounds.height / 2 == pytest.approx(cell.y + cell.height / 2)
        assert cell.x <= label.bounds.x and label.bounds.right <= cell.right
    for column, weekday in enumerate(("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat")):
        label = nodes[f"month:weekday:{column}"]
        cell = calendar.cell_bounds(0, column)
        assert label.text == weekday
        assert label.bounds.x + label.bounds.width / 2 == pytest.approx(cell.x + cell.width / 2)
        assert label.bounds.bottom <= cell.y


def test_date_picker_adjustment_scene_and_accessibility() -> None:
    picker = DatePicker(
        bounds=Rect(0.0, 0.0, 300.0, 62.0),
        value=date(2024, 2, 29),
        min_date=date(2020, 1, 1),
        max_date=date(2030, 12, 31),
        key="date-picker",
    )
    assert picker.active_segment == "day"
    picker.adjust_active(1)
    assert picker.value == date(2024, 3, 1)

    scene = picker.build_scene_node()
    texts = [node.text for node in scene.walk() if node.kind.value == "text"]
    assert "2024" in texts
    assert "03" in texts
    assert "01" in texts

    snapshot = picker.accessibility_snapshot(focused=picker)
    assert snapshot.role is AccessibilityRole.GROUP
    assert snapshot.value_text == "2024-03-01"
    assert snapshot.children[2].selected is True
    assert snapshot.children[2].name == "Day"


def test_time_picker_steps_wraps_and_accessibility() -> None:
    picker = TimePicker(
        bounds=Rect(0.0, 0.0, 260.0, 62.0),
        value=time(23, 55, 58),
        minute_step=5,
        show_seconds=True,
        second_step=2,
        key="time-picker",
    )
    assert picker.value == time(23, 55, 58)
    assert picker.active_segment == "minute"
    picker.adjust_active(1)
    assert picker.value == time(0, 0, 58)

    scene = picker.build_scene_node()
    texts = [node.text for node in scene.walk() if node.kind.value == "text"]
    assert "00" in texts
    assert "58" in texts

    snapshot = picker.accessibility_snapshot(focused=picker)
    assert snapshot.role is AccessibilityRole.GROUP
    assert snapshot.value_text == "00:00:58"
    assert snapshot.column_count == 3
    assert snapshot.children[1].selected is True


@pytest.mark.parametrize(("control", "kwargs"), [
    (DatePicker, {"value": date(2026, 10, 16)}),
    (TimePicker, {"value": time(10, 30, 58), "show_seconds": True}),
    (TimePicker, {"value": time(10, 30)}),
])
def test_segment_text_fits_a_compact_row_after_resize(control, kwargs):
    picker = control(bounds=Rect(12, 8, 360, 64), **kwargs)
    original = picker.accessibility_snapshot()
    count = len(original.children)
    for width, height in ((360, 32), (count * 41, 28), (360, 64)):
        picker.bounds = Rect(12, 8, width, height)
        nodes = {node.key: node for node in picker.build_scene_node().walk()}
        for i, segment in enumerate(original.children):
            value = nodes[f"{picker.key}:segment:{i}:value"]
            label = nodes.get(f"{picker.key}:segment:{i}:label")
            assert value.text == segment.value_text
            assert value.bounds.y >= picker.bounds.y and value.bounds.bottom <= picker.bounds.bottom
            assert picker.bounds.x + i * width / count <= value.bounds.x
            assert value.bounds.right <= picker.bounds.x + (i + 1) * width / count
            if height == 64:
                assert label.bounds.bottom <= value.bounds.y
            elif width == 360:
                assert label.text == segment.name.upper()
                assert label.bounds.x >= value.bounds.right
                assert label.bounds.y < value.bounds.bottom
            else:
                assert label is None
        assert picker.accessibility_snapshot() == original


@pytest.mark.parametrize(("minute_step", "second_step", "start", "following"), [
    (5, 2, time(10, 30, 58), time(10, 35)),
    (15, 15, time(10, 45, 45), time(11, 0)),
    (30, 30, time(23, 30, 30), time(0, 0)),
    (1, 1, time(23, 59, 59), time(0, 0)),
])
def test_seconds_reach_the_next_allowed_minute_and_step_back(
    minute_step, second_step, start, following,
):
    picker = TimePicker(bounds=Rect(0, 0, 260, 62), value=start, show_seconds=True,
                        minute_step=minute_step, second_step=second_step)
    window = Window()
    mount(window, picker)
    window.focus_component(picker)
    changes = []
    picker.on("time_changed", lambda e: changes.append((e.data["previous"], e.data["value"])))

    def press(key):
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=key,
        ))

    press(0x27)  # Right selects seconds.
    press(0x26)
    assert picker.value == following
    snapshot = picker.accessibility_snapshot(focused=picker)
    assert snapshot.value_text == following.isoformat() and snapshot.children[2].active
    press(0x28)
    assert picker.value == start
    assert changes == [(start, following), (following, start)]


def test_time_picker_validates_steps() -> None:
    with pytest.raises(ValueError, match="minute_step"):
        TimePicker(bounds=Rect(0.0, 0.0, 240.0, 60.0), minute_step=7)
    with pytest.raises(ValueError, match="second_step"):
        TimePicker(
            bounds=Rect(0.0, 0.0, 240.0, 60.0),
            show_seconds=True,
            second_step=11,
        )
