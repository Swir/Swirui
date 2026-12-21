"""Exercise the shipped example without creating a desktop window."""

import sys
from pathlib import Path
from runpy import run_path

import pytest

from swirui import App
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind


def test_range_demo_eases_jumps_and_tracks_repeating_keys(monkeypatch):
    example = Path(__file__).parents[1] / "examples" / "range_progress_demo.py"
    monkeypatch.setattr(sys, "argv", [str(example)])
    monkeypatch.setattr("swirui.app.create_platform_backend", NullPlatformBackend)
    monkeypatch.setattr(App, "run", lambda self: 0)
    demo = run_path(str(example))
    clock, window, volume = demo["clock"], demo["window"], demo["volume"]
    bar, ring = demo["progress"], demo["ring"]

    def press(key):
        for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
            window._apply_platform_event(PlatformEvent(kind, window.native_handle, key_code=key))

    def check(fraction):
        assert ring.build_scene_node().children[0].ring[3] == pytest.approx(fraction)
        fill = bar.build_scene_node().children
        width = fill[0].bounds.width if fill else 0
        assert width == pytest.approx(fraction * bar.bounds.width)

    with demo["app"]:
        window.focus_component(volume)
        press(0x23)  # End
        assert volume.value == ring.value == bar.value == 100
        assert demo["progress_value"].text == "100%"
        check(.42)
        clock.tick(demo["root"].theme.motion_duration / 2)
        check(.71)
        for key in [0x25] * 15 + [0x22] * 5:  # Left, then Page Down
            press(key)
            assert clock.active_count == 0
            check(volume.value / 100)
        assert volume.value == 35
        press(0x24)  # Home
        assert clock.active_count == 2
        demo["reduced"].checked = True
        check(0)
        press(0x23)
        check(1)
        assert clock.active_count == 0
    assert clock.disposed
