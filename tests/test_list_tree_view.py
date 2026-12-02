from __future__ import annotations

import pytest

from swirui import ListItem, ListView, TreeNode, TreeView, Window, mount
from swirui.core import AccessibilityRole
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind
from swirui.rendering import Rect


def _items(count: int) -> tuple[ListItem, ...]:
    return tuple(
        ListItem(index, f"Item {index}", secondary=f"meta-{index}")
        for index in range(count)
    )


def test_list_view_preserves_multi_selection_by_stable_key() -> None:
    view = ListView(
        _items(4),
        bounds=Rect(0.0, 0.0, 260.0, 120.0),
        selection_mode="multiple",
    )
    view.select_indices((0, 2), primary_index=2, ensure_visible=False)

    view.set_items(
        (
            ListItem(2, "Item 2 updated"),
            ListItem(0, "Item 0 updated"),
            ListItem(4, "Item 4"),
        )
    )

    assert [item.key for item in view.selected_items] == [2, 0]
    assert view.selected_index == 0
    assert view.selected_item is not None
    assert view.selected_item.key == 2
    assert view.accessible_value_text == "2 items selected of 3"


def test_list_view_virtualizes_large_collection_and_accessibility() -> None:
    view = ListView(
        _items(2_000),
        bounds=Rect(0.0, 0.0, 320.0, 120.0),
        item_height=30.0,
        key="jobs",
    )
    view.select_index(1_999)

    assert view.selected_index == 1_999
    assert view.scroll_offset > 0.0
    assert len(view.visible_item_range) <= 4

    scene = view.build_scene_node()
    rows = [child for child in scene.children if child.key.startswith("jobs:row:")]
    assert len(rows) <= 4

    snapshot = view.accessibility_snapshot(focused=view)
    assert snapshot.role is AccessibilityRole.LIST
    assert snapshot.row_count == 2_000
    assert len(snapshot.children) <= 4
    assert any(child.selected for child in snapshot.children)


def test_single_selection_events_do_not_probe_unrelated_row_keys() -> None:
    class UnrelatedKey:
        probes = 0

        def __hash__(self) -> int:
            self.probes += 1
            return object.__hash__(self)

    key = UnrelatedKey()
    rows = (ListItem(key, "Other"), ListItem("a", "A"), ListItem("b", "B"))
    view = ListView(rows, bounds=Rect(0, 0, 320, 120), selection_mode="multiple")
    view.select_indices((2, 1))
    view.set_items(tuple(reversed(rows)))
    events = []
    view.on("selection_changed", lambda event: events.append(
        (event.data["indices"], event.data["items"])
    ))
    key.probes = 0
    view.select_index(0)
    view.clear_selection()
    assert events == [((0,), (rows[2],)), ((), ())]
    assert key.probes == 0


def test_list_view_rejects_duplicate_keys_and_skips_disabled_rows() -> None:
    with pytest.raises(ValueError, match="item keys must be unique"):
        ListView(
            (ListItem("same", "A"), ListItem("same", "B")),
            bounds=Rect(0.0, 0.0, 240.0, 120.0),
        )

    view = ListView(
        (
            ListItem(1, "Enabled"),
            ListItem(2, "Disabled", disabled=True),
            ListItem(3, "Enabled 2"),
        ),
        bounds=Rect(0.0, 0.0, 240.0, 120.0),
    )
    view.select_index(1)
    assert view.selected_index is None
    view.select_index(2)
    assert view.selected_item is not None
    assert view.selected_item.key == 3


@pytest.mark.parametrize("tree", [False, True], ids=["list", "tree"])
def test_keyboard_navigation_skips_disabled_edges_and_extends_from_anchor(tree):
    enabled = {2, 3, 6, 7}
    bounds = Rect(0, 0, 240, 60)
    if tree:
        view = TreeView(
            [TreeNode(i, str(i), disabled=i not in enabled) for i in range(10)],
            bounds=bounds, item_height=20, selection_mode="multiple",
        )
    else:
        view = ListView(
            [ListItem(i, str(i), disabled=i not in enabled) for i in range(10)],
            bounds=bounds, item_height=20, selection_mode="multiple",
        )
    window = Window()
    runtime = mount(window, view)

    def press(key, shift=False):
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=key, shift=shift,
        ))
        return view.selected_index

    try:
        window.focus_component(view)
        assert press(0x26) == 2  # Up with no current row.
        assert press(0x22) == 6  # Page Down skips a disabled page target.
        assert press(0x22) == 7  # Another page crosses the disabled tail.
        assert press(0x21) == 3  # Page Up skips a disabled page target.
        assert press(0x21) == 2  # Another page crosses the disabled head.
        assert press(0x28) == 3
        assert press(0x23, shift=True) == 7
        assert view.selected_indices == (3, 6, 7)
        assert 7 in view.visible_item_range
        assert press(0x24) == 2 and view.selected_indices == (2,)
    finally:
        runtime.unmount()


def test_disabled_only_list_keeps_selection_empty_for_boundary_keys():
    view = ListView([ListItem(0, "Offline", disabled=True)], bounds=Rect(0, 0, 240, 60))
    window = Window()
    runtime = mount(window, view)
    try:
        window.focus_component(view)
        for key in (0x24, 0x23, 0x21, 0x22, 0x26, 0x28):
            window._apply_platform_event(PlatformEvent(
                PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=key,
            ))
            assert view.selected_index is None
    finally:
        runtime.unmount()


def _tree() -> tuple[TreeNode, ...]:
    return (
        TreeNode(
            "root",
            "Root",
            (
                TreeNode("child-a", "Child A"),
                TreeNode(
                    "child-b",
                    "Child B",
                    (TreeNode("grandchild", "Grandchild"),),
                ),
            ),
        ),
        TreeNode("other", "Other"),
    )


def test_tree_view_expansion_is_virtualized_and_selection_is_stable() -> None:
    tree = TreeView(
        _tree(),
        bounds=Rect(0.0, 0.0, 320.0, 120.0),
        expanded_keys=("root",),
        key="tree",
    )
    assert [item.key for item in tree.items] == ["root", "child-a", "child-b", "other"]

    tree.select_index(2, ensure_visible=False)
    assert tree.selected_node is not None
    assert tree.selected_node.key == "child-b"

    tree.expand("child-b")
    assert [item.key for item in tree.items] == [
        "root",
        "child-a",
        "child-b",
        "grandchild",
        "other",
    ]
    assert tree.selected_node is not None
    assert tree.selected_node.key == "child-b"

    tree.collapse("root")
    assert [item.key for item in tree.items] == ["root", "other"]
    assert tree.selected_node is None


def test_tree_view_preserves_expansion_and_selection_across_replacement() -> None:
    tree = TreeView(
        _tree(),
        bounds=Rect(0.0, 0.0, 320.0, 160.0),
        expanded_keys=("root",),
    )
    tree.select_index(1, ensure_visible=False)

    tree.set_nodes(
        (
            TreeNode(
                "root",
                "Root v2",
                (
                    TreeNode("child-a", "Child A v2"),
                    TreeNode("child-c", "Child C"),
                ),
            ),
        )
    )

    assert "root" in tree.expanded_keys
    assert tree.selected_node is not None
    assert tree.selected_node.key == "child-a"
    assert tree.selected_node.label == "Child A v2"

    snapshot = tree.accessibility_snapshot(focused=tree)
    child = next(node for node in snapshot.children if node.name == "Child A v2")
    assert child.description == "Level 2"
    assert child.selected is True


def test_tree_view_rejects_duplicate_keys_across_branches() -> None:
    with pytest.raises(ValueError, match="globally unique"):
        TreeView(
            (
                TreeNode("root", "Root", (TreeNode("dup", "Child"),)),
                TreeNode("dup", "Duplicate"),
            ),
            bounds=Rect(0.0, 0.0, 240.0, 120.0),
        )
