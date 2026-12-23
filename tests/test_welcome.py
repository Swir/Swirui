"""Drive the starter with keyboard events while its animation clock is still alive."""

import sys
from pathlib import Path
from runpy import run_path

import pytest

import swirui as ui
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind
from swirui.rendering import Color, NullRenderer

SPACE, END, HOME = 0x20, 0x23, 0x24


def _launch(monkeypatch, exercise, *options):
    script = Path(__file__).parents[1] / "examples" / "welcome.py"

    def run(app):
        # The example disposes its clock immediately after App.run returns.
        with app:
            exercise(vars(sys.modules["__main__"]))

    monkeypatch.setattr("swirui.app.create_platform_backend", NullPlatformBackend)
    monkeypatch.setattr("swirui.app.create_renderer", lambda config: NullRenderer())
    monkeypatch.setattr(ui.App, "run", run)
    monkeypatch.setattr(sys, "argv", [str(script), *options])
    demo = run_path(str(script), run_name="__main__")
    assert demo["clock"].disposed


def _press(demo, control, key=SPACE):
    window = demo["window"]
    window.focus_component(control)
    for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
        window._apply_platform_event(PlatformEvent(kind, window.native_handle, key_code=key))


def test_default_polish_palette_and_light_theme_survive_translation(monkeypatch):
    def exercise(d):
        assert d["headline"].text == "Witaj w Studiu"
        assert d["palette"].labels == ("Irys", "Laguna", "Koral")
        assert d["language"].accessible_name == "Język"
        _press(d, d["palette"], END)
        _press(d, d["light"])
        theme = d["root"].theme
        assert theme.palette.accent == "#FF9B75"
        assert d["loop"].secondary == Color.from_srgb_hex("#DB3998")
        assert d["light"].checked and theme.palette.canvas == "#EEF2FA"
        _press(d, d["language"], END)
        assert d["language"].accessible_name == "Language"
        assert d["palette"].accessible_name == "Color palette"
        assert d["name"].text == "Coral" and d["palette"].selected_index == 2
        assert d["light"].text == "Light theme" and d["light"].checked
        assert d["root"].theme == theme

    _launch(monkeypatch, exercise)


def test_project_progress_focus_and_preferences_survive_round_trip(monkeypatch):
    def exercise(d):
        assert d["headline"].text == "Welcome to Studio"
        _press(d, d["palette"], END)
        _press(d, d["reduced"])
        _press(d, d["forward"])
        first, second, third = d["checks"]
        assert d["window"].focused_component is first
        assert d["headline"].text == "My project" and d["forward"].text == "Edit appearance"
        assert all(c.visible for c in (*d["checks"], d["bar"]))
        assert not any(d[k].visible for k in ("palette", "light", "reduced"))
        _press(d, second)
        assert d["bar"].value == 1 and d["sub"].text.endswith("1 / 3")
        _press(d, d["language"], HOME)
        assert second.checked and second.text == "Zbuduj prototyp"
        assert d["bar"].accessible_name == "Ukończone zadania"
        _press(d, d["forward"])
        assert d["window"].focused_component is d["palette"]
        assert d["name"].text == "Koral" and d["reduced"].checked
        assert d["root"].theme.reduced_motion
        assert not any(c.visible for c in (*d["checks"], d["bar"]))
        _press(d, d["forward"])
        assert [c.checked for c in d["checks"]] == [False, True, False]
        _press(d, first)
        _press(d, third)
        assert d["sub"].text == "Wszystkie zadania ukończone" and d["bar"].progress == 1
        _press(d, d["language"], END)
        assert d["sub"].text == "All tasks complete"
        _press(d, second)
        assert d["sub"].text.endswith("2 / 3") and d["bar"].value == 2

    _launch(monkeypatch, exercise, "--lang", "en")


def test_reduced_motion_startup_and_toggle_settle_the_loop(monkeypatch):
    def exercise(d):
        loop, clock = d["loop"], d["clock"]
        assert d["reduced"].checked and loop.effective_theme.reduced_motion
        start = loop.phase
        _press(d, d["turn"])
        assert loop.phase == pytest.approx(start + .25)
        _press(d, d["reduced"])
        _press(d, d["turn"])
        clock.tick(.8)
        assert loop.phase == pytest.approx(start + .375)
        _press(d, d["reduced"])
        assert loop.phase == pytest.approx(start + .5)
        clock.tick(2)
        assert loop.phase == pytest.approx(start + .5)

    _launch(monkeypatch, exercise, "--reduced-motion")
