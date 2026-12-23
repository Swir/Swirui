from pathlib import Path
from runpy import run_path

import pytest

from swirui import (
    Button,
    Component,
    Input,
    ScrollView,
    SplitView,
    Window,
    build_accessibility_tree,
    mount,
)
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Point, Rect, Scene, SceneNode, SceneNodeKind
from swirui.widgets import compile_component_scene


def _node(scene: Scene, key: str, *, kind: SceneNodeKind | None = None) -> SceneNode:
    return next(
        node
        for node in scene.walk()
        if node.key == key and (kind is None or node.kind is kind)
    )


def test_demo_surfaces_cover_both_panes_at_keyboard_limits():
    example = Path(__file__).parents[1] / "examples" / "core_split_view_demo.py"
    window, split = run_path(str(example))["build_demo"]()
    window.focus_component(split)
    for key in (0x24, 0x23):
        window._apply_platform_event(
            PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=key)
        )
        for surface_key, pane in (
            ("explorer:surface", split.first_pane_bounds),
            ("editor:surface", split.second_pane_bounds),
        ):
            assert _node(window.scene, surface_key).bounds.intersection(pane) == pane


@pytest.mark.parametrize("orientation, width, height, arrow", [
    ("horizontal", 420, 90, 0x25),
    ("vertical", 160, 420, 0x26),
])
def test_keyboard_keeps_divider_in_view(orientation, width, height, arrow):
    window = Window()
    view = ScrollView(bounds=Rect(20, 30, 160, 90))
    split = SplitView(bounds=Rect(0, 0, width, height), orientation=orientation,
                      split_ratio=0.34, min_ratio=0.2, max_ratio=0.75, divider_size=8)
    view.add(split)
    mount(window, view)

    def divider_is_visible():
        box = _node(window.scene, split.key, kind=SceneNodeKind.RECTANGLE).bounds
        return box.intersection(view.bounds) == box

    def press(key):
        window._apply_platform_event(
            PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=key)
        )

    view.scroll_to(x=view.max_scroll_x, y=view.max_scroll_y)
    assert not divider_is_visible()
    window.focus_component(view)
    press(0x09)
    assert window.focused_component is split and divider_is_visible()
    assert split.split_ratio == 0.34

    view.scroll_to(x=0, y=0)
    press(0x23)
    assert split.split_ratio == 0.75 and divider_is_visible()
    offset = (view.scroll_x, view.scroll_y)
    press(0x23)
    assert (view.scroll_x, view.scroll_y) == offset
    press(arrow)
    assert split.split_ratio == pytest.approx(0.70) and divider_is_visible()
    assert (view.scroll_x, view.scroll_y) == offset
    press(0x24)
    assert split.split_ratio == 0.2 and divider_is_visible()


def test_split_view_translates_local_panes_and_clips_them() -> None:
    root = Component("root")
    first = Button(
        "First",
        key="first-action",
        bounds=Rect(12.0, 16.0, 120.0, 38.0),
    )
    second = Button(
        "Second",
        key="second-action",
        bounds=Rect(14.0, 18.0, 130.0, 38.0),
    )
    split = SplitView(
        key="split",
        bounds=Rect(40.0, 30.0, 400.0, 180.0),
        first=first,
        second=second,
        split_ratio=0.4,
        divider_size=10.0,
    )
    root.add(split)

    scene = compile_component_scene(root, width=520.0, height=300.0)

    assert scene is not None
    first_pane = _node(scene, "split:pane:first")
    second_pane = _node(scene, "split:pane:second")
    divider = _node(scene, "split", kind=SceneNodeKind.RECTANGLE)
    first_node = _node(scene, "first-action")
    second_node = _node(scene, "second-action")
    assert split.first_pane_bounds == Rect(40.0, 30.0, 156.0, 180.0)
    assert divider.bounds == Rect(196.0, 30.0, 10.0, 180.0)
    assert split.second_pane_bounds == Rect(206.0, 30.0, 234.0, 180.0)
    assert first_pane.clip_to_bounds is True
    assert second_pane.clip_to_bounds is True
    assert first.bounds == Rect(12.0, 16.0, 120.0, 38.0)
    assert second.bounds == Rect(14.0, 18.0, 130.0, 38.0)
    assert first_node.bounds == Rect(52.0, 46.0, 120.0, 38.0)
    assert second_node.bounds == Rect(220.0, 48.0, 130.0, 38.0)
    assert scene.hit_test(Point(200.0, 80.0)) is divider
    assert scene.hit_test(Point(240.0, 60.0)) is second_node


def test_split_view_drag_continues_when_pointer_moves_over_child_pane() -> None:
    window = Window(width=560, height=320)
    root = Component("root")
    first = Button("First", key="first", bounds=Rect(12.0, 20.0, 180.0, 60.0))
    second = Button("Second", key="second", bounds=Rect(12.0, 20.0, 180.0, 60.0))
    split = SplitView(
        key="split",
        bounds=Rect(40.0, 40.0, 420.0, 180.0),
        first=first,
        second=second,
        split_ratio=0.5,
        divider_size=8.0,
    )
    root.add(split)
    runtime = mount(window, root)
    handle = NativeWindowHandle(1)
    changes: list[float] = []
    split.on("split_changed", lambda event: changes.append(event.data["ratio"]))
    divider = split.divider_bounds
    down_x = divider.x + divider.width / 2.0

    window._apply_platform_event(
        PlatformEvent(
            PlatformEventKind.POINTER_DOWN,
            handle,
            x=down_x,
            y=100.0,
            button=PointerButton.LEFT,
        )
    )

    assert window.focused_component is split
    assert split.dragging is True

    window._apply_platform_event(
        PlatformEvent(
            PlatformEventKind.POINTER_MOVE,
            handle,
            x=330.0,
            y=82.0,
            button=PointerButton.LEFT,
        )
    )

    assert split.split_ratio > 0.65
    assert changes
    assert runtime.generation > 1

    window._apply_platform_event(
        PlatformEvent(
            PlatformEventKind.POINTER_UP,
            handle,
            x=330.0,
            y=82.0,
            button=PointerButton.LEFT,
        )
    )
    assert split.dragging is False


@pytest.mark.parametrize("orientation", ["horizontal", "vertical"])
def test_release_outside_split_applies_final_position_and_ends_drag(orientation):
    split = SplitView(bounds=Rect(20, 20, 300, 180), orientation=orientation, divider_size=10)
    window = Window(width=500, height=300)
    mount(window, split)
    divider = split.divider_bounds
    # Grab off-center. Release over empty space without sending an intermediate move.
    x, y = divider.x + 2, divider.y + 2
    handle = NativeWindowHandle(1)
    window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_DOWN, handle,
                                              x=x, y=y, button=PointerButton.LEFT))
    if orientation == "horizontal":
        x, y = x + 58, 250
    else:
        x, y = 450, y + 34
    window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_UP, handle,
                                              x=x, y=y, button=PointerButton.LEFT))
    assert split.split_ratio == pytest.approx(.7)
    assert not split.dragging and window.pointer_capture_component is None
    window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_MOVE, handle,
                                              x=divider.x + 3, y=divider.y + 3))
    assert split.split_ratio == pytest.approx(.7)


@pytest.mark.parametrize("cancel", ["focus", "release", "remove", "orientation", "hide", "disable"])
def test_interrupted_divider_drag_releases_capture_and_ignores_later_motion(cancel):
    split = SplitView(bounds=Rect(20, 20, 300, 180))
    root = Component().add(split)
    window = Window()
    mount(window, root)
    handle = NativeWindowHandle(1)
    window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_DOWN, handle,
                                              x=170, y=80, button=PointerButton.LEFT))
    assert window.pointer_capture_component is split and split.dragging
    if cancel == "focus":
        window.focus_component(None)
    elif cancel == "release":
        window.release_pointer_capture()
    elif cancel == "remove":
        root.remove(split)
        root.add(split)
    elif cancel == "orientation":
        split.orientation = "vertical"
    elif cancel == "hide":
        split.visible = False
        split.visible = True
    else:
        split.enabled = False
        split.enabled = True
    assert not split.dragging and window.pointer_capture_component is None
    window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_MOVE, handle, x=280, y=50))
    assert split.split_ratio == .5


@pytest.mark.parametrize(
    "down_code,down_edit,end_code,end_edit",
    [(0x28, None, 0x23, None), (0xFF54, 0x28, 0xFF57, 0x23), (0x7D, 0x28, 0x77, 0x23)],
    ids=["win32", "x11", "cocoa"],
)
def test_split_view_keyboard_and_accessibility_semantics(down_code, down_edit, end_code, end_edit):
    window = Window(width=520, height=300)
    root = Component("root")
    split = SplitView(
        key="split",
        bounds=Rect(40.0, 40.0, 360.0, 180.0),
        first=Button("A", bounds=Rect(10.0, 10.0, 100.0, 40.0)),
        second=Button("B", bounds=Rect(10.0, 10.0, 100.0, 40.0)),
        orientation="vertical",
        split_ratio=0.5,
        min_ratio=0.2,
        max_ratio=0.8,
        keyboard_step=0.1,
        accessible_name="Editor split",
    )
    root.add(split)
    mount(window, root)
    window.focus_component(split)
    handle = NativeWindowHandle(1)

    window._apply_platform_event(
        PlatformEvent(
            PlatformEventKind.KEY_DOWN, handle, key_code=down_code, editing_code=down_edit
        )
    )
    assert split.split_ratio == pytest.approx(0.6)

    window._apply_platform_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=end_code, editing_code=end_edit)
    )
    assert split.split_ratio == pytest.approx(0.8)

    tree = build_accessibility_tree(root, focused=window.focused_component)
    assert tree is not None
    semantic = tree.find("split")
    assert semantic is not None
    assert semantic.focusable is True
    assert semantic.focused is True
    assert semantic.value == pytest.approx(80.0)
    assert semantic.min_value == pytest.approx(20.0)
    assert semantic.max_value == pytest.approx(80.0)
    assert semantic.value_text == "80% first pane"


def test_nested_split_panes_route_input_using_the_target_pane_even_during_capture() -> None:
    window = Window(width=640, height=400)
    left = Button("Files", bounds=Rect(6, 10, 80, 32))
    editor = Input("document", bounds=Rect(4, 8, 120, 32))
    inner = SplitView(bounds=Rect(10, 12, 190, 160), first=Component(), second=editor,
                      orientation="vertical", divider_size=8)
    split = SplitView(bounds=Rect(30, 20, 420, 230), first=left, second=inner, divider_size=8)
    mount(window, split)
    handle = NativeWindowHandle(1)
    received = []
    for widget in (split, inner, editor):
        widget.on("pointer_down", lambda e, w=widget: received.append(
            (w, e.data["event"].x, e.data["event"].y, e.data["window_event"].x)))
    moves = []
    editor.on("pointer_move", lambda e: moves.append(e.data["event"]))
    for ratio in (.5, .65):
        split.split_ratio = ratio
        x, y = split.second_pane_bounds.x, split.second_pane_bounds.y
        ix, iy = inner.second_pane_bounds.x, inner.second_pane_bounds.y
        px, py = x + ix + 5, y + iy + 16
        received.clear()
        window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_DOWN, handle,
                                                  x=px, y=py, button=PointerButton.LEFT))
        assert received == [(editor, 5, 16, px), (inner, ix + 5, iy + 16, px),
                            (split, px, py, px)]
        assert window.pointer_capture_component is editor and editor.caret_index == 0
        window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_MOVE, handle,
                                                  x=40, y=40))
        assert (moves[-1].x, moves[-1].y) == (40 - x - ix, 40 - y - iy)
        window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_UP, handle,
                                                  x=40, y=40, button=PointerButton.LEFT))
        assert window.pointer_capture_component is None
        for key in (0x23, 0x25, 0x28):
            window._apply_platform_event(PlatformEvent(PlatformEventKind.KEY_DOWN, handle,
                                                      key_code=key))
        assert (split.split_ratio, inner.split_ratio) == (ratio, .5)
    window.focus_component(inner)
    window._apply_platform_event(PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=0x24))
    assert inner.split_ratio == inner.min_ratio and split.split_ratio == .65
    clicks = []
    left.on("pointer_down", lambda e: clicks.append(e.data["event"]))
    window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_DOWN, handle,
                                              x=45, y=40, button=PointerButton.LEFT))
    assert (clicks[0].x, clicks[0].y) == (15, 20)


def test_split_view_clamps_programmatic_ratio_and_rejects_invalid_configuration() -> None:
    split = SplitView(
        bounds=Rect(0.0, 0.0, 300.0, 160.0),
        split_ratio=0.5,
        min_ratio=0.25,
        max_ratio=0.75,
    )

    assert split.set_split_ratio(0.95) is True
    assert split.split_ratio == pytest.approx(0.75)
    assert split.set_split_ratio(0.9) is False

    with pytest.raises(ValueError, match="orientation"):
        SplitView(bounds=Rect(0.0, 0.0, 100.0, 100.0), orientation="diagonal")
    with pytest.raises(ValueError, match="min_ratio"):
        SplitView(
            bounds=Rect(0.0, 0.0, 100.0, 100.0),
            min_ratio=0.9,
            max_ratio=0.4,
        )
    with pytest.raises(ValueError, match="both first and second"):
        SplitView(
            bounds=Rect(0.0, 0.0, 100.0, 100.0),
            first=Component("only"),
        )
