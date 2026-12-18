"""Exercise the example on the null backend, including its JSON export."""

import runpy
from pathlib import Path
from unittest.mock import Mock

import pytest

from swirui import App, Theme, ThemePackage, Window
from swirui.platforms import NullPlatformBackend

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
    editor.save.emit("click")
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
