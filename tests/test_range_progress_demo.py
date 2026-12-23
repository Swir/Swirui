"""Exercise the shipped example without creating a desktop window."""

import sys
from pathlib import Path
from runpy import run_path

import pytest

from swirui import App, build_accessibility_tree
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind
from swirui.rendering import Color, GradientStop


def load_demo(monkeypatch, *args):
    example = Path(__file__).parents[1] / "examples" / "range_progress_demo.py"
    monkeypatch.setattr(sys, "argv", [str(example), *args])
    monkeypatch.setattr("swirui.app.create_platform_backend", NullPlatformBackend)
    monkeypatch.setattr(App, "run", lambda self: 0)
    return run_path(str(example))


def test_range_demo_uses_one_custom_palette_for_all_four_controls(monkeypatch):
    colors = ("260826", "#FF385F", "FFB530CC")
    demo = load_demo(monkeypatch, "--colors", *colors)
    stops = tuple(GradientStop(i / 2, Color.from_hex(c)) for i, c in enumerate(colors))
    with demo["app"]:
        for name in ("volume", "progress", "allowed"):
            assert demo[name].fill_gradient.stops == stops
        assert demo["ring"].sweep_stops == stops


@pytest.mark.parametrize("colors", [("FFFFFF",), ("112233", "xyz"), ("000000",) * 33])
def test_range_demo_rejects_invalid_colors_before_startup(monkeypatch, colors):
    with pytest.raises(SystemExit) as exc:
        load_demo(monkeypatch, "--colors", *colors)
    assert exc.value.code == 2


def test_range_demo_centers_fractional_progress_and_anchors_interval_values(monkeypatch):
    demo = load_demo(monkeypatch, "--step", "0.01")
    dial = demo["ring"].bounds
    label = demo["progress_value"]
    with demo["app"]:
        for value in (0, 9, 50, 88.88, 100):
            demo["volume"].value = value
            line = label.build_scene_node().children[0]
            assert line.text == label.accessible_name == f"{value:g}%"
            box = line.bounds
            assert box.x + box.width / 2 == pytest.approx(dial.x + dial.width / 2)
            assert box.y + box.height / 2 == pytest.approx(dial.y + dial.height / 2)
            assert box.height == line.font_size * 1.25 and box.width <= dial.width - 30
        interval = demo["range_value"]
        for low in (0, 25, 75):
            demo["allowed"].lower_value = low
            line = interval.build_scene_node().children[0]
            assert line.bounds.right == pytest.approx(interval.bounds.right)


def test_range_demo_tips_format_both_sliders_and_fit_inside_the_card(monkeypatch):
    demo = load_demo(monkeypatch, "--tips", "--step", "0.01")
    window = demo["window"]
    with demo["app"]:
        demo["volume"].value = 88.88
        for name, text in (("volume", "88.88%"), ("allowed", "20%")):
            control = demo[name]
            window.focus_component(control)
            assert [node.text for node in window.scene.walk()
                    if node.key.endswith(":tip:text")] == [text]
            assert control.bounds.bottom <= demo["card"].bounds.bottom
        assert demo["volume"].bounds.bottom < demo["progress"].bounds.y
        assert demo["range_value"].bounds.bottom <= demo["allowed"].bounds.y


def test_polish_range_uses_localized_names_decimal_tips_and_independent_steps(monkeypatch):
    demo = load_demo(monkeypatch, "--lang", "pl", "--tips", "--range-step", ".1")
    slider, window = demo["allowed"], demo["window"]
    with demo["app"]:
        assert slider.glass_thumb and demo["volume"].glass_thumb
        assert demo["volume"].step == 1
        window.focus_component(slider)
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, window.native_handle, key_code=0x27,
        ))
        assert slider.lower_value == 20.1 and demo["range_value"].text == "20,1–80%"
        assert any(node.text == "20,1%" for node in window.scene.walk())
        tree = build_accessibility_tree(slider, focused=slider)
        assert tree.name == "Dozwolony zakres"
        assert [child.name for child in tree.children] == ["Dolna granica", "Górna granica"]
        assert tree.children[0].focused and tree.children[0].value == 20.1


def test_range_demo_eases_jumps_and_tracks_repeating_keys(monkeypatch):
    demo = load_demo(monkeypatch)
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
