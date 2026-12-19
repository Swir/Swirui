"""Cancelled slider interactions must not modify a stale target."""

import pytest

from swirui import Button, Component, RangeSlider, Slider, Window, mount, state_transaction
from swirui.platforms import (
    NativeWindowHandle,
    PlatformEvent,
    PlatformEventKind,
    PointerButton,
)
from swirui.rendering import Rect

_HANDLE = NativeWindowHandle(1)
_BOUNDS = Rect(20, 20, 218, 40)  # Track x=29..229, two pixels per step.


@pytest.fixture(params=[Slider, RangeSlider])
def slider(request):
    if request.param is Slider:
        return Slider(bounds=_BOUNDS, value=25)
    return RangeSlider(bounds=_BOUNDS, lower_value=25, upper_value=75)


def value(slider):
    return slider.value if isinstance(slider, Slider) else slider.lower_value


def setup_controls(slider):
    window = Window(width=420, height=180)
    ancestor = Component().add(slider)
    other = Button("Other", bounds=Rect(20, 80, 250, 44))
    mount(window, Component().add(ancestor, other))
    changes = []
    slider.on("changed", lambda _: changes.append(value(slider)))
    return window, ancestor, other, changes


def pointer(kind, x):
    return PlatformEvent(kind, _HANDLE, x=x, y=40, button=PointerButton.LEFT)


@pytest.mark.parametrize("attribute", ["enabled", "visible"])
@pytest.mark.parametrize("focusable", [True, False])
def test_unavailable_ancestor_ends_drag_even_without_focus(slider, attribute, focusable):
    slider.focusable = focusable
    window, ancestor, other, changes = setup_controls(slider)
    window.focus_component(other)
    lost = []
    slider.on("pointer_capture_lost", lost.append)
    window._apply_platform_event(pointer(PlatformEventKind.POINTER_DOWN, 79))
    assert window.pointer_capture_component is slider
    assert window.focused_component is (slider if focusable else other)
    setattr(other, attribute, False)
    assert window.pointer_capture_component is slider and not lost
    scenes = []
    window.on("scene_changed", lambda _: scenes.append(window.pointer_capture_component))
    with state_transaction():
        setattr(ancestor, attribute, False)
        assert window.pointer_capture_component is None and len(lost) == 1
        setattr(ancestor, attribute, True)
    assert scenes == [None]
    window._apply_platform_event(pointer(PlatformEventKind.POINTER_MOVE, 139))
    window._apply_platform_event(pointer(PlatformEventKind.POINTER_UP, 159))
    assert not changes and len(lost) == 1
    window._apply_platform_event(pointer(PlatformEventKind.POINTER_DOWN, 79))
    window._apply_platform_event(pointer(PlatformEventKind.POINTER_UP, 99))
    assert changes == [35] and len(lost) == 2


def test_cancellation_during_capture_keeps_replacement_owner(slider):
    window, ancestor, other, changes = setup_controls(slider)
    slider.on("pointer_capture_gained", lambda _: ancestor.set_visible(False))
    slider.on("pointer_capture_lost", lambda _: window.capture_pointer(other))
    window._apply_platform_event(pointer(PlatformEventKind.POINTER_DOWN, 139))
    assert window.pointer_capture_component is other
    assert not changes


@pytest.mark.parametrize("interrupt", ["prevent", "redirect", "disable", "hide", "detach"])
@pytest.mark.parametrize("keyboard", [True, False])
def test_capture_handler_can_cancel_or_invalidate_slider_target(slider, interrupt, keyboard):
    window, ancestor, other, changes = setup_controls(slider)
    window.focus_component(slider)

    def interrupt_input(event):
        if interrupt == "prevent":
            event.prevent_default()
        elif interrupt == "redirect":
            window.focus_component(other)
        elif interrupt == "disable":
            ancestor.enabled = False
        elif interrupt == "hide":
            ancestor.visible = False
        else:
            ancestor.remove(slider)

    if keyboard:
        event = PlatformEvent(PlatformEventKind.KEY_DOWN, _HANDLE, key_code=0x27)
    else:
        event = pointer(PlatformEventKind.POINTER_DOWN, 99)
    ancestor.on(event.kind.value, interrupt_input, capture=True)
    window._apply_platform_event(event)
    assert window.pointer_capture_component is None and not changes
    if interrupt == "detach":
        ancestor.add(slider)
    if not keyboard:
        window._apply_platform_event(pointer(PlatformEventKind.POINTER_MOVE, 139))
        assert not changes


@pytest.mark.parametrize("prevent_move", [False, True])
def test_prevented_release_ends_drag_at_last_accepted_value(slider, prevent_move):
    window, ancestor, _, changes = setup_controls(slider)
    window._apply_platform_event(pointer(PlatformEventKind.POINTER_DOWN, 79))
    if prevent_move:
        ancestor.on("pointer_move", lambda event: event.prevent_default(), capture=True)
    window._apply_platform_event(pointer(PlatformEventKind.POINTER_MOVE, 139))
    expected = [] if prevent_move else [55]
    assert window.pointer_capture_component is slider and changes == expected
    ancestor.on("pointer_up", lambda event: event.prevent_default(), capture=True)
    window._apply_platform_event(pointer(PlatformEventKind.POINTER_UP, 159))
    assert window.pointer_capture_component is None and changes == expected


def test_direct_input_without_window_still_adjusts_slider(slider):
    slider.emit("pointer_down", event=pointer(PlatformEventKind.POINTER_DOWN, 79),
                component_path=(slider,))
    slider.emit("pointer_up", event=pointer(PlatformEventKind.POINTER_UP, 99))
    assert value(slider) == 35
    slider.emit("key_down", event=PlatformEvent(PlatformEventKind.KEY_DOWN, _HANDLE, key_code=0x27))
    assert value(slider) == 36
