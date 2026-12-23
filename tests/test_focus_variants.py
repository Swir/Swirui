"""Use custom theme variants in a running Focus timer without a desktop."""

import importlib
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

import swirui as ui
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind
from swirui.rendering import NullRenderer, Point


@pytest.fixture
def timer(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "examples"))
    module = importlib.import_module("aurora_focus")
    decoder = Mock(return_value=Mock(width=1350, height=1200))
    monkeypatch.setattr(module, "decode_image", decoder)
    monkeypatch.setattr("aurora_light_studio.decode_image", decoder)
    monkeypatch.setattr(module, "monotonic", lambda: 1000.0)
    path = tmp_path / "studio.json"
    ui.ThemePackage("Studio", {
        "dark": ui.FUTURE_DARK,
        "light": ui.FUTURE_LIGHT,
        "iris": ui.FUTURE_DARK.with_accent("#FA875E"),
    }, "iris").save(path)
    app = module.FocusApp(path, platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    with app:
        app.gradient.checked = True
        app.play.emit("click")
        yield app


def test_named_variants_follow_keyboard_and_language_in_place(timer):
    window, picker = timer.window, timer.variant_picker
    assert picker.visible and not timer.light.visible and not timer.light.enabled
    assert timer.root.theme == timer.package.themes["iris"]
    assert picker.accessible_name == "Theme variant"
    window.resize(600, 300)
    box = picker.bounds
    assert timer.clear.bounds.bottom < box.y and box.right < timer.gradient.bounds.x
    for x in (box.x + 10, box.right - 10):
        assert window.scene.hit_test(Point(x, box.y + box.height / 2)).key == picker.key
    window.focus_component(picker)
    timer.strings.language = "pl"
    node = ui.build_accessibility_tree(timer.root).find(picker.key)
    assert node.name == "Wariant motywu" and "Home" in node.description
    for code, key in ((0x24, "dark"), (0x27, "light"), (0x23, "iris"), (0x25, "light")):
        for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
            window._apply_platform_event(PlatformEvent(kind, window.native_handle, key_code=code))
        assert picker.selected_key == key and timer.root.theme == timer.package.themes[key]
        assert timer.ring.sweep_stops[0].color == timer.root.theme.surface_color("accent")
        assert window.focused_component is picker
        assert timer.state.text == "Sesja trwa" and timer.deadline == 2500


def test_refresh_preserves_custom_key_or_falls_back_to_default(timer, monkeypatch):
    picker = timer.variant_picker
    timer.window.focus_component(picker)
    picker.selected_key = "light"
    edited = timer.root.theme.with_accent("#A75220")
    themes = {"iris": timer.package.default, "light": edited}
    changed = replace(timer.package, themes=themes)
    changed.save(timer.path)
    recolor = Mock(wraps=timer.recolor_ring)
    monkeypatch.setattr(timer, "recolor_ring", recolor)
    timer.refresh.emit("click")
    assert picker.selected_key == "light" and timer.root.theme == edited
    assert timer.ring.sweep_stops[0].color == edited.surface_color("accent")
    assert recolor.call_count == 1
    timer.path.write_text("{", encoding="utf-8")
    timer.refresh.emit("click")
    assert timer.package == changed and picker.selected_key == "light"
    assert timer.root.theme == edited and recolor.call_count == 1
    replace(changed, themes={"iris": changed.default, "ocean": ui.FUTURE_LIGHT}).save(timer.path)
    timer.refresh.emit("click")
    assert picker.selected_key == "iris" and timer.root.theme == changed.default
    assert timer.window.focused_component is picker and recolor.call_count == 2
    picker.selected_key = "ocean"
    timer.load_theme(timer.path)
    assert picker.selected_key == "iris" and timer.deadline == 2500


def test_focus_follows_the_available_theme_control(timer):
    window, picker = timer.window, timer.variant_picker
    custom = timer.package
    window.focus_component(picker)
    ui.ThemePackage("Pair", {"light": ui.FUTURE_LIGHT, "dark": ui.FUTURE_DARK},
                    "dark").save(timer.path)
    timer.refresh.emit("click")
    assert not picker.visible and timer.light.visible and timer.light.enabled
    assert window.focused_component is timer.light
    custom.save(timer.path)
    timer.refresh.emit("click")
    assert picker.visible and window.focused_component is picker
    replace(custom, themes={"iris": custom.default}).save(timer.path)
    timer.refresh.emit("click")
    assert not timer.light.enabled and not picker.visible
    assert window.focused_component is timer.refresh and timer.deadline == 2500


def test_dark_default_does_not_hide_extra_variants(timer):
    themes = {"dark": ui.FUTURE_DARK, "light": ui.FUTURE_LIGHT}
    for index in range(30):
        style = ui.ButtonStyle(("#4282FF", "#C886FA"), angle=index * 12)
        themes[f"studio_{index}"] = replace(ui.FUTURE_DARK, button_style=style)
    ui.ThemePackage("Studio", themes, "dark").save(timer.path)
    timer.window.focus_component(timer.play)
    timer.load_theme(timer.path)
    picker = timer.variant_picker
    assert picker.visible and picker.keys == tuple(themes) and picker.selected_key == "dark"
    for key, theme in themes.items():
        picker.selected_key = key
        assert timer.root.theme == theme and timer.deadline == 2500
        assert timer.window.focused_component is timer.play
        if theme.button_style:
            assert timer.play.fill_gradient == theme.button_style.gradient
