"""Check wheel packing and compatibility without a native window."""

from types import SimpleNamespace

import pytest

from swirui import ColorPlane, ColorWheel, Panel, Window
from swirui.rendering import Color, Point, Rect, Scene, SceneNode, SceneNodeKind, WgpuRenderer
from swirui.widgets import compile_component_scene


def _payload(window, scene, **capabilities):
    renderer = WgpuRenderer(native_module=SimpleNamespace(**capabilities))
    rectangles, _, _, paths, _ = renderer._ordered_payload(window, scene).payload
    fields = [r for batch in rectangles for r in batch if len(r) == 21]
    return fields, sum(map(len, paths))


def test_partial_clip_retains_the_scaled_disc_center_radius_and_hsv():
    picker = ColorWheel(bounds=Rect(20, 18, 280, 360), value=Color(0.4, 0.8, 0.4, 0.25))
    b = picker.wheel_bounds()
    clip = Rect(b.x + 0.6 * b.width, b.y + 0.3 * b.height, 30, 22)
    root = SceneNode("clip", SceneNodeKind.GROUP, clip, clip_to_bounds=True, opacity=0.5)
    scene = Scene(340, 400, root.add(picker.build_scene_node()))
    window = Window()
    window._set_scale(1.5)
    fields, vertices = _payload(
        window, scene, supports_color_fields=True, supports_color_wheel=True
    )
    assert vertices == 0
    (record,) = fields
    assert record[:4] == pytest.approx([1.5 * n for n in (b.x, b.y, b.width, b.height)])
    assert record[4:8] == pytest.approx((1 / 3, 0.5, 0.8, 1))
    edges = (clip.x, clip.y, clip.right, clip.bottom)
    assert record[12:16] == pytest.approx([1.5 * n for n in edges])
    assert record[16:] == (0.5, 6, 0, 0, 1.25)


def test_old_color_field_backend_only_expands_the_wheel_in_a_mixed_scene():
    root = Panel(bounds=Rect(0, 0, 660, 400))
    wheel = ColorWheel(key="ink", bounds=Rect(20, 20, 280, 340), show_alpha=False)
    wheel.visual_scale = 0.75
    wheel.visual_offset = Point(7, 12)
    plane = ColorPlane(bounds=Rect(340, 20, 280, 340), stacked=True, show_alpha=False)
    root.add(wheel, plane)
    scene = compile_component_scene(root, width=660, height=400)
    window = Window()
    children = {node.key: node for node in scene.root.children}
    disc_group, plane_group = children[wheel.key], children[plane.key]
    assert disc_group._factory is not None
    fields, vertices = _payload(window, scene, supports_color_fields=True)
    assert sorted(r[17] for r in fields) == [0, 1, 3]
    assert disc_group._factory is None and plane_group._factory is not None
    wedges = [n for n in scene.walk() if n.key.startswith("ink:wheel:") and n.path]
    assert len(wedges) > 1
    assert vertices == 3 * sum(len(n.path.triangulate()) for n in wedges)

    # Reading the expanded scene on a new backend must still emit just one disc.
    fields, vertices = _payload(
        window, scene, supports_color_fields=True, supports_color_wheel=True
    )
    assert sorted(r[17] for r in fields) == [0, 1, 3, 6]
    assert vertices == 0
    (disc,) = (r for r in fields if r[17] == 6)
    b = wheel.wheel_bounds()
    x = 160 + 0.75 * (b.x - 160) + 7
    y = 190 + 0.75 * (b.y - 190) + 12
    assert disc[:4] == pytest.approx((x, y, 0.75 * b.width, 0.75 * b.height))
