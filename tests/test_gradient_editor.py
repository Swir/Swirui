"""Public editing operations are lossless until a color or its position is changed."""

from dataclasses import replace

import pytest

from swirui import ButtonStyle, GradientEditor
from swirui.rendering import Color, Rect
from swirui.widgets import GradientEditor as WidgetEditor

BOX = Rect(16, 8, 424, 56)
INK = ButtonStyle(("#010203A1", "#CC8099", "#FEFF0C"), angle=111, gloss=.612)
BW = ButtonStyle(("#000000", "#FFFFFF"))


def test_insert_samples_linear_light_and_keeps_authored_paint():
    assert WidgetEditor is GradientEditor
    editor = GradientEditor(BW, bounds=BOX)
    assert editor.insert_stop()
    assert editor.selected_color == "#BCBCBC" and editor.selected_offset == .5
    assert editor.selected_index == 1
    assert not editor.insert_stop(.5)
    assert editor.remove_stop()
    assert editor.value.gradient == BW.gradient and not editor.remove_stop()
    editor.value = INK
    assert editor.insert_stop(.72, "#780AFF50")
    assert editor.value == replace(
        INK, offsets=(0, .5, .72, 1), colors=(*INK.colors[:2], "#780AFF50", INK.colors[2])
    )
    editor.selected_offset = .71
    assert editor.selected_offset == .71
    editor.selected_color = "#DEFE88"
    assert editor.value.colors[2] == "#DEFE88"
    assert editor.selected_index == 2
    editor.value = BW
    assert editor.selected_index == 1


def test_rejected_edits_leave_the_last_good_value_and_emit_nothing():
    editor = GradientEditor(INK, bounds=BOX, selected_index=1)
    updates = []
    editor.on("changed", updates.append)
    editor.on("selection_changed", updates.append)
    for bad in [True, -1, 3, .5]:
        with pytest.raises(ValueError):
            editor.selected_index = bad
    for bad in [float("nan"), False, 1.1, -.1]:
        with pytest.raises(ValueError):
            editor.insert_stop(bad)
    for bad in [0, 1, float("inf")]:
        with pytest.raises(ValueError):
            editor.selected_offset = bad
    with pytest.raises(ValueError):
        editor.selected_color = "not hex"
    with pytest.raises(ValueError):
        editor.value = ButtonStyle()
    with pytest.raises(TypeError):
        GradientEditor(None, bounds=BOX)
    editor.selected_offset = .5
    assert not updates and editor.value is INK and editor.value.offsets is None


def test_crowded_rail_keeps_the_selected_color_on_top_and_stays_inside():
    editor = GradientEditor(INK, bounds=BOX)
    for _ in range(29):
        assert editor.insert_stop()
    assert len(editor.value.colors) == 32 and not editor.insert_stop()
    for bounds in (BOX, Rect(0, 0, 120, 18), Rect(1, 1, 7, 8), Rect(0, 0, 0, 0)):
        editor.bounds = bounds
        scene = editor.build_scene_node()
        if bounds.width:
            active = max(scene.children, key=lambda n: n.z_index)
            assert active.fill == Color.from_srgb_hex(editor.selected_color)
        for child in scene.children:
            assert not child.hit_testable
            assert bounds.x <= child.bounds.x <= child.bounds.right <= bounds.right
            assert bounds.y <= child.bounds.y <= child.bounds.bottom <= bounds.bottom


def test_dense_handles_expose_the_gradient_and_keep_the_selected_stop_distinct():
    style = ButtonStyle(tuple(f"#6245{i:02X}" for i in range(32)))
    editor = GradientEditor(style, bounds=Rect(0, 0, 380, 52), selected_index=14)
    scene = editor.build_scene_node()
    marks = [n for n in scene.children if n.z_index >= 2]
    assert len(marks) == 31 * 2 + 4
    active = max(marks, key=lambda n: n.z_index)
    assert active.fill == Color.from_srgb_hex(style.colors[14])
    assert active.bounds.height > editor.track_height > active.bounds.width
    assert all(mark.bounds.width <= 7 for mark in marks if mark.z_index < 6)
    editor.value = replace(INK, offsets=(0., .01, 1.))
    editor.selected_index = 0
    scene = editor.build_scene_node()
    isolated = [n for n in scene.children if n.bounds.x > 330]
    assert len(isolated) == 4 and max(n.bounds.width for n in isolated) > 20


def test_all_srgb_and_alpha_bytes_round_trip():
    for level in range(256):
        code = f"#{level:02X}{255-level:02X}09"
        if level != 255:
            code += f"{level:02X}"
        assert Color.from_srgb_hex(code).to_srgb_hex() == code
