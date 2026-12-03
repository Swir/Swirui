from __future__ import annotations

from collections.abc import Callable, Mapping

import pytest

from swirui import DataGrid, DataGridColumn
from swirui.core import Event
from swirui.rendering import Rect

RowFilter = Callable[[Mapping[str, object]], bool]


def _grid(*, row_filter: RowFilter | None = None) -> DataGrid:
    def parser(text: str, old_value: object) -> object:
        return int(text) if isinstance(old_value, int) else text

    return DataGrid(
        (
            DataGridColumn("id", "ID", width=72.0),
            DataGridColumn("name", "Name", width=160.0),
            DataGridColumn("qty", "Quantity", width=110.0),
        ),
        (
            {"id": 1, "name": "Alpha", "qty": 2},
            {"id": 2, "name": "Beta", "qty": 4},
            {"id": 3, "name": "Gamma", "qty": 8},
            {"id": 4, "name": "Delta", "qty": 16},
        ),
        bounds=Rect(0.0, 0.0, 260.0, 116.0),
        key="orders",
        selection_mode="multiple",
        editable_columns=("name", "qty"),
        cell_edit_parser=parser,
        row_filter=row_filter,
    )


def _qty_at_least(minimum: int) -> RowFilter:
    def predicate(row: Mapping[str, object]) -> bool:
        value = row.get("qty")
        return isinstance(value, int) and value >= minimum

    return predicate


def test_initial_filter_composes_with_sort_and_preserves_source_rows() -> None:
    grid = _grid(row_filter=_qty_at_least(4))

    assert grid.is_filtered is True
    assert grid.source_row_count == 4
    assert [row["name"] for row in grid.rows] == ["Beta", "Gamma", "Delta"]

    grid.sort_by("name", descending=True)
    assert [row["name"] for row in grid.rows] == ["Gamma", "Delta", "Beta"]

    grid.clear_filter()
    assert grid.is_filtered is False
    assert grid.source_row_count == 4
    assert [row["name"] for row in grid.rows] == ["Gamma", "Delta", "Beta", "Alpha"]


def test_filter_change_preserves_only_selection_that_remains_visible() -> None:
    grid = _grid()
    events: list[Event] = []
    grid.on("filter_changed", events.append)
    grid.select_rows((1, 2), primary_index=2, ensure_visible=False)

    predicate = _qty_at_least(8)
    grid.set_filter(predicate)

    assert grid.row_filter is predicate
    assert [row["id"] for row in grid.selected_rows] == [3]
    assert grid.selected_index == 0
    assert grid.selected_row is not None
    assert grid.selected_row["id"] == 3
    assert events[-1].data == {
        "active": True,
        "visible_count": 2,
        "source_count": 4,
    }


def test_row_replacement_reapplies_active_filter() -> None:
    grid = _grid(row_filter=_qty_at_least(10))
    grid.set_rows(
        (
            {"id": 10, "name": "Low", "qty": 1},
            {"id": 11, "name": "High", "qty": 10},
            {"id": 12, "name": "Higher", "qty": 20},
        )
    )

    assert grid.source_row_count == 3
    assert [row["id"] for row in grid.rows] == [11, 12]
    assert grid.accessible_value_text == "0 rows selected of 2"


def test_edit_commit_can_remove_row_from_filtered_view_and_repairs_selection() -> None:
    grid = _grid(row_filter=_qty_at_least(4))
    grid.activate_cell(0, "qty", ensure_visible=False)
    grid.begin_edit()
    grid.set_edit_text("1")
    grid.commit_edit()

    assert [row["id"] for row in grid.rows] == [3, 4]
    assert grid.selected_indices == ()
    assert grid.selected_index is None
    assert grid.is_editing is False
    assert grid.source_row_count == 4


def test_changing_filter_cancels_stale_edit_buffer() -> None:
    grid = _grid()
    cancelled: list[Event] = []
    grid.on("cell_edit_cancelled", cancelled.append)
    grid.begin_edit(1, "name", ensure_visible=False)
    grid.set_edit_text("Temporary")

    grid.set_filter(_qty_at_least(8))

    assert grid.is_editing is False
    assert cancelled[-1].data["reason"] == "filter_changed"
    assert [row["id"] for row in grid.rows] == [3, 4]


def test_commit_that_filters_out_primary_preserves_other_rows_and_range_anchor() -> None:
    grid = _grid(row_filter=_qty_at_least(4))
    grid.sort_by("qty", descending=True)
    grid.select_row(2).select_row(0, extend=True)
    commits: list[Event] = []
    grid.on("cell_edit_committed", commits.append)
    grid.begin_edit(1, "qty").set_edit_text("1").commit_edit()
    assert [row["id"] for row in grid.selected_rows] == [4, 2]
    assert grid.selected_index == 0
    assert commits[0].data["row_index"] is None and commits[0].data["source_index"] == 2
    grid.select_row(1, extend=True)
    assert [row["id"] for row in grid.selected_rows] == [2]


def test_filter_does_not_transfer_selection_to_an_equal_visible_row() -> None:
    grid = DataGrid(
        (DataGridColumn("value", "Value"),),
        ({"value": True}, {"value": 1}, {"value": 2}),
        bounds=Rect(0, 0, 240, 120),
        selection_mode="multiple",
    )
    grid.select_rows((0, 2), primary_index=0)
    grid.set_filter(lambda row: type(row["value"]) is int)
    assert grid.selected_indices == (1,)
    assert grid.selected_row is not None and grid.selected_row["value"] == 2
    assert grid.accessible_value_text == "1 row selected of 2"


def test_failed_view_change_keeps_sort_filter_and_selection_available_for_retry() -> None:
    grid = _grid()
    grid.select_rows((0, 2), primary_index=2)
    reject = True

    def predicate(row: Mapping[str, object]) -> bool:
        if reject:
            raise ValueError("Invalid filter input")
        return row["id"] != 2

    with pytest.raises(ValueError, match="Invalid filter input"):
        grid.set_filter(predicate)
    assert grid.row_filter is None and grid.selected_indices == (0, 2)
    reject = False
    grid.set_filter(predicate)
    expected_view = grid.rows
    reject = True
    with pytest.raises(ValueError, match="Invalid filter input"):
        grid.sort_by("qty", descending=True)
    assert grid.sort_column_key is None and not grid.sort_descending
    assert grid.rows is expected_view and grid.selected_indices == (0, 1)
    reject = False
    grid.sort_by("qty", descending=True)
    assert [row["id"] for row in grid.selected_rows] == [3, 1]
