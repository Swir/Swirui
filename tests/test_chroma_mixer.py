"""Exercise the Chroma example with headless window input."""

import sys
from pathlib import Path
from runpy import run_path

import pytest

import swirui as ui
from swirui.core import build_accessibility_tree
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Color, NullRenderer


@pytest.fixture
def mixer(monkeypatch, request):
    script = Path(__file__).parents[1] / "examples" / "chroma_mixer.py"
    monkeypatch.setattr("swirui.app.create_platform_backend", NullPlatformBackend)
    monkeypatch.setattr("swirui.app.create_renderer", lambda config: NullRenderer())
    monkeypatch.setattr(ui.App, "run", lambda self: 0)
    monkeypatch.setattr(sys, "argv", [str(script), *getattr(request, "param", ())])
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
    preview = mixer["preview"]
    marker, = preview.build_scene_node()._retained_children()
    expected_reverse = Color.from_srgb_hex(mixer["companions"][0].hex_value)
    assert marker.silk_loop[:2] == (theme.surface_color("accent"), expected_reverse)
    for swatch in mixer["swatches"]:
        assert swatch.selected == (swatch.hex_value == expected)


def test_keyboard_endpoints_and_preset_recolor_the_preview(mixer):
    for key, expected in ((0x24, "#000000"), (0x23, "#FFFFFF")):  # Home, End
        for slider in mixer["sliders"]:
            press(mixer, slider, key)
        check_color(mixer, expected)
    press(mixer, mixer["swatches"][0], 0x20)  # Space
    check_color(mixer, mixer["PRESETS"][0])


@pytest.mark.parametrize("mixer", [("--lang", "pl")], indirect=True)
def test_language_switch_preserves_channel_edits_and_translates_labels(mixer):
    edited = "#00" + mixer["code"].text[3:]
    press(mixer, mixer["sliders"][0], 0x24)

    def check_labels(labels):
        assert [n.text for n in mixer["names"]] == labels
        assert [s.accessible_name for s in mixer["sliders"]] == labels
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


@pytest.mark.parametrize("start_hsv", [False, True])
def test_programmatic_mode_switch_moves_focus_to_mode_selector(mixer, start_hsv):
    window, mode = mixer["window"], mixer["mode"]
    mode.selected_index = int(start_hsv)
    old = mixer["wheel"] if start_hsv else mixer["sliders"][0]
    window.focus_component(old)
    before = mixer["wheel"].value
    mode.selected_index = int(not start_hsv)
    assert not old.visible
    assert window.focused_component is mode
    assert mixer["wheel"].value == before
    # Keyboard navigation continues without needing to find the selector again.
    for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
        window._apply_platform_event(PlatformEvent(
            kind, window.native_handle, key_code=0x23 if start_hsv else 0x24,
        ))
    assert mode.selected_index == int(start_hsv)
    assert window.focused_component is mode
    assert mixer["wheel"].value == before


@pytest.mark.parametrize("start_hsv", [False, True])
def test_switch_mode_during_drag_keeps_color_and_releases_capture(mixer, start_hsv):
    window, mode = mixer["window"], mixer["mode"]
    mode.selected_index = int(start_hsv)
    control = mixer["wheel"] if start_hsv else mixer["sliders"][0]
    b = control.wheel_bounds() if start_hsv else control.bounds
    x, y = b.x + b.width / 2, b.y + b.height / 2

    def send(kind, px, py):
        window._apply_platform_event(PlatformEvent(
            kind, window.native_handle, x=px * window.scale, y=py * window.scale,
            button=None if kind == PlatformEventKind.POINTER_MOVE else PointerButton.LEFT,
        ))

    send(PlatformEventKind.POINTER_DOWN, x, y)
    assert window.pointer_capture_component is control
    before = mixer["wheel"].value
    mode.selected_index = int(not start_hsv)
    assert window.pointer_capture_component is None
    assert window.focused_component is mode
    # Switch back before the old mouse gesture ends: no stale capture may survive.
    mode.selected_index = int(start_hsv)
    send(PlatformEventKind.POINTER_MOVE, x, y - 30)
    send(PlatformEventKind.POINTER_UP, x, y - 30)
    assert mixer["wheel"].value == before
    assert window.pointer_capture_component is None
    send(PlatformEventKind.POINTER_DOWN, x, y - 40)
    assert window.pointer_capture_component is control
    send(PlatformEventKind.POINTER_UP, x, y - 40)
    assert mixer["wheel"].value != before
    assert window.pointer_capture_component is None


def test_switch_mode_keeps_focus_on_unaffected_language_selector(mixer):
    window, language = mixer["window"], mixer["language"]
    window.focus_component(language)
    mixer["mode"].selected_index = 1
    assert window.focused_component is language



def test_chroma_relights_both_faces_without_restarting_motion(mixer):
    preview, clock = mixer["preview"], mixer["clock"]
    assert not clock.active_count and preview.phase == .125 and preview.twist == .78
    press(mixer, mixer["turn"], 0x20)
    assert clock.tick(.8) == 1
    assert preview.phase == pytest.approx(.25)
    reverse = preview.secondary
    mixer["harmony"].selected_index = 2
    assert preview.secondary != reverse
    check_color(mixer, "#A37BFF")
    press(mixer, mixer["mode"], 0x23)
    press(mixer, mixer["language"], 0x23)
    assert mixer["turn"].text == "Obróć" and mixer["twist"].accessible_name == "Skręt"
    mixer["load_preset"]("#38D7FF")
    assert clock.tick(.8) == 0 and preview.phase == pytest.approx(.375)
    press(mixer, mixer["twist"], 0x24)
    assert preview.twist == 0
    press(mixer, mixer["twist"], 0x23)
    assert preview.twist == 1
    check_color(mixer, "#38D7FF")


@pytest.mark.parametrize("mixer", [(
    "--accent", "0abcf9", "--lang", "pl", "--wheel", "--twist", ".4",
    "--phase", "-.125", "--harmony", "analogous", "--reduced-motion",
)], indirect=True)
def test_chroma_reduced_motion_and_portable_settings(mixer):
    loop = mixer["preview"]
    check_color(mixer, "#0ABCF9")
    assert mixer["wheel"].visible and mixer["wheel"].harmony == "analogous"
    assert loop.phase == .875 and loop.twist == .4 and mixer["twist"].value == 40
    press(mixer, mixer["turn"], 0x20)
    assert loop.phase == .125 and not mixer["clock"].active_count
    mixer["window"].resize(880, 580)
    assert loop.bounds.bottom <= mixer["code"].bounds.y + 1
    assert mixer["twist"].bounds.right < mixer["turn"].bounds.x
    assert mixer["turn"].bounds.right < mixer["card"].bounds.x


@pytest.mark.parametrize("option, value", [
    ("--phase", "inf"), ("--twist", "nan"), ("--twist", "1.01"), ("--accent", "#AABBCCDD"),
])
def test_invalid_silk_settings_fail_before_launch(monkeypatch, option, value):
    script = Path(__file__).parents[1] / "examples" / "chroma_mixer.py"
    monkeypatch.setattr("sys.argv", [str(script), option, value])
    monkeypatch.setattr(ui, "App", lambda *_: pytest.fail("Must validate before creating the app"))
    with pytest.raises(SystemExit) as exc:
        run_path(str(script))
    assert exc.value.code == 2


@pytest.mark.parametrize("mixer", [("--lang", "en"), ("--lang", "pl")], indirect=True)
def test_keyboard_help_is_localized_without_losing_focus_or_color(mixer):
    window, wheel, mode = mixer["window"], mixer["wheel"], mixer["mode"]
    slider, twist = mixer["sliders"][0], mixer["twist"]
    language = mixer["language"]
    for index in (language.selected_index, 1 - language.selected_index):
        language.selected_index = index
        mode.selected_index = 0
        window.focus_component(slider)
        snapshot = build_accessibility_tree(slider, focused=slider)
        assert snapshot is not None and snapshot.focused
        rgb_help = snapshot.description
        assert rgb_help and "Home" in rgb_help and "End" in rgb_help
        assert ("strzałek" if index else "arrow keys") in rgb_help
        assert twist.accessible_description and "Home" in twist.accessible_description
        old = slider.value
        press(mixer, slider, 0x26)  # Up
        assert slider.value == old + 1
        mode.selected_index = 1
        window.focus_component(wheel)
        before = wheel.value
        language.selected_index = 1 - index
        assert window.focused_component is wheel and wheel.value == before
        language.selected_index = index
        snapshot = wheel.accessibility_snapshot(focused=wheel)
        assert snapshot.focused and snapshot.description
        assert "Page Up" in snapshot.description and "Page Down" in snapshot.description
        assert ("nasycenie" if index else "saturation") in snapshot.description
        hue = wheel.channel_value("hue")
        press(mixer, wheel, 0x27)  # Right
        assert wheel.channel_value("hue") == pytest.approx((hue + 1 / 360) % 1)
        brightness = wheel.channel_value("value")
        press(mixer, wheel, 0x22)  # Page Down
        assert wheel.channel_value("value") == pytest.approx(max(0, brightness - .01))


@pytest.mark.parametrize("source", ["preset", "rgb", "wheel"])
def test_color_edit_refreshes_harmony_once(mixer, monkeypatch, source):
    wheel = mixer["wheel"]
    original = wheel.harmony_colors
    calls = []

    def counted(*args, **kwargs):
        calls.append(wheel.value)
        return original(*args, **kwargs)

    monkeypatch.setattr(wheel, "harmony_colors", counted)
    if source == "preset":
        mixer["load_preset"]("#38D7FF")
    elif source == "rgb":
        press(mixer, mixer["sliders"][0], 0x24)
    else:
        # A same-HEX movement must still refresh the precise companion colors.
        wheel.set_channel_value("hue", wheel.channel_value("hue") + 1e-8)
    assert calls == [wheel.value]
    assert tuple(s.value for s in mixer["companions"]) == original()[1:]
    check_color(mixer, wheel.hex_value)
