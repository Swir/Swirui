"""Check Orbit's live preview and keyboard controls without opening a native window."""

import sys
from pathlib import Path
from runpy import run_path

import pytest

import swirui as ui
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind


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
    names = {key: orbit[key].accessible_name for key in ("amount", "opacity", "palette")}
    press(orbit, "language", 0x24)  # Home selects English.
    assert orbit["language"].selected_index == 0 and orbit["title"].text != title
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
