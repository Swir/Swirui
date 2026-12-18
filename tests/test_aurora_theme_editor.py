"""Exercise the example on the null backend, including its JSON export."""

import runpy
from pathlib import Path
from unittest.mock import Mock

import pytest

from swirui import App, Theme, ThemePackage, Window, build_accessibility_tree
from swirui.platforms import DisplayInfo, NullPlatformBackend

EXAMPLE = Path(__file__).parents[1] / "examples" / "aurora_theme_editor.py"


@pytest.fixture
def editor(monkeypatch):
    app = App(platform_backend=NullPlatformBackend())
    # The backdrop alone needs the native image decoder.
    artwork = Mock(width=900, height=800)
    monkeypatch.setattr("swirui.media.decode_image", lambda *_a, **_kw: artwork)
    cls = runpy.run_path(str(EXAMPLE))["Aurora"]
    try:
        yield cls(app, app.renderer)
    finally:
        app.stop()


def test_tint_change_never_exposes_a_stale_preview(editor):
    scenes = []
    editor.window.on(
        "scene_changed",
        lambda _: scenes.append(
            (
                editor.tint.value,
                editor.sliders[2][1].text,
                editor.card.theme.surface_style.tint_opacity,
            )
        ),
    )
    editor.tint.value = 81
    assert scenes == [(81, "81%", 0.81)]


def test_export_uses_the_preview_for_both_appearances(editor, tmp_path, monkeypatch):
    target = tmp_path / "theme.json"
    monkeypatch.setattr(Window, "choose_save_file", Mock(return_value=target))
    editor.hex_input.value = "8bcDef"
    editor.name.value = "  Zorza  "
    editor.kinds["acrylic"].emit("click")
    editor.sliders[0][2].value = 9
    editor.sliders[1][2].value = 5
    editor.light.checked = True
    editor.motion.checked = False
    editor.save.emit("click")
    saved = ThemePackage.load(target)
    assert saved.name == "Zorza"
    assert saved.default_theme == "light"
    assert saved.default == editor.card.theme
    assert set(saved.themes) == {"dark", "light"}
    for theme in saved.themes.values():
        assert theme.palette.accent == "#8BCDEF"
        assert theme.control_radius == 9 and theme.reduced_motion
        assert theme.surface_style.kind == "acrylic"
        assert theme.surface_style.depth_layers == 5


def test_invalid_input_never_exports_an_old_preview(editor, monkeypatch):
    dialog = Mock(return_value=None)
    monkeypatch.setattr(Window, "choose_save_file", dialog)
    editor.hex_input.value = "#00nope"
    editor.effects_button.emit("click")
    editor.save.emit("click")
    assert editor.basics.visible and not editor.effects.visible
    assert editor.window.focused_component is editor.hex_input
    editor.name.value = "Nowa nazwa"
    assert "HEX" in editor.status.text
    editor.swatches["#FFB089"].emit("click")
    assert editor.hex_input.value == "#FFB089"
    editor.name.value = "   "
    editor.save.emit("click")
    assert editor.window.focused_component is editor.name
    dialog.assert_not_called()
    editor.name.value = "Aurora"
    editor.save.emit("click")
    dialog.assert_called_once()
    assert editor.status.text == ""


def test_opaque_surface_preserves_tint_for_glass_and_reset_keeps_name(editor):
    tint = editor.sliders[2][2]
    tint.value = 56
    editor.kinds["solid"].emit("click")
    assert tint.value == 100 and editor.sliders[2][1].text == "100%"
    editor.kinds["solid"].emit("click")
    assert not tint.enabled and editor.card.theme.surface_style.tint_opacity == 1
    editor.kinds["glass"].emit("click")
    assert tint.enabled and editor.card.theme.surface_style.tint_opacity == 0.56
    editor.kinds["solid"].emit("click")
    editor.name.value = "Mgła"
    editor.light.checked = True
    editor.reset.emit("click")
    assert tint.value == 76 and not editor.light.checked
    assert editor.name.value == "Mgła"


def test_material_adjustments_reuse_accent_roles_until_color_changes(editor, monkeypatch):
    # Warm both appearances before measuring palette authoring calls.
    editor.package()
    calls = []
    original = Theme.with_accent

    def track(theme, color):
        calls.append(color)
        return original(theme, color)

    monkeypatch.setattr(Theme, "with_accent", track)
    editor.window.focus_component(editor.tint)
    for value in (55, 85, 60):
        editor.tint.value = value
        assert editor.card.theme.surface_style.tint_opacity == value / 100
        assert editor.window.focused_component is editor.tint
    editor.light.checked = True
    editor.motion.checked = False
    package = editor.package()
    assert package.default == editor.card.theme
    assert all(theme.reduced_motion for theme in package.themes.values())
    assert calls == []

    editor.hex_input.value = "#123456"
    package = editor.package()
    assert len(calls) == 3
    assert set(calls) == {"#123456"}
    assert editor.root.theme.palette.accent == "#123456"
    assert all(theme.palette.accent == "#123456" for theme in package.themes.values())
    assert package.default == editor.card.theme
    editor.tint.value = 70
    editor.package()
    assert len(calls) == 3


def test_effects_preview_export_and_reset(editor, tmp_path):
    editor.name.value = "Irys"
    original = editor.package()
    editor.effects_button.emit("click")
    assert editor.effects.visible and not editor.basics.visible
    values = dict(
        tilt_x=-21, tilt_y=19, depth_spacing=11, elevation=16, glow_radius=44, blur_radius=33
    )
    for name, value in values.items():
        editor.effect_rows[name][2].value = value
        assert getattr(editor.card.theme.surface_style, name) == value
    editor.appearance_button.emit("click")
    assert editor.basics.visible and not editor.effects.visible
    path = tmp_path / "Irys.json"
    editor.package().save(path)
    saved = ThemePackage.load(path)
    assert saved.default == editor.card.theme
    for theme in saved.themes.values():
        for name, value in values.items():
            assert getattr(theme.surface_style, name) == value
    editor.reset.emit("click")
    assert editor.package() == original


def test_extreme_depth_is_clipped_to_the_preview_after_resize(editor):
    editor.effects_button.emit("click")
    editor.sliders[1][2].value = 6
    for key, value in dict(tilt_x=35, tilt_y=-35, depth_spacing=14, glow_radius=60).items():
        editor.effect_rows[key][2].value = value
    for width, height in ((650, 380), (1110, 706)):
        editor.window.resize(width, height)
        bounds = editor.sky.bounds
        layers = [
            (node, clip)
            for node, _, clip in editor.window.scene.walk_composited()
            if node.key.startswith(f"{editor.card.key}:depth:")
        ]
        assert len(layers) == 6
        if width == 650:
            assert any(node.bounds.right > bounds.right for node, _ in layers)
        assert all(clip == bounds for _, clip in layers)
        assert bounds.right < editor.effect_rows["tilt_x"][2].bounds.x


def test_unsupported_effects_are_disabled_without_losing_their_settings(editor):
    controls = [editor.effect_rows[k][2] for k in ("tilt_x", "tilt_y", "depth_spacing")]
    blur = editor.effect_rows["blur_radius"][2]
    controls[0].value = -32
    blur.value = 42
    editor.sliders[1][2].value = 0
    assert not any(s.enabled for s in controls)
    assert blur.enabled
    editor.kinds["solid"].emit("click")
    assert not blur.enabled
    editor.sliders[1][2].value = 2
    editor.kinds["glass"].emit("click")
    assert all(s.enabled for s in controls)
    assert controls[0].value == -32 and blur.enabled and blur.value == 42


@pytest.mark.parametrize("scale", [1.0, 1.5, 2.0])
def test_initial_client_size_respects_the_primary_work_area(monkeypatch, scale):
    backend = NullPlatformBackend()
    display = DisplayInfo("main", 1920, 1080, primary=True, scale=scale, work_height=1000)
    monkeypatch.setattr(backend, "displays", lambda: (DisplayInfo("side", 800, 600), display))
    monkeypatch.setattr(backend, "window_scale", lambda _: scale)
    monkeypatch.setattr(backend, "window_display", lambda _: display)
    monkeypatch.setattr("swirui.media.decode_image", lambda *_a, **_kw: Mock(width=900, height=800))
    app = App(platform_backend=backend)
    editor = runpy.run_path(str(EXAMPLE))["Aurora"](app, app.renderer)
    window = editor.window
    try:
        app.start()
        assert window.pixel_height <= display.effective_work_height
        assert window.pixel_width <= display.effective_work_width
        assert window.width == min(1110, int(1920 / scale) - 32)
        for size in ((window.width, window.height), (650, 380)):
            window.resize(*size)
            for rows in (editor.sliders, editor.effect_rows.values()):
                bottom = editor.effects_button.bounds.bottom
                for title, value, slider, _ in rows:
                    assert bottom < title.bounds.y
                    assert title.bounds.right < value.bounds.x
                    assert title.bounds.bottom <= slider.bounds.y
                    assert slider.bounds.height >= slider.thumb_size
                    bottom = slider.bounds.bottom
                assert bottom < editor.light.bounds.y
            assert editor.reset.bounds.bottom <= window.height
            assert editor.save.bounds.bottom <= editor.card.bounds.bottom
            assert editor.card.bounds.right < editor.appearance_button.bounds.x
    finally:
        app.stop()


def test_switching_panels_moves_focus_out_of_the_hidden_panel(editor):
    editor.window.focus_component(editor.hex_input)
    editor.show_effects(True)
    assert editor.window.focused_component is editor.effects_button
    assert editor.window.focus_next() is editor.effect_rows["tilt_x"][2]
    editor.show_effects(False)
    assert editor.window.focused_component is editor.appearance_button
    editor.window.focus_component(editor.name)
    editor.show_effects(True)
    assert editor.window.focused_component is editor.name


def test_current_choices_have_accessible_descriptions(editor):
    def description(button):
        return build_accessibility_tree(editor.root).find(button.key).description

    assert description(editor.appearance_button) == "Wybrano"
    assert description(editor.effects_button) == "Nie wybrano"
    assert description(editor.swatches["#72E7CA"]) == "Wybrano"
    assert description(editor.kinds["glass"]) == "Wybrano"
    editor.swatches["#B3A0FF"].emit("click")
    editor.kinds["acrylic"].emit("click")
    assert description(editor.swatches["#72E7CA"]) == "Nie wybrano"
    assert description(editor.swatches["#B3A0FF"]) == "Wybrano"
    assert description(editor.kinds["glass"]) == "Nie wybrano"
    assert description(editor.kinds["acrylic"]) == "Wybrano"
    editor.hex_input.value = "#123456"
    assert all(description(button) == "Nie wybrano" for button in editor.swatches.values())
    editor.show_effects(True)
    assert description(editor.effects_button) == "Wybrano"
    assert description(editor.appearance_button) == "Nie wybrano"
    editor.reset.emit("click")
    editor.show_effects(False)
    assert description(editor.kinds["glass"]) == "Wybrano"
    assert description(editor.swatches["#72E7CA"]) == "Wybrano"
