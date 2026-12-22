"""Exercise the Chroma example with headless window input."""

import sys
from pathlib import Path
from runpy import run_path

import pytest

import swirui as ui
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import NullRenderer


@pytest.fixture
def mixer(monkeypatch, request):
    script = Path(__file__).parents[1] / "examples" / "chroma_mixer.py"
    monkeypatch.setattr("swirui.app.create_platform_backend", NullPlatformBackend)
    monkeypatch.setattr("swirui.app.create_renderer", lambda config: NullRenderer())
    monkeypatch.setattr(ui.App, "run", lambda self: 0)
    monkeypatch.setattr(sys, "argv", [str(script), "--lang", getattr(request, "param", "en")])
    demo = run_path(str(script))
    with demo["app"]:
        yield demo


def press(mixer, control, code):
    window = mixer["window"]
    window.focus_component(control)
    for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
        window._apply_platform_event(PlatformEvent(kind, window.native_handle, key_code=code))


def check_color(mixer, expected):
    rgb = bytes.fromhex(expected[1:])
    theme = mixer["root"].theme
    assert [s.value for s in mixer["sliders"]] == list(rgb)
    assert [n.text for n in mixer["numbers"]] == list(map(str, rgb))
    assert mixer["code"].text == theme.palette.accent == expected
    assert mixer["preview"].background == theme.surface_color("accent")
    for swatch in mixer["swatches"]:
        assert swatch.selected == (swatch.hex_value == expected)


def test_keyboard_endpoints_and_preset_recolor_the_preview(mixer):
    for key, expected in ((0x24, "#000000"), (0x23, "#FFFFFF")):  # Home, End
        for slider in mixer["sliders"]:
            press(mixer, slider, key)
        check_color(mixer, expected)
    press(mixer, mixer["swatches"][0], 0x20)  # Space
    check_color(mixer, mixer["PRESETS"][0])


@pytest.mark.parametrize("mixer", ["pl"], indirect=True)
def test_language_switch_preserves_channel_edits_and_translates_labels(mixer):
    edited = "#00" + mixer["code"].text[3:]
    press(mixer, mixer["sliders"][0], 0x24)

    def check_labels(labels):
        assert [n.text for n in mixer["names"]] == labels
        assert [s.accessible_name for s in mixer["sliders"]] == labels
        assert all(s.accessible_description == mixer["hint"].text for s in mixer["sliders"])
        check_color(mixer, edited)

    check_labels(["Czerwony", "Zielony", "Niebieski"])
    press(mixer, mixer["language"], 0x24)  # Home selects English.
    check_labels(["Red", "Green", "Blue"])


def test_live_wheel_preserves_precise_color_across_modes_and_languages(mixer):
    mode, wheel = mixer["mode"], mixer["wheel"]
    press(mixer, mode, 0x23)
    assert wheel.visible and not any(s.visible for s in mixer["sliders"])
    wheel.set_channel_value("hue", .41357)
    before = wheel.hex_value
    wheel.set_channel_value("hue", .41357001)
    assert wheel.hex_value == before
    assert tuple(s.value for s in mixer["companions"]) == wheel.harmony_colors()[1:]
    precise = wheel.value
    check_color(mixer, wheel.hex_value)
    press(mixer, mode, 0x24)
    assert not wheel.visible and all(s.visible for s in mixer["sliders"])
    press(mixer, mode, 0x23)
    press(mixer, mixer["language"], 0x23)
    assert wheel.value == precise and wheel.accessible_name == "Odcień i nasycenie"
    press(mixer, mixer["harmony"], 0x23)
    assert mixer["harmony"].labels[-1] == "Dzielona"
    assert wheel.harmony == "split-complementary" and wheel.value == precise
    first, second = mixer["companions"]
    assert (first.value, second.value) == wheel.harmony_colors()[1:]
    new_color = first.hex_value
    press(mixer, first, 0x20)
    check_color(mixer, new_color)
    assert wheel.hex_value == new_color


def test_vertical_drag_updates_live_color_after_resize(mixer):
    window = mixer["window"]
    blue = mixer["sliders"][2]
    window.resize(880, 580)
    b = blue.bounds
    assert b == mixer["scales"][2].bounds
    assert mixer["preview"].bounds.right < mixer["card"].bounds.x
    assert b.bottom < mixer["swatches"][0].bounds.y < mixer["hint"].bounds.bottom <= window.height
    x = b.x + b.width / 2

    def pointer(kind, y):
        window._apply_platform_event(
            PlatformEvent(
                kind,
                window.native_handle,
                x=x * window.scale,
                y=y * window.scale,
                button=None if kind == PlatformEventKind.POINTER_MOVE else PointerButton.LEFT,
            )
        )

    prefix = mixer["code"].text[:5]
    pointer(PlatformEventKind.POINTER_DOWN, b.bottom - 13)
    assert window.pointer_capture_component is blue
    check_color(mixer, prefix + "00")
    pointer(PlatformEventKind.POINTER_MOVE, b.bottom - 13 - (b.height - 26) / 3)
    check_color(mixer, prefix + "55")
    pointer(PlatformEventKind.POINTER_UP, b.y + 13)
    assert window.pointer_capture_component is None
    check_color(mixer, prefix + "FF")
