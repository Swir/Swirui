"""Check Orbit's live preview and keyboard controls without opening a native window."""

import sys
from pathlib import Path
from runpy import run_path

import pytest

import swirui as ui
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton


@pytest.fixture
def orbit(monkeypatch, request):
    script = Path(__file__).parents[1] / "examples" / "orbit.py"
    monkeypatch.setattr("swirui.app.create_platform_backend", NullPlatformBackend)
    monkeypatch.setattr(ui.App, "run", lambda self: 0)
    monkeypatch.setattr(sys, "argv", [str(script), "--lang", getattr(request, "param", "en")])
    demo = run_path(str(script))
    with demo["app"]:
        yield demo


def press(demo, control, code):
    window = demo["window"]
    window.focus_component(demo[control])
    for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
        window._apply_platform_event(PlatformEvent(kind, window.native_handle, key_code=code))


@pytest.mark.parametrize("size", [(1024, 620), (900, 560)])
def test_ring_drag_and_keyboard_update_both_progress_readouts(orbit, size):
    window, ring = orbit["window"], orbit["ring"]
    window.resize(*size)
    box = ring.bounds
    x, y = box.x + box.width / 2, box.y + box.height / 2
    radius = (min(box.width, box.height) - ring.thickness) / 2

    def pointer(kind, px, py):
        window._apply_platform_event(PlatformEvent(
            kind, window.native_handle, x=px * window.scale, y=py * window.scale,
            button=PointerButton.LEFT,
        ))

    def check_progress(value):
        assert ring.value == orbit["amount"].value == value
        assert orbit["percent"].text == orbit["amount_value"].text == f"{value}%"

    pointer(PlatformEventKind.POINTER_DOWN, x + radius, y)
    check_progress(25)
    assert window.pointer_capture_component is ring
    pointer(PlatformEventKind.POINTER_MOVE, x, y + radius)
    check_progress(50)
    pointer(PlatformEventKind.POINTER_UP, x, y + radius)
    assert window.pointer_capture_component is None and window.focused_component is ring
    press(orbit, "ring", 0x27)  # Right
    check_progress(51)
    ramp = ring.sweep_stops
    press(orbit, "language", 0x23)  # End selects Polish.
    press(orbit, "palette", 0x27)
    press(orbit, "smooth", 0x20)
    assert orbit["language"].selected_index == 1 and not ring.smooth_sweep
    assert ramp != ring.sweep_stops == orbit["amount"].fill_gradient.stops
    check_progress(51)


@pytest.mark.parametrize("control", ["amount", "opacity"])
def test_shift_scrubs_glass_handles_without_jumping_on_release(orbit, control):
    window, slider, ring = orbit["window"], orbit[control], orbit["ring"]
    assert slider.glass_thumb and "Shift" in slider.accessible_description
    slider.value = 50
    b = slider.bounds
    x, y = b.x + b.width / 2, b.y + b.height / 2
    dx = (b.width - 26) / 5
    for kind, px, shift in ((PlatformEventKind.POINTER_DOWN, x, False),
                            (PlatformEventKind.POINTER_MOVE, x + dx, True),
                            (PlatformEventKind.POINTER_UP, x + dx, False)):
        window._apply_platform_event(PlatformEvent(
            kind, window.native_handle, x=px * window.scale, y=y * window.scale,
            button=PointerButton.LEFT, shift=shift,
        ))
    assert slider.value == 52 and window.pointer_capture_component is None
    assert orbit[control + "_value"].text == "52%"
    if control == "amount":
        assert ring.value == 52 and orbit["percent"].text == "52%"
    else:
        assert ring.track_opacity == pytest.approx(.52)


def test_keyboard_edits_keep_the_ring_and_slider_in_sync(orbit):
    ring, amount = orbit["ring"], orbit["amount"]
    assert ring.value == amount.value == 78 and orbit["percent"].text == "78%"
    assert ring.track_opacity == pytest.approx(.28)
    assert ring.smooth_sweep and orbit["smooth"].checked
    assert ring.sweep_stops == amount.fill_gradient.stops
    press(orbit, "amount", 0x23)  # End
    assert ring.value == 100 and orbit["percent"].text == "100%"
    press(orbit, "opacity", 0x24)  # Home
    assert ring.track_opacity == 0
    press(orbit, "smooth", 0x20)  # Space
    assert not ring.smooth_sweep and not orbit["smooth"].checked
    ramps = [ring.sweep_stops]
    for index in (1, 2):
        press(orbit, "palette", 0x27)  # Right
        assert orbit["palette"].selected_index == index
        assert ring.sweep_stops == amount.fill_gradient.stops
        assert ring.sweep_stops not in ramps
        ramps.append(ring.sweep_stops)
        assert ring.value == 100 and ring.track_opacity == 0 and not ring.smooth_sweep
    press(orbit, "smooth", 0x20)
    assert ring.smooth_sweep and ring.sweep_stops == ramps[-1]


@pytest.mark.parametrize("orbit", ["pl"], indirect=True)
def test_switching_language_preserves_edits_and_translates_accessible_names(orbit):
    assert orbit["language"].selected_index == 1
    orbit["amount"].value = 61
    orbit["opacity"].value = 42
    orbit["palette"].selected_index = 2
    ring = orbit["ring"]
    ramp = ring.sweep_stops
    title = orbit["title"].text
    names = {key: orbit[key].accessible_name for key in ("amount", "ring", "opacity", "palette")}
    assert names["ring"] != names["amount"]
    press(orbit, "language", 0x24)  # Home selects English.
    assert orbit["language"].selected_index == 0 and orbit["title"].text != title
    assert ring.accessible_description == orbit["hint"].text
    assert "Shift" in ring.accessible_description
    for key, name in names.items():
        translated = orbit[key].accessible_name
        assert translated and name and translated != name
    assert ring.value == 61 and orbit["percent"].text == "61%"
    assert ring.track_opacity == pytest.approx(.42)
    assert orbit["palette"].selected_index == 2 and ring.sweep_stops == ramp


def test_minimum_window_keeps_controls_and_help_inside_the_viewport(orbit):
    window = orbit["window"]
    window.resize(900, 560)
    card = orbit["card"].bounds
    hint = orbit["hint"].bounds
    assert orbit["ring"].bounds.right < card.x < card.right < window.width
    assert orbit["language"].bounds.bottom < card.y < card.bottom < hint.y
    assert hint.bottom <= window.height
    assert orbit["ribbon"].bounds.bottom < hint.y
