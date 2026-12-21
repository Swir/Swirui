"""Exercise the shipped material example without starting a desktop loop."""

import sys
from pathlib import Path
from runpy import run_path

import pytest

from swirui import App
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton


def load_studio(monkeypatch, *args):
    example = Path(__file__).parents[1] / "examples" / "silk_studio.py"
    monkeypatch.setattr(sys, "argv", [str(example), *args])
    monkeypatch.setattr("swirui.app.create_platform_backend", NullPlatformBackend)
    monkeypatch.setattr(App, "run", lambda self: 0)
    return run_path(str(example))


def test_silk_studio_reverses_from_current_position_and_respects_reduced_motion(monkeypatch):
    demo = load_studio(monkeypatch, "--accent", "23a477")
    clock, root = demo["clock"], demo["root"]
    sweep = demo["sweep"]

    def check(value):
        assert demo["position"].value == value
        assert demo["percent"].text == f"{value:g}%"
        assert demo["ribbon"].glint_position == pytest.approx(value / 100)

    with demo["app"]:
        check(27)
        assert root.theme.palette.accent == demo["color_code"].text == "#23A477"
        sweep.emit("click")
        clock.tick(.7)
        check(63.5)
        sweep.emit("click")
        assert clock.active_count == 1
        check(63.5)
        clock.tick(.5)
        assert 0 < demo["position"].value < 63.5
        root.find("Iris").emit("click")
        demo["light"].checked = True
        assert root.theme.palette.accent == demo["color_code"].text == "#A496FF"
        assert clock.active_count == 1
        demo["reduced"].checked = True
        assert root.theme.reduced_motion and not clock.active_count
        check(0)
        sweep.emit("click")
        assert not clock.active_count
        check(100)
        root.find("Base").emit("click")
        assert root.theme.palette.accent == "#23A477"
    assert clock.disposed


def test_lens_keeps_its_settings_without_interrupting_the_sweep(monkeypatch):
    demo = load_studio(monkeypatch, "--lens")
    lens, blur, clock = demo["lens"], demo["blur"], demo["clock"]
    with demo["app"]:
        assert lens.visible and blur.visible and not demo["fold"].visible
        assert lens.style.kind == "glass" and lens.style.blur_radius == 28
        demo["sweep"].emit("click")
        clock.tick(.7)
        blur.value = 64
        demo["acrylic"].checked = True
        demo["light"].checked = True
        assert clock.active_count == 1
        assert lens.style.kind == "acrylic" and lens.style.blur_radius == 64
        assert demo["radius"].text == "64"
        demo["show_lens"].checked = False
        assert not lens.visible and not blur.visible and demo["fold"].visible
        assert not any(node.key.startswith("lens:") for node in demo["window"].scene.walk())
        demo["show_lens"].checked = True
        assert lens.style.kind == "acrylic" and lens.style.blur_radius == 64
        blur.value = 0
        assert lens.style.blur_radius == 1
        clock.tick(.7)
        assert demo["position"].value == 100


def test_grabbing_the_current_slider_position_cancels_an_active_sweep(monkeypatch):
    demo = load_studio(monkeypatch)
    window, clock = demo["window"], demo["clock"]
    with demo["app"]:
        demo["sweep"].emit("click")
        clock.tick(.7)
        thumb = next(node for node in window.scene.walk() if node.key == "highlight:thumb")
        for kind in (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_UP):
            window._apply_platform_event(PlatformEvent(
                kind, window.native_handle, button=PointerButton.LEFT,
                x=thumb.bounds.x + thumb.bounds.width / 2,
                y=thumb.bounds.y + thumb.bounds.height / 2,
            ))
        assert not clock.active_count
        clock.tick(2)
        assert demo["position"].value == 63.5
        demo["sweep"].emit("click")
        clock.tick(.1)
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, window.native_handle, key_code=0x24,
        ))
        assert not clock.active_count and demo["position"].value == 0


def test_silk_studio_rejects_translucent_accent_before_startup(monkeypatch):
    with pytest.raises(SystemExit) as exc:
        load_studio(monkeypatch, "--accent", "12345678")
    assert exc.value.code == 2
