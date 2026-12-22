from math import pi
from pathlib import Path
from runpy import run_path

import pytest

from swirui import (
    Button,
    Component,
    Panel,
    RadioButton,
    RangeSlider,
    ScrollView,
    Slider,
    Window,
    build_accessibility_tree,
    mount,
    state_transaction,
)
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Affine2D, LinearGradient, Point, Rect, Scene, SceneNode
from swirui.widgets import base, compile_component_scene


def _node(scene: Scene, key: str) -> SceneNode:
    return next(node for node in scene.walk() if node.key == key)


def test_tab_keeps_each_demo_button_in_view_in_both_directions():
    demo = run_path(str(Path(__file__).parents[1] / "examples" / "core_scroll_view_demo.py"))
    window, scroll = demo["build_demo"]()
    window.focus_component(scroll)
    handle = NativeWindowHandle(1)
    for reverse, indices in ((False, range(1, 11)), (True, range(9, 0, -1))):
        for index in indices:
            previous_y = scroll.scroll_y
            key = f"item-{index}"
            before = _node(window.scene, key).bounds
            window._apply_platform_event(
                PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=9, shift=reverse)
            )
            assert window.focused_component.key == key
            after = _node(window.scene, key).bounds
            assert scroll.bounds.y <= after.y < after.bottom <= scroll.bounds.bottom
            if scroll.bounds.y <= before.y and before.bottom <= scroll.bounds.bottom:
                assert after == before
                assert scroll.scroll_y == previous_y
            elif reverse:
                assert after.y == scroll.bounds.y
            else:
                assert after.bottom == scroll.bounds.bottom


@pytest.mark.parametrize("scale, outer_offset", [(1.0, (120, 105)), (0.5, (100, 90))])
def test_tab_reveals_a_control_through_nested_scaled_viewports(scale, outer_offset):
    window = Window()
    outer = ScrollView(key="outer", bounds=Rect(30, 40, 120, 100))
    inner = ScrollView(key="inner", bounds=Rect(160, 145, 80, 60))
    inner.visual_scale = scale
    target = Button("Action", key="action", bounds=Rect(145, 130, 25, 20))
    inner.add(target)
    outer.add(inner)
    mount(window, outer)

    window.focus_component(inner)
    assert (outer.scroll_x, outer.scroll_y) == (0, 0)
    assert window.focus_next() is target
    assert (inner.scroll_x, inner.scroll_y) == (90, 90)
    assert (outer.scroll_x, outer.scroll_y) == outer_offset
    box = _node(window.scene, target.key).bounds
    assert (box.right, box.bottom) == (outer.bounds.right, outer.bounds.bottom)


@pytest.mark.parametrize(
    "initial_offset, target_position, expected_offset",
    [((0, 0), (140, 100), (0, 0)), ((30, 20), (140, 100), (30, 20)),
     ((0, 0), (180, 140), (35, 35))],
)
def test_tab_uses_composed_rotations_before_measuring_focus(
    initial_offset, target_position, expected_offset,
):
    window = Window()
    view = ScrollView(bounds=Rect(0, 0, 200, 150), content_width=400, content_height=300)
    outer = Panel(bounds=Rect(0, 0, 200, 150))
    inner = Panel(bounds=Rect(0, 0, 200, 150))
    outer.visual_rotation = pi / 4
    inner.visual_rotation = -pi / 4
    target = Button("Action", bounds=Rect(*target_position, 55, 45))
    inner.add(target)
    outer.add(inner)
    view.add(outer)
    mount(window, view)
    view.scroll_to(x=initial_offset[0], y=initial_offset[1])
    window.focus_component(view)

    assert window.focus_next() is target
    assert (view.scroll_x, view.scroll_y) == pytest.approx(expected_offset)
    assert window.focused_component is target


@pytest.mark.parametrize("redirect", [False, True])
def test_radio_arrow_uses_final_focus_and_geometry_after_selection(redirect):
    window = Window()
    scroll = ScrollView(bounds=Rect(10, 20, 200, 60))
    first = RadioButton("Balanced", bounds=Rect(0, 0, 170, 30), checked=True)
    second = RadioButton("Ultra", bounds=Rect(0, 90, 170, 30))
    scroll.add(first, second)
    mount(window, scroll)
    window.focus_component(first)

    def update_preferences(_event):
        second.bounds = Rect(0, 150, 170, 30)
        if redirect:
            window.focus_component(first)

    second.on("changed", update_preferences)
    with state_transaction():
        window._apply_platform_event(
            PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=0x28)
        )
    assert second.checked
    if redirect:
        assert window.focused_component is first and scroll.scroll_y == 0
    else:
        assert window.focused_component is second and scroll.scroll_y == 120
        assert _node(window.scene, second.key).bounds.bottom == scroll.bounds.bottom


def test_range_slider_tracks_both_keyboard_stops_through_nested_scroll_views():
    window = Window()
    outer = ScrollView(bounds=Rect(30, 40, 150, 64))
    inner = ScrollView(bounds=Rect(0, 0, 300, 60))
    slider = RangeSlider(bounds=Rect(0, 0, 480, 44), lower_value=20, upper_value=80)
    inner.add(slider)
    outer.add(inner)
    mount(window, outer)
    window.focus_component(inner)

    assert window.focus_next() is slider
    assert (inner.scroll_x, outer.scroll_x) == (0, 0)
    assert window.focus_next() is slider
    upper_key = f"{slider.key}:upper:focus"
    assert _node(window.scene, upper_key).bounds.right == pytest.approx(outer.bounds.right)
    assert inner.scroll_x > 0 and outer.scroll_x > 0
    assert (slider.lower_value, slider.upper_value) == (20, 80)

    window._apply_platform_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=0x23)
    )
    assert slider.upper_value == 100
    assert _node(window.scene, upper_key).bounds.right == pytest.approx(outer.bounds.right)
    assert window.focus_next(reverse=True) is slider
    lower_ring = _node(window.scene, f"{slider.key}:lower:focus").bounds
    assert lower_ring.x == pytest.approx(outer.bounds.x)


@pytest.mark.parametrize("width", [120, 400])
def test_single_slider_reveals_whole_control_when_it_fits_and_handle_otherwise(width):
    window = Window()
    view = ScrollView(bounds=Rect(20, 10, 160, 60))
    slider = Slider(bounds=Rect(80, 0, width, 44), value=0)
    view.add(slider)
    mount(window, view)
    window.focus_component(view)
    assert window.focus_next() is slider
    if width <= view.bounds.width:
        assert _node(window.scene, slider.key).bounds.right == view.bounds.right
    else:
        assert view.scroll_x == 0

    window._apply_platform_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=0x23)
    )
    assert slider.value == 100
    ring = _node(window.scene, f"{slider.key}:focus").bounds
    assert view.bounds.x <= ring.x < ring.right <= view.bounds.right


def test_revealing_thumb_skips_deferred_gradient_bands(monkeypatch):
    window = Window()
    view = ScrollView(bounds=Rect(0, 0, 200, 100))
    ramp = LinearGradient.from_srgb_hex("#88FFE3", "#4176FF")
    first = Slider(bounds=Rect(0, 0, 190, 40), value=50, fill_gradient=ramp)
    target = Slider(bounds=Rect(0, 48, 400, 40), value=10, fill_gradient=ramp)
    view.add(first, target)
    mount(window, view)
    window.focus_component(target)

    with monkeypatch.context() as guard:
        def fail(*args):
            pytest.fail("Focus lookup expanded a decorative gradient")

        guard.setattr(base, "_track_bands", fail)
        window._apply_platform_event(
            PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=0x23)
        )
        assert target.value == 100 and view.scroll_x > 0
    # A portable renderer can still resolve the scene after focus moved.
    assert _node(window.scene, target.key + ":focus").bounds.right <= view.bounds.right
    assert len(_node(window.scene, target.key + ":fill").children) > 1


def test_tab_leaves_offset_alone_when_oversized_control_covers_viewport():
    window = Window()
    scroll = ScrollView(bounds=Rect(20, 10, 100, 100))
    target = Button("Large", bounds=Rect(10, 20, 300, 250))
    scroll.add(target)
    mount(window, scroll)
    scroll.scroll_to(x=50, y=75)
    window.focus_component(scroll)
    assert window.focus_next() is target
    assert (scroll.scroll_x, scroll.scroll_y) == (50, 75)


def test_scroll_view_translates_clips_and_preserves_component_geometry() -> None:
    root = Component("root")
    scroll = ScrollView(
        key="scroll",
        bounds=Rect(100.0, 50.0, 200.0, 120.0),
        content_width=360.0,
        content_height=320.0,
        scroll_y=140.0,
        accessible_name="Results",
    )
    item = Button(
        "Visible after scroll",
        key="item",
        bounds=Rect(20.0, 180.0, 140.0, 40.0),
    )
    scroll.add(item)
    root.add(scroll)

    scene = compile_component_scene(root, width=480.0, height=320.0)

    assert scene is not None
    viewport = _node(scene, "scroll")
    item_node = _node(scene, "item")
    assert viewport.clip_to_bounds is True
    assert viewport.bounds == Rect(100.0, 50.0, 200.0, 120.0)
    assert item.bounds == Rect(20.0, 180.0, 140.0, 40.0)
    assert item_node.bounds == Rect(120.0, 90.0, 140.0, 40.0)
    assert scene.hit_test(Point(140.0, 105.0)) is item_node
    assert scene.hit_test(Point(140.0, 230.0)) is None
    assert scroll.max_scroll_y == 200.0


def test_scroll_view_auto_measures_children_and_clamps_programmatic_offsets() -> None:
    root = Component("root")
    scroll = ScrollView(
        key="scroll",
        bounds=Rect(20.0, 20.0, 180.0, 100.0),
    )
    item = Button(
        "Deep",
        key="deep",
        bounds=Rect(12.0, 250.0, 120.0, 40.0),
    )
    scroll.add(item)
    root.add(scroll)

    first = compile_component_scene(root, width=320.0, height=240.0)

    assert first is not None
    assert scroll.content_height == 290.0
    assert scroll.max_scroll_y == 190.0
    assert scroll.scroll_to(y=999.0) is True
    assert scroll.scroll_y == 190.0
    assert scroll.scroll_by(dy=50.0) is False

    second = compile_component_scene(root, width=320.0, height=240.0)

    assert second is not None
    assert _node(second, "deep").bounds == Rect(32.0, 80.0, 120.0, 40.0)


def test_scroll_view_auto_measures_rotated_button_for_keyboard_reveal() -> None:
    window = Window()
    view = ScrollView(bounds=Rect(10, 20, 130, 100))
    button = Button("Rotated", bounds=Rect(20, 100, 160, 40))
    button.visual_rotation = pi / 2
    view.add(button)
    mount(window, view)

    assert view.content_width == pytest.approx(130)
    assert view.max_scroll_y == pytest.approx(100)
    window.focus_component(view)
    assert window.focus_next() is button
    # Oversized controls align their nearest edge, then End exposes the far edge.
    assert view.scroll_y == pytest.approx(40)
    assert _node(window.scene, button.key).visual_bounds.y == pytest.approx(20)
    window.focus_component(view)
    window._apply_platform_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=0x23)
    )
    assert view.scroll_y == pytest.approx(100)
    assert _node(window.scene, button.key).visual_bounds.bottom == pytest.approx(120)
    assert button.bounds == Rect(20, 100, 160, 40)


def test_scroll_view_measures_composed_rotations_and_respects_clipping() -> None:
    view = ScrollView(bounds=Rect(0, 0, 150, 100))
    panel = Panel(bounds=Rect(50, 60, 100, 60))
    panel.visual_rotation = pi / 2
    child = Panel(bounds=Rect(180, 80, 40, 20))
    child.visual_rotation = -pi / 2
    panel.add(child)
    view.add(panel)
    mount(Window(), view)

    assert view.content_width == pytest.approx(150)
    assert view.content_height == pytest.approx(200)
    view.scroll_to(x=999, y=999)
    assert view.scroll_x == pytest.approx(0)
    assert view.scroll_y == pytest.approx(100)
    panel.clip_to_bounds = True
    assert view.content_height == pytest.approx(140)
    assert view.scroll_y == pytest.approx(40)
    panel.clip_to_bounds = False
    assert view.content_height == pytest.approx(200)


def test_end_keeps_nested_demo_list_visible_and_each_scroll_range_independent():
    demo = run_path(str(Path(__file__).parents[1] / "examples" / "core_scroll_view_demo.py"))
    window, inner = demo["build_demo"]()
    outer = ScrollView(bounds=Rect(48, 72, 520, 292))
    root = inner.parent
    with state_transaction():
        inner.bounds = Rect(0, 0, 520, 360)
        outer.add(inner)
        root.add(outer)

    end = PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=0x23)
    window.focus_component(outer)
    window._apply_platform_event(end)
    assert outer.scroll_y == outer.max_scroll_y == 68
    assert _node(window.scene, inner.key).bounds.bottom == outer.bounds.bottom
    window.focus_component(inner)
    window._apply_platform_event(end)
    assert inner.scroll_y == inner.max_scroll_y == 400
    assert outer.scroll_y == outer.max_scroll_y == 68
    last = _node(window.scene, "item-10").bounds
    assert outer.bounds.y <= last.y < last.bottom <= outer.bounds.bottom


def test_enabling_panel_clip_clamps_offsets_but_preserves_declared_minimum_and_siblings():
    view = ScrollView(bounds=Rect(0, 0, 100, 100), content_height=140)
    panel = Panel(bounds=Rect(0, 0, 80, 70))
    panel.add(Button("Overflow", bounds=Rect(230, 300, 50, 40)))
    view.add(panel, Button("Sibling", bounds=Rect(110, 60, 40, 30)))
    mount(Window(), view)

    view.scroll_to(x=999, y=999)
    assert (view.scroll_x, view.scroll_y) == (180, 240)
    panel.clip_to_bounds = True
    assert (view.content_width, view.content_height) == (150, 140)
    assert (view.scroll_x, view.scroll_y) == (50, 40)
    panel.clip_to_bounds = False
    assert (view.max_scroll_x, view.max_scroll_y) == (180, 240)


def test_scroll_view_routes_scrolled_pointer_targets_to_original_child_component() -> None:
    window = Window(width=480, height=320)
    root = Component("root")
    scroll = ScrollView(
        key="scroll",
        bounds=Rect(100.0, 50.0, 200.0, 120.0),
        content_height=320.0,
        scroll_y=140.0,
    )
    item = Button(
        "Action",
        key="action",
        bounds=Rect(20.0, 180.0, 140.0, 40.0),
    )
    scroll.add(item)
    root.add(scroll)
    runtime = mount(window, root)
    clicks = []
    item.on("click", clicks.append)
    handle = NativeWindowHandle(1)

    window._apply_platform_event(
        PlatformEvent(
            PlatformEventKind.POINTER_DOWN,
            handle,
            x=140.0,
            y=105.0,
            button=PointerButton.LEFT,
        )
    )
    window._apply_platform_event(
        PlatformEvent(
            PlatformEventKind.POINTER_UP,
            handle,
            x=140.0,
            y=105.0,
            button=PointerButton.LEFT,
        )
    )

    assert window.focused_component is item
    assert len(clicks) == 1
    assert runtime.mounted is True


def test_nested_scroll_view_routes_local_pointer_coordinates():
    window = Window(width=480, height=320)
    outer = ScrollView(bounds=Rect(100, 50, 200, 120), content_width=320,
                       content_height=320, scroll_x=30, scroll_y=140)
    inner = ScrollView(bounds=Rect(40, 160, 140, 80), content_width=240,
                       content_height=200, scroll_x=20, scroll_y=50)
    item = Button("Action", bounds=Rect(35, 60, 80, 30))
    inner.add(item)
    outer.add(inner)
    mount(window, outer)
    positions = []
    for control in (item, inner, outer):
        control.on("pointer_move", lambda event: positions.append(
            (event.data["event"].x, event.data["event"].y),
        ))
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.POINTER_MOVE, NativeWindowHandle(1), x=135, y=90,
    ))
    assert positions == [(45, 70), (65, 180), (135, 90)]


@pytest.mark.parametrize("interval", [False, True])
@pytest.mark.parametrize("scale", [1.0, 0.75])
def test_slider_drag_inside_transformed_scroll_view(interval, scale):
    window = Window(width=480, height=320)
    window.scale = 2.0
    outer = ScrollView(bounds=Rect(60, 40, 300, 200), content_width=400,
                       content_height=400, scroll_x=30, scroll_y=80)
    inner = ScrollView(bounds=Rect(50, 100, 250, 100), content_width=320,
                       content_height=220, scroll_x=20, scroll_y=50)
    outer.visual_scale = scale
    outer.visual_offset = Point(12, 8)
    inner.visual_scale = scale
    inner.visual_offset = Point(-6, 4)
    bounds = Rect(30, 60, 218, 40)
    slider = (RangeSlider(bounds=bounds, lower_value=25, upper_value=75) if interval
              else Slider(bounds=bounds, value=25))
    inner.add(slider)
    outer.add(inner)
    mount(window, outer)
    changes = []
    slider.on("changed", changes.append)
    track = _node(window.scene, f"{slider.key}:track").bounds

    def pointer(kind, value):
        window._apply_platform_event(PlatformEvent(
            kind, NativeWindowHandle(1), x=(track.x + track.width * value / 100) * 2,
            y=(track.y + track.height / 2) * 2, button=PointerButton.LEFT,
        ))

    def value():
        return slider.lower_value if isinstance(slider, RangeSlider) else slider.value

    pointer(PlatformEventKind.POINTER_DOWN, 25)
    assert window.pointer_capture_component is slider
    assert value() == 25 and not changes
    pointer(PlatformEventKind.POINTER_MOVE, 45)
    assert value() == 45
    pointer(PlatformEventKind.POINTER_UP, 55)
    assert value() == 55 and len(changes) == 2
    assert window.pointer_capture_component is None
    if isinstance(slider, RangeSlider):
        assert slider.upper_value == 75

    # A viewport may collapse while it owns a drag. Its release must still
    # end capture, without guessing a coordinate from non-invertible geometry.
    pointer(PlatformEventKind.POINTER_DOWN, 55)
    assert window.pointer_capture_component is slider
    inner.visual_scale = 0.0
    pointer(PlatformEventKind.POINTER_MOVE, 65)
    pointer(PlatformEventKind.POINTER_UP, 65)
    assert value() == 55 and len(changes) == 2
    assert window.pointer_capture_component is None


@pytest.mark.parametrize("interval", [False, True])
@pytest.mark.parametrize("angle", [pi / 2, -pi / 4])
def test_slider_drag_inside_rotated_scroll_view(interval, angle):
    window = Window(width=500, height=400)
    window.scale = 2.0
    scroll = ScrollView(bounds=Rect(100, 100, 280, 180), content_width=380,
                        content_height=300, scroll_x=30, scroll_y=40)
    scroll.visual_scale = 0.8
    scroll.visual_offset = Point(10, -5)
    scroll.visual_rotation = angle
    bounds = Rect(45, 90, 218, 40)
    slider = (RangeSlider(bounds=bounds, lower_value=25, upper_value=75) if interval
              else Slider(bounds=bounds, value=25))
    scroll.add(slider)
    mount(window, scroll)
    changes = []
    slider.on("changed", changes.append)
    track = _node(window.scene, f"{slider.key}:track").bounds
    transform = _node(window.scene, scroll.key).transform

    def pointer(kind, value):
        point = transform.transform_point(Point(track.x + track.width * value / 100,
                                                track.y + track.height / 2))
        window._apply_platform_event(PlatformEvent(
            kind, NativeWindowHandle(1), x=point.x * 2, y=point.y * 2,
            button=PointerButton.LEFT,
        ))

    def value():
        return slider.lower_value if isinstance(slider, RangeSlider) else slider.value

    pointer(PlatformEventKind.POINTER_DOWN, 25)
    assert window.pointer_capture_component is slider
    assert value() == 25 and not changes
    pointer(PlatformEventKind.POINTER_MOVE, 45)
    assert value() == 45
    pointer(PlatformEventKind.POINTER_UP, 55)
    assert value() == 55 and len(changes) == 2
    assert window.pointer_capture_component is None
    if isinstance(slider, RangeSlider):
        assert slider.upper_value == 75


@pytest.mark.parametrize("interval", [False, True])
@pytest.mark.parametrize("outer_scale", [1.0, 0.75])
def test_slider_drag_inside_nested_rotated_scroll_views(interval, outer_scale):
    window = Window(width=600, height=500)
    window.scale = 2.0
    outer = ScrollView(bounds=Rect(150, 100, 340, 280), content_width=440,
                       content_height=400, scroll_x=30, scroll_y=40)
    inner = ScrollView(bounds=Rect(75, 100, 230, 160), content_width=300,
                       content_height=240, scroll_x=20, scroll_y=30)
    outer.visual_scale = outer_scale
    outer.visual_offset = Point(12, -8)
    outer.visual_rotation = -pi / 6
    inner.visual_scale = 0.8
    inner.visual_offset = Point(-6, 4)
    inner.visual_rotation = pi / 3
    bounds = Rect(35, 90, 198, 40)
    slider = (RangeSlider(bounds=bounds, lower_value=25, upper_value=75) if interval
              else Slider(bounds=bounds, value=25))
    inner.add(slider)
    outer.add(inner)
    mount(window, outer)
    changes = []
    slider.on("changed", changes.append)

    def viewport_transform(view):
        frame = view.bounds
        center = Point(frame.x + frame.width / 2, frame.y + frame.height / 2)
        offset = view.visual_offset
        return (
            Affine2D.translation(frame.x - view.scroll_x, frame.y - view.scroll_y)
            .then(Affine2D.uniform_scale(view.visual_scale, origin=center))
            .then(Affine2D.translation(offset.x, offset.y))
            .then(Affine2D.rotation(view.visual_rotation,
                                    origin=Point(center.x + offset.x, center.y + offset.y)))
        )

    # Derive the pointer independently of the compiled scene, then check the
    # actual render-space geometry and routed input against the same point.
    local_track = next(node.bounds for node in slider.build_scene_node().walk()
                       if node.key == f"{slider.key}:track")
    transform = viewport_transform(inner).then(viewport_transform(outer))

    def pointer(kind, value):
        fraction = value / 100
        point = transform.transform_point(Point(local_track.x + local_track.width * fraction,
                                                local_track.y + local_track.height / 2))
        scene = window.scene
        track = _node(scene, f"{slider.key}:track").bounds
        compiled = _node(scene, inner.key).transform.then(_node(scene, outer.key).transform)
        rendered = compiled.transform_point(Point(track.x + track.width * fraction,
                                                  track.y + track.height / 2))
        assert (rendered.x, rendered.y) == pytest.approx((point.x, point.y))
        window._apply_platform_event(PlatformEvent(
            kind, NativeWindowHandle(1), x=point.x * 2, y=point.y * 2,
            button=PointerButton.LEFT,
        ))

    def value():
        return slider.lower_value if isinstance(slider, RangeSlider) else slider.value

    pointer(PlatformEventKind.POINTER_DOWN, 25)
    assert window.pointer_capture_component is slider
    assert value() == 25 and not changes
    pointer(PlatformEventKind.POINTER_MOVE, 45)
    assert value() == 45
    pointer(PlatformEventKind.POINTER_UP, 55)
    assert value() == 55 and len(changes) == 2
    assert window.pointer_capture_component is None
    if isinstance(slider, RangeSlider):
        assert slider.upper_value == 75


def test_scroll_view_keyboard_navigation_rebuilds_scene_and_exposes_semantics() -> None:
    window = Window(width=420, height=280)
    root = Component("root")
    scroll = ScrollView(
        key="scroll",
        bounds=Rect(40.0, 40.0, 240.0, 120.0),
        content_width=360.0,
        content_height=520.0,
        accessible_name="Scrollable results",
    )
    root.add(scroll)
    runtime = mount(window, root)
    handle = NativeWindowHandle(1)
    initial_generation = runtime.generation

    window._apply_platform_event(
        PlatformEvent(
            PlatformEventKind.POINTER_DOWN,
            handle,
            x=260.0,
            y=70.0,
            button=PointerButton.LEFT,
        )
    )
    assert window.focused_component is scroll

    window._apply_platform_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=0x22)
    )

    assert scroll.scroll_y == 96.0
    assert runtime.generation == initial_generation + 1
    tree = build_accessibility_tree(root, focused=window.focused_component)
    assert tree is not None
    semantic = tree.find("scroll")
    assert semantic is not None
    assert semantic.focusable is True
    assert semantic.focused is True
    assert semantic.value == 96.0
    assert semantic.min_value == 0.0
    assert semantic.max_value == 400.0
    assert semantic.value_text == "vertical 96 of 400 DIPs; horizontal 0 of 120 DIPs"

    window._apply_platform_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=0x23)
    )
    assert scroll.scroll_x == 120.0
    assert scroll.scroll_y == 400.0

    window._apply_platform_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=0x24)
    )
    assert (scroll.scroll_x, scroll.scroll_y) == (0.0, 0.0)


@pytest.mark.parametrize("value", [float("inf"), float("-inf"), float("nan")])
def test_scroll_view_rejects_non_finite_scroll_values(value: float) -> None:
    scroll = ScrollView(bounds=Rect(0.0, 0.0, 100.0, 100.0), content_height=200.0)

    with pytest.raises(ValueError, match="scroll_y must be finite"):
        scroll.scroll_to(y=value)
