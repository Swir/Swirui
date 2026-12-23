"""The ordered renderer uses one sample per field. Portable consumers get every tile."""

import gc
from types import SimpleNamespace
from weakref import ref

import pytest

from swirui import FUTURE_DARK, FUTURE_LIGHT, App, ColorPicker, ColorPlane, Window, mount
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Color, NullRenderer, Point, Rect, WgpuRenderer
from swirui.rendering.scene import _ColorTile
from swirui.widgets import color_plane, compile_component_scene

BOX = Rect(12.5, 10, 364, 230)


def _plane():
    return ColorPlane(bounds=BOX, stacked=True, show_alpha=False, key="ink")


def _native():
    return WgpuRenderer(native_module=SimpleNamespace(supports_color_fields=True))


def test_mount_drag_and_ordered_payload_do_not_sample_the_fallback_grid(monkeypatch):
    samples = []
    original = color_plane._plane_colors

    def record(hue):
        samples.append(hue)
        return original(hue)

    monkeypatch.setattr(color_plane, "_plane_colors", record)
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window(width=420, height=270))
    plane = _plane()
    mount(window, plane)
    renderer = _native()
    with app:
        box = plane.plane_bounds()
        for kind, x in ((PlatformEventKind.POINTER_DOWN, .25),
                        (PlatformEventKind.POINTER_MOVE, .5),
                        (PlatformEventKind.POINTER_UP, .75)):
            window._apply_platform_event(PlatformEvent(
                kind, window.native_handle, x=box.x + x * box.width, y=box.y + .25 * box.height,
                button=PointerButton.LEFT,
            ))
            scene = window.scene
            assert not scene.has_affine_transforms
            assert scene.hit_test_xy(box.x + 5, box.y + 5).key == "ink"
            tiles = [n for n in scene.root._retained_children() if isinstance(n, _ColorTile)]
            assert len(tiles) == 2 and all(n.color_field for n in tiles)
            rectangles, _, _, paths, _ = renderer._ordered_payload(window, scene).payload
            fields = [r for batch in rectangles for r in batch if len(r) == 21]
            assert [r[17] for r in fields] == [1, 0] and not any(paths)
            assert fields[1][5:7] == pytest.approx((x, .75))
            assert not samples

        # Reading the same scene through an older renderer builds the portable paths once.
        legacy = WgpuRenderer(native_module=object())
        assert len(legacy._path_vertices(window)) == 6 * (128 + 24 * 16)
        assert len([node for node in scene.walk() if node.path]) == 128 + 24 * 16
        assert samples == [plane.channel_value("hue")]


@pytest.mark.parametrize("widget", [ColorPicker, ColorPlane])
def test_portable_color_snapshot_outlives_edits_and_does_not_retain_the_widget(widget):
    picker = widget(bounds=BOX, value=Color.from_hex("#53679AB4"), theme=FUTURE_DARK)
    expected = picker.build_scene_node().children
    old = picker.build_scene_node()
    compact = old._retained_children()
    handle = next(node for node in compact if node.key.endswith(":thumb:hue"))
    assert len(compact) < 32
    picker.set_hex("#F14A00")
    picker.bounds = Rect(10, 10, 192, 162)
    picker.theme = FUTURE_LIGHT
    obj = ref(picker)
    del picker
    gc.collect()
    assert obj() is None
    assert old.children == expected
    assert any(node is handle for node in old.children)
    assert all(node is not other for node, other in zip(old.children, expected, strict=True))
    assert any(":checker:alpha:" in n.key for n in old.children)


def test_visual_scale_and_translation_apply_once_to_tiles_and_handle():
    plane = _plane()
    before = plane.build_scene_node().children
    plane.visual_scale = .75
    plane.visual_offset = Point(21, 17)
    scene = compile_component_scene(plane, width=450, height=300)
    assert sum(isinstance(n, _ColorTile) for n in scene.root._retained_children()) == 2
    _native()._ordered_payload(Window(), scene)
    assert sum(isinstance(n, _ColorTile) for n in scene.root._retained_children()) == 2
    cx, cy = BOX.x + BOX.width / 2, BOX.y + BOX.height / 2
    for node, previous in zip(scene.root.children, before, strict=True):
        assert node.key == previous.key and node.fill == previous.fill
        b = previous.bounds
        assert node.bounds == Rect(
            cx + .75 * (b.x - cx) + 21, cy + .75 * (b.y - cy) + 17, b.width * .75, b.height * .75,
        )
        if previous.path:
            assert node.path.bounds.width == pytest.approx(previous.path.bounds.width * .75)


def test_affine_walk_materializes_the_full_grid():
    plane = _plane()
    plane.visual_rotation = .2
    rotated = compile_component_scene(plane, width=450, height=300)
    assert rotated.has_affine_transforms
    assert rotated.root._factory is not None
    assert len([n for n, *_ in rotated.walk_composited_affine() if n.path]) == 128 + 24 * 16
    assert rotated.root._factory is None


def test_disabled_and_empty_plane_keep_their_plain_fallback():
    plane = _plane()
    plane.enabled = False
    root = plane.build_scene_node()
    assert root._factory is None and not root.hit_testable
    assert not any(isinstance(n, _ColorTile) for n in root.children)
    assert any(n.key == "ink:field" for n in root.children)
    plane.enabled = True
    plane.bounds = Rect(0, 0, 10, 8)
    assert not plane.build_scene_node().children
