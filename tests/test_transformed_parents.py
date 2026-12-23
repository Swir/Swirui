"""Verify routed pointer positions against independently calculated scene positions."""

from math import pi

import pytest

from swirui import Button, Modal, Panel, ScrollView, SplitView, Window, mount
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Point, Rect


def _pointer(window, kind, x, y):
    window._apply_platform_event(
        PlatformEvent(kind, NativeWindowHandle(1), x=x * window.scale, y=y * window.scale,
                      button=PointerButton.LEFT)
    )


def test_panel_in_scroller_routes_each_phase_in_its_own_space():
    window = Window(width=600, height=500)
    view = ScrollView(bounds=Rect(80, 40, 300, 300), content_width=420,
                      content_height=420, scroll_x=30, scroll_y=25)
    view.visual_scale = 2
    view.visual_rotation = -pi / 2
    view.visual_offset = Point(-5, 10)
    panel = Panel(bounds=Rect(40, 40, 200, 200))
    panel.visual_scale = 0.5
    panel.visual_rotation = pi / 2
    panel.visual_offset = Point(20, -10)
    button = Button("OK", bounds=Rect(60, 100, 60, 40))
    panel.add(button)
    view.add(panel)
    mount(window, view)
    window._set_scale(1.5)
    positions = []

    def record(event):
        local, raw = event.data["event"], event.data["window_event"]
        positions.append((local.x, local.y, raw.x, raw.y))

    panel.on("pointer_move", record, capture=True)
    button.on("pointer_move", record)
    panel.on("pointer_move", record)
    # The button center (90, 120) maps to (170, 105) then (85, 220).
    _pointer(window, PlatformEventKind.POINTER_MOVE, 85, 220)
    assert len(positions) == 3
    assert positions[0] == positions[2] == pytest.approx((170, 105, 85, 220))
    assert positions[1] == pytest.approx((90, 120, 85, 220))


def test_rotated_pane_inside_shifted_modal_keeps_rotation_centers_and_backdrop_aligned():
    window = Window(width=900, height=600)
    button = Button("OK", bounds=Rect(68, 110, 60, 40))
    pane = Panel(bounds=Rect(0, 0, 196, 360))
    pane.visual_rotation = pi / 2
    pane.add(button)
    split = SplitView(bounds=Rect(0, 0, 400, 360), first=Panel(bounds=pane.bounds), second=pane)
    split.visual_rotation = -pi / 2
    split.visual_scale = 0.75
    split.visual_offset = Point(6, 12)
    modal = Modal(bounds=Rect(0, 0, 900, 600), dialog_bounds=Rect(100, 80, 400, 360),
                  content=split)
    modal.visual_offset = Point(400, 10)
    mount(window, modal)
    positions = []
    button.on("pointer_down", lambda e: positions.append((e.data["event"].x, e.data["event"].y)))
    # (98, 130) rotates to (148, 180) in the second pane and (206, 78) in the dialog.
    _pointer(window, PlatformEventKind.POINTER_DOWN, 706, 168)
    assert len(positions) == 1 and positions[0] == pytest.approx((98, 130))
    assert modal.is_open
    _pointer(window, PlatformEventKind.POINTER_UP, 706, 168)
    _pointer(window, PlatformEventKind.POINTER_DOWN, 450, 180)
    assert not modal.is_open


def test_scaled_rotated_split_divider_tracks_the_pointer_in_its_own_axis():
    window = Window(width=600, height=500)
    split = SplitView(bounds=Rect(96, 120, 408, 160), divider_size=8)
    split.visual_rotation = pi / 2
    split.visual_scale = .75
    mount(window, split)
    _pointer(window, PlatformEventKind.POINTER_DOWN, 300, 200)
    assert window.pointer_capture_component is split
    _pointer(window, PlatformEventKind.POINTER_MOVE, 300, 275)
    assert split.split_ratio == pytest.approx(.75)
    _pointer(window, PlatformEventKind.POINTER_UP, 300, 125)
    assert split.split_ratio == pytest.approx(.25)
    assert window.pointer_capture_component is None


def test_partial_pointer_coordinates_only_survive_invertible_independent_axes():
    panel = Panel(bounds=Rect(10, 20, 100, 80))
    event = PlatformEvent(PlatformEventKind.POINTER_MOVE, NativeWindowHandle(1), x=85, shift=True)
    assert panel._map_descendant_pointer_event(event) is event
    panel.visual_offset = Point(5, -4)
    panel.visual_scale = 2
    local = panel._map_descendant_pointer_event(event)
    assert (local.x, local.y, local.shift) == (70, None, True)
    panel.visual_rotation = pi / 4
    local = panel._map_descendant_pointer_event(event)
    assert local.x is local.y is None
    panel.visual_rotation = 0
    panel.visual_scale = 0
    local = panel._map_descendant_pointer_event(event)
    assert local.x is local.y is None
