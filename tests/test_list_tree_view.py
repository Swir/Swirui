from __future__ import annotations

import pytest

from swirui import ListItem, ListView, ScrollView, TreeNode, TreeView, Window, mount
from swirui.core import AccessibilityRole
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Rect


def _items(count: int) -> tuple[ListItem, ...]:
    return tuple(
        ListItem(index, f"Item {index}", secondary=f"meta-{index}")
        for index in range(count)
    )


def _type_text(window: Window, text: str, **modifiers: bool) -> None:
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.TEXT_INPUT, NativeWindowHandle(1), text=text, **modifiers,
    ))


def test_list_typeahead_refines_cycles_wraps_and_keeps_the_match_visible(monkeypatch) -> None:
    now = 10.0
    monkeypatch.setattr("swirui.widgets.list_tree_view.monotonic", lambda: now)
    labels = ("Prism", "Atlas", "Ähre", "Sora", "Solstice", "Solar", "Ärger")
    view = ListView(
        [ListItem(i, name, disabled=(name == "Solstice")) for i, name in enumerate(labels)],
        bounds=Rect(0, 0, 240, 40), item_height=20, selection_mode="multiple",
    )
    window = Window()
    runtime = mount(window, view)
    try:
        window.focus_component(view)
        view.select_indices((0, 1))
        _type_text(window, "s")
        assert view.selected_indices == (3,)
        _type_text(window, "O")
        _type_text(window, "l")
        assert view.selected_index == 5 and 5 in view.visible_item_range
        now += 2.0
        _type_text(window, "ä")
        assert view.selected_index == 6
        _type_text(window, "Ä")
        assert view.selected_index == 2
        _type_text(window, "unmatched")
        assert view.selected_index == 2
        for flags in ({"ctrl": True}, {"meta": True}):
            _type_text(window, "solar", **flags)
        _type_text(window, "\t")
        assert view.selected_index == 2
        _type_text(window, "SoL")
        assert view.selected_index == 5
    finally:
        runtime.unmount()


def test_tree_typeahead_resets_on_focus_change_and_navigation_and_skips_hidden_rows() -> None:
    tree = TreeView(
        (TreeNode("src", "Source", (TreeNode("hidden", "Target A"),)),
         TreeNode("spec", "Specs"), TreeNode("target", "Target B")),
        bounds=Rect(0, 0, 240, 100),
    )
    window = Window()
    runtime = mount(window, tree)
    try:
        window.focus_component(tree)
        _type_text(window, "s")
        assert tree.selected_node.key == "src"
        window.focus_component(None)
        window.focus_component(tree)
        _type_text(window, "t")
        assert tree.selected_node.key == "target" and tree.expanded_keys == frozenset()
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=0x24,
        ))
        _type_text(window, "sp")
        assert tree.selected_node.key == "spec"
    finally:
        runtime.unmount()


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


@pytest.mark.parametrize("tree", [False, True])
def test_refresh_drops_unavailable_selections_and_repairs_the_shift_anchor(tree: bool):
    bounds = Rect(0, 0, 260, 220)
    if tree:
        view = TreeView([TreeNode(i, str(i)) for i in range(6)], bounds=bounds,
                        selection_mode="multiple")
        replace_rows = view.set_nodes
        make_row = TreeNode
    else:
        view = ListView(_items(6), bounds=bounds, selection_mode="multiple")
        replace_rows = view.set_items
        make_row = ListItem

    view.select_indices((0, 2, 4, 5), primary_index=2)
    changes = []
    view.on("selection_changed", lambda e: changes.append((
        e.data["index"], e.data["indices"], tuple(item.key for item in e.data["items"]),
        view.accessible_value_text,
    )))
    # Key 5 was removed. The old primary and range anchor (key 2) is now disabled.
    replace_rows([make_row(i, str(i), disabled=(i == 2)) for i in (4, 1, 2, 0, 3)])
    assert changes == [(0, (0, 3), (4, 0), "2 items selected of 5")]
    snapshot = view.accessibility_snapshot(focused=view)
    assert snapshot.children[0].active and not snapshot.children[2].selected
    view.select_index(1, extend=True)
    assert tuple(item.key for item in view.selected_items) == (4, 1)


@pytest.mark.parametrize("remove", [False, True])
def test_refresh_clears_single_selection_when_its_row_is_unavailable(remove: bool):
    view = ListView(_items(3), bounds=Rect(0, 0, 260, 160))
    view.select_index(1)
    changes = []
    view.on("selection_changed", lambda e: changes.append((e.data["item"], e.data["items"])))
    rows = [ListItem(2, "Other")]
    if not remove:
        rows.append(ListItem(1, "Unavailable", disabled=True))
    view.set_items(rows)
    assert view.selected_index is None and view.selected_items == ()
    assert changes == [(None, ())]
    view.set_items(_items(3))
    assert view.selected_index is None and len(changes) == 1


def test_refresh_keeps_a_none_key_and_reports_only_lost_selections():
    rows = [ListItem("first", "First"), ListItem(None, "Untitled"), ListItem("last", "Last")]
    view = ListView(rows, bounds=Rect(0, 0, 260, 220), selection_mode="multiple")
    view.select_indices((0, 1), primary_index=1)
    changes = []
    view.on("selection_changed", lambda e: changes.append(e.data["indices"]))
    view.set_items([rows[0], rows[2], rows[1]])
    assert view.selected_index == 2 and view.selected_item.key is None and changes == []
    view.select_index(1, extend=True)
    assert view.selected_indices == (1, 2)
    view.set_items([ListItem(None, "Untitled", disabled=True)])
    assert view.selected_item is None and view.selected_indices == ()
    assert view.accessible_value_text == "0 items selected of 1" and changes == [(1, 2), ()]
    view.set_items(rows)
    assert view.selected_item is None and len(changes) == 2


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


@pytest.mark.parametrize("tree", [False, True])
def test_wheel_scrolls_rows_and_passes_only_unused_motion_to_parent(tree: bool) -> None:
    parent = ScrollView(bounds=Rect(0, 0, 240, 140), content_width=400, content_height=400)
    bounds = Rect(16, 10, 160, 75)
    if tree:
        nodes = (TreeNode("root", "Root", tuple(TreeNode(i, str(i)) for i in range(9))),)
        view = TreeView(nodes, expanded_keys=("root",), bounds=bounds, item_height=20)
    else:
        view = ListView(_items(10), bounds=bounds, item_height=20)
    parent.add(view)
    window = Window()
    mount(window, parent)
    window.focus_component(parent)
    view.select_index(2)
    changes = []
    view.on("selection_changed", changes.append)

    def wheel(dx: float, dy: float, *, shift: bool = False) -> None:
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.POINTER_SCROLL, NativeWindowHandle(1),
            x=64, y=45, delta_x=dx, delta_y=dy, shift=shift,
        ))

    wheel(6.5, 17.25)
    assert view.scroll_offset == 17.25 and parent.scroll_x == 6.5 and parent.scroll_y == 0
    wheel(0, 120)
    assert view.scroll_offset == 125 and parent.scroll_y == 12.25
    wheel(0, 3.5)
    assert view.scroll_offset == 125 and parent.scroll_y == 15.75
    wheel(0, 5, shift=True)
    assert parent.scroll_x == 11.5 and view.scroll_offset == 125
    assert view.selected_index == 2 and not changes and window.focused_component is parent


def test_wheel_reverses_immediately_after_growing_a_list_at_its_lower_edge() -> None:
    view = ListView(_items(10), bounds=Rect(0, 0, 160, 40), item_height=20)
    window = Window()
    mount(window, view)
    view.scroll_to_index(9)
    assert view.scroll_offset == 160
    view.bounds = Rect(0, 0, 160, 100)
    assert view.scroll_offset == 100
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.POINTER_SCROLL, NativeWindowHandle(1), x=20, y=30, delta_y=-3.75,
    ))
    assert view.scroll_offset == 96.25


@pytest.mark.parametrize(("height", "size"), [(24, 14), (40, 26)])
def test_dense_narrow_rows_prioritize_names_and_expose_full_metadata(height: int, size: int):
    view = ListView([ListItem("x", "Draft", "Modified today")], bounds=Rect(0, 0, 70, 80),
                    item_height=height, font_size=size, key="files")
    view.select_index(0)
    nodes = {node.key: node for node in view.build_scene_node().walk()}
    assert nodes["files:row:0:label"].bounds.width == 50
    assert "files:row:0:secondary" not in nodes
    entry, = view.accessibility_snapshot().children
    assert entry.name == "Draft" and entry.description == "Modified today" and entry.selected


def test_resizing_list_rows_preserves_the_viewport_and_selection() -> None:
    view = ListView(_items(2000), bounds=Rect(24, 40, 520, 120), item_height=46, key="assets")
    view.select_index(110)
    view.scroll_by(7.25)
    offset, visible = view.scroll_offset, view.visible_item_range
    for width, stacked in ((248, True), (520, False)):
        view.bounds = Rect(24, 40, width, 120)
        nodes = {node.key: node for node in view.build_scene_node().walk()}
        name, detail = (nodes[f"assets:row:110:{part}"].bounds for part in ("label", "secondary"))
        if stacked:
            assert name.bottom <= detail.y and name.width == detail.width == width - 20
        else:
            assert name.right <= detail.x
        assert view.selected_indices == (110,) and view.scroll_offset == offset
        assert view.visible_item_range == visible


class _CountedKey:
    probes = 0

    def __hash__(self) -> int:
        self.probes += 1
        return object.__hash__(self)


def test_single_selection_events_do_not_probe_unrelated_row_keys() -> None:
    key = _CountedKey()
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


def test_sparse_toggle_preserves_row_order_and_nearest_primary_without_scanning_other_keys():
    unrelated = _CountedKey()
    rows = tuple(ListItem(key, str(i)) for i, key in enumerate(("z", unrelated, "m", "q", "a")))
    view = ListView(rows, bounds=Rect(0, 0, 280, 80), selection_mode="multiple")
    events = []
    view.on("selection_changed", lambda event: events.append(event.data))
    unrelated.probes = 0
    view.select_indices((4, 0))
    view.select_index(2, toggle=True)
    view.select_index(2, toggle=True)
    assert [e["indices"] for e in events] == [(0, 4), (0, 2, 4), (0, 4)]
    assert events[1]["items"] == (rows[0], rows[2], rows[4])
    assert view.selected_index == 0  # Equidistant survivors prefer the lower row.
    assert view.selected_items == (rows[0], rows[4])
    assert unrelated.probes == 0

    view.set_items(tuple(reversed(rows)))
    assert view.selected_index == 4 and view.selected_items == (rows[4], rows[0])
    assert len(events) == 3
    unrelated.probes = 0
    view.select_index(4, toggle=True)
    view.select_index(0, toggle=True)
    assert [e["indices"] for e in events[-2:]] == [(0,), ()]
    assert unrelated.probes == 0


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


@pytest.mark.parametrize("expanded", [False, True])
def test_clicking_a_disabled_folder_preserves_its_children_and_selection(expanded: bool) -> None:
    folder = TreeNode("src", "Source", (TreeNode("theme", "theme.py"),), disabled=True)
    tree = TreeView(
        (folder, TreeNode("assets", "Assets", (TreeNode("icons", "Icons"),))),
        bounds=Rect(20, 20, 260, 160),
        item_height=32,
        expanded_keys=("src",) if expanded else (),
    )
    window = Window()
    runtime = mount(window, tree)
    try:
        tree.select_index(1)
        selected = tree.selected_node
        changes = []
        for name in ("expanded", "collapsed", "selection_changed"):
            tree.on(name, changes.append)

        def click(index: int) -> None:
            window._apply_platform_event(PlatformEvent(
                PlatformEventKind.POINTER_DOWN, NativeWindowHandle(1),
                x=40, y=36 + index * 32, button=PointerButton.LEFT,
            ))

        click(0)
        assert ("src" in tree.expanded_keys) == expanded
        assert tree.selected_node is selected and changes == []
        assert not tree.accessibility_snapshot(focused=tree).children[0].enabled

        click(2 if expanded else 1)
        assert "assets" in tree.expanded_keys
        assert len(changes) == 1 and changes[0].data["key"] == "assets"
    finally:
        runtime.unmount()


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


def test_tree_arrows_skip_disabled_relatives_within_the_current_branch() -> None:
    locked = TreeNode("locked", "Locked", (
        TreeNode("nested", "Nested", (TreeNode("leaf", "Leaf"),), disabled=True),
    ), disabled=True)
    tree = TreeView(
        (TreeNode("project", "Project", (TreeNode("first", "First", disabled=True), locked,
                                         TreeNode("notes", "Notes"))),
         TreeNode("other", "Other")),
        bounds=Rect(0, 0, 240, 60), item_height=20, expanded_keys=("locked", "nested"),
    )
    window = Window()
    mount(window, tree)
    window.focus_component(tree)
    tree.select_index(0)
    changes = []
    tree.on("selection_changed", lambda event: changes.append(event.data["item"].key))

    def press(code: int, *, meta: bool = False) -> None:
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=code, meta=meta,
        ))

    press(0x27, meta=True)
    assert tree.expanded_keys == {"locked", "nested"}
    press(0x27)
    assert tree.selected_node.key == "project" and "project" in tree.expanded_keys
    press(0x27)
    assert tree.selected_node.key == "notes" and changes == ["notes"]
    assert tree.selected_index in tree.visible_item_range
    tree.select_index(next(i for i, v in enumerate(tree.items) if v.key == "leaf"))
    press(0x25)
    assert tree.selected_node.key == "project" and changes == ["notes", "leaf", "project"]
    assert tree.selected_index in tree.visible_item_range
    active, = (n for n in tree.accessibility_snapshot(focused=tree).children if n.active)
    assert active.name == "Project" and window.focused_component is tree


def test_tree_arrows_leave_unavailable_destinations_to_the_application() -> None:
    tree = TreeView(
        (TreeNode("root", "Root", (TreeNode("blocked", "Blocked", disabled=True),)),
         TreeNode("other", "Other", (TreeNode("leaf", "Leaf"),), disabled=True)),
        bounds=Rect(0, 0, 240, 120), expanded_keys=("root", "other"),
    )
    for current, code in ((0, 0x27), (3, 0x25)):
        tree.select_index(current)
        event = tree.emit("key_down", event=PlatformEvent(
            PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=code,
        ))
        assert not event.default_prevented and tree.selected_index == current
