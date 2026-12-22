"""Live appearance changes in Focus use the same clock as the other controls."""

import importlib
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

import swirui as ui
from swirui.platforms import NullPlatformBackend
from swirui.rendering import NullRenderer

EXAMPLES = Path(__file__).parents[1] / "examples"


@pytest.fixture
def focus(monkeypatch):
    monkeypatch.syspath_prepend(str(EXAMPLES))
    module = importlib.import_module("aurora_focus")
    image = Mock(return_value=Mock(width=1350, height=1200))
    monkeypatch.setattr(module, "decode_image", image)
    monkeypatch.setattr("aurora_light_studio.decode_image", image)
    monkeypatch.setattr(module, "monotonic", lambda: 1000.)
    app = module.FocusApp(
        EXAMPLES / "themes/chroma.swirui-theme.json",
        platform_backend=NullPlatformBackend(), renderer=NullRenderer(),
    )
    try:
        yield app
    finally:
        app.stop()


def test_reverse_from_displayed_theme_keeps_clock_focus_and_one_ring_sample(focus, monkeypatch):
    focus.start()
    controller = focus.enable_theme_motion()
    assert focus.enable_theme_motion() is controller
    focus.play.emit("click")
    focus.gradient.checked = True
    picker = focus.variant_picker
    focus.window.focus_component(picker)
    original = focus.root.theme
    deadline, remaining = focus.deadline, focus.ring.value
    recolor = Mock(wraps=focus.recolor_ring)
    monkeypatch.setattr(focus, "recolor_ring", recolor)
    picker.selected_key = "ember"
    target = picker.selected_theme
    assert focus.root.theme is original and controller.transitioning
    scenes = []
    focus.window.on("scene_changed", lambda _: scenes.append(focus.root.theme))
    focus.animations.tick(target.motion_duration / 2)
    middle = focus.root.theme
    assert middle not in (original, target) and scenes == [middle]
    assert focus.ring.sweep_stops[0].color == middle.surface_color("accent")
    assert recolor.call_count == 1
    picker.selected_key = "tide"
    assert focus.root.theme is middle and focus.animations.active_count == 1
    focus.strings.language = "pl"
    focus.animations.tick(1)
    assert focus.root.theme is original and not controller.transitioning
    assert focus.window.focused_component is picker
    assert focus.ring.sweep_stops[-1].color == original.surface_color("accent")
    assert (focus.deadline, focus.ring.value) == (deadline, remaining)
    assert focus.state.text == "Sesja trwa" and focus.play.text == "Pauza"


def test_chroma_ring_does_not_flash_black_or_white_with_text_contrast(focus):
    focus.start()
    focus.enable_theme_motion()
    focus.gradient.checked = True
    focus.play.emit("click")
    focus.variant_picker.selected_key = "pearl"
    focus.animations.tick(1)
    focus.variant_picker.selected_key = "tide"
    focus.animations.tick(.08)
    colors = [s.color.to_srgb_hex() for s in focus.ring.sweep_stops[2:4]]
    assert colors == ["#E06EA3", "#609EE2"]
    assert focus.root.theme.palette.warning == "#000000"
    focus.animations.tick(.032)
    assert focus.root.theme.palette.warning == "#FFFFFF"
    assert all(s.color.to_srgb_hex() not in ("#000000", "#FFFFFF")
               for s in focus.ring.sweep_stops)
    assert focus.deadline == 2500


def test_reload_retargets_same_key_and_ignores_a_failed_read(focus, tmp_path):
    focus.enable_theme_motion()
    focus.start()
    focus.gradient.checked = True
    focus.variant_picker.selected_key = "iris"
    focus.animations.tick(.06)
    middle = focus.root.theme
    path = tmp_path / "studio.json"
    edited = focus.package.themes["iris"].with_accent("#12BBD1")
    focus.package.with_variant("iris", edited).save(path)
    focus.load_theme(path, refresh=True)
    assert focus.root.theme is middle and focus.animations.active_count == 1
    path.write_text("{", encoding="utf-8")
    focus.refresh.emit("click")
    assert focus.root.theme is middle and focus.animations.active_count == 1
    focus.gradient.checked = False
    focus.animations.tick(1)
    assert focus.root.theme == edited and focus.ring.sweep_stops is None
    assert focus.note_key == "load_error" and focus.variant_picker.selected_key == "iris"


def test_hidden_window_and_reduced_motion_snap_during_a_transition(focus, tmp_path):
    focus.start()
    focus.enable_theme_motion()
    focus.gradient.checked = True
    focus.variant_picker.selected_key = "ember"
    focus.animations.tick(.04)
    focus.window.hide()
    assert focus.root.theme == focus.package.themes["ember"]
    assert focus.animations.active_count == 0
    focus.window.show()
    focus.variant_picker.selected_key = "pearl"
    focus.animations.tick(.05)
    assert focus.animations.active_count == 1
    day = replace(ui.FUTURE_LIGHT, reduced_motion=True)
    path = tmp_path / "pair.json"
    ui.ThemePackage("Day", {"light": day, "dark": ui.FUTURE_DARK}, "light").save(path)
    focus.load_theme(path)
    assert focus.root.theme == day and focus.animations.active_count == 0
    assert focus.ring.sweep_stops[0].color == day.surface_color("accent")
    focus.light.checked = False
    assert focus.root.theme == ui.FUTURE_DARK and focus.animations.active_count == 0
    assert focus.ring.sweep_stops[0].color == ui.FUTURE_DARK.surface_color("accent")


def test_unbound_selection_and_window_close_outside_show(focus):
    controller = focus.enable_theme_motion()
    focus.variant_picker.selected_key = "pearl"
    assert focus.root.theme == focus.package.themes["pearl"] and not controller.transitioning
    focus.start()
    focus.variant_picker.selected_key = "tide"
    assert controller.transitioning
    focus.window.close()
    assert controller.closed and focus.theme_controller is None
    assert focus.animations.disposed and focus.animations.active_count == 0


@pytest.mark.parametrize("started", [False, True])
def test_show_enables_motion_and_cleans_up_even_when_run_fails(focus, monkeypatch, started):
    def fail():
        assert focus.theme_controller is not None
        if started:
            focus.start()
            focus.variant_picker.selected_key = "ember"
            assert focus.theme_controller.transitioning
        raise RuntimeError("run failed")

    focus.gradient.checked = True
    monkeypatch.setattr(focus, "run", fail)
    with pytest.raises(RuntimeError, match="run failed"):
        focus.show()
    assert focus.theme_controller is None
    assert focus.animations.disposed and focus.animations.active_count == 0
    recolor = Mock(wraps=focus.recolor_ring)
    monkeypatch.setattr(focus, "recolor_ring", recolor)
    focus.root.theme = ui.FUTURE_LIGHT
    recolor.assert_not_called()
