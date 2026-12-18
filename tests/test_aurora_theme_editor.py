"""Exercise the example on the null backend, including its JSON export."""

import runpy
import sys
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from swirui import App, Theme, ThemePackage, Window, build_accessibility_tree
from swirui.platforms import DisplayInfo, NullPlatformBackend
from swirui.rendering import Point, WgpuRenderer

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


def test_disabled_effect_releases_focus_before_tab(editor):
    editor.show_effects(True)
    editor.window.focus_component(editor.effect_rows["tilt_x"][2])
    editor.sliders[1][2].value = 0
    assert editor.window.focused_component is editor.effects_button
    assert editor.window.focus_next() is editor.lighting_button
    assert editor.window.focus_next() is editor.effect_rows["elevation"][2]
    editor.window.focus_component(editor.effect_rows["blur_radius"][2])
    editor.change(kind="solid")
    assert editor.window.focused_component is editor.effects_button
    editor.show_effects(False)
    editor.change(kind="glass")
    editor.window.focus_component(editor.tint)
    editor.change(kind="solid")
    assert editor.window.focused_component is editor.appearance_button


def custom_package(editor):
    initial = editor.package()
    light = initial.themes["light"]
    # A user can author independent accent roles, fonts and non-visual metadata.
    light = replace(
        light,
        palette=replace(light.palette, accent="#abcdefFF", focus="#346789"),
        font_family="Arial",
        surface_style=replace(light.surface_style, glow_opacity=0.32, grain_samples=23),
    )
    return ThemePackage(
        "Łąka",
        {**initial.themes, "light": light, "night": initial.default},
        "dark",
        version="1.2.3",
        author="Żółw",
        description="Zachowaj ustawienia",
    )


def test_reopen_preserves_inactive_palette_and_metadata(editor, tmp_path, monkeypatch):
    original = custom_package(editor)
    path = tmp_path / "Światło w górach.json"
    original.save(path)
    original_bytes = path.read_bytes()
    editor.name.value = "Szkic"
    editor.hex_input.value = "#F"
    monkeypatch.setattr(Window, "choose_open_file", Mock(return_value=path))
    opened = editor.open_theme()
    assert opened.window is not editor.window and opened.package() == original
    assert editor.name.value == "Szkic" and editor.hex_input.value == "#F"
    opened.light.checked = True
    assert opened.hex_input.value == "#ABCDEF" and opened.valid_accent()
    assert opened.card.theme == original.themes["light"]
    opened.light.checked = False
    assert opened.package() == original
    # Different lighting values are now independently editable.
    assert opened.separate.checked
    opened.separate.checked = False
    opened.effect_rows["tilt_y"][2].value = 25
    destination = tmp_path / "Kopia.json"
    monkeypatch.setattr(Window, "choose_save_file", Mock(return_value=destination))
    opened.save.emit("click")
    expected = dict(original.themes)
    for key in ("dark", "light"):
        variant = expected[key]
        expected[key] = replace(variant, surface_style=replace(variant.surface_style, tilt_y=25))
    assert ThemePackage.load(destination) == replace(original, themes=expected)
    assert path.read_bytes() == original_bytes
    opened.window.close()
    assert editor.app.windows == [editor.window]


@pytest.mark.parametrize("default", ["light", "dark"])
def test_distinct_surfaces_survive_switch_save_and_reset(editor, default, tmp_path):
    source = custom_package(editor)
    light = source.themes["light"]
    style = replace(
        light.surface_style,
        kind="solid",
        tint_opacity=0.83,
        depth_layers=0,
        tilt_x=-22,
        tilt_y=31,
        blur_radius=11,
        depth_spacing=4,
        glow_radius=57,
        elevation=29,
    )
    light = replace(light, control_radius=12, reduced_motion=True, surface_style=style)
    source = replace(source, themes={**source.themes, "light": light}, default_theme=default)
    opened = type(editor)(editor.app, editor.app.renderer, source)
    assert opened.separate.checked and opened.package() == source
    scenes = []
    opened.window.on("scene_changed", lambda _: scenes.append(opened.card.theme))
    opened.light.toggle()
    opened.light.toggle()
    assert scenes == [source.themes["light" if default == "dark" else "dark"], source.default]
    assert opened.package() == source
    opened.light.checked = True
    assert not opened.motion.checked and not opened.tint.enabled and opened.tint.value == 100
    assert not opened.effect_rows["tilt_x"][2].enabled
    assert opened.effect_rows["tilt_x"][1].text == "-22°"
    opened.change(kind="acrylic")
    opened.tint.value = 67
    opened.change(kind="solid")
    assert opened.card.theme == replace(light, surface_style=replace(style, tint_opacity=0.67))
    assert opened.tint.value == 100 and not opened.tint.enabled
    opened.light.checked = False
    assert opened.tint.value == 76 and opened.tint.enabled and opened.motion.checked
    opened.effect_rows["tilt_x"][2].value = 19
    opened.light.checked = True
    opened.change(kind="glass")
    assert opened.tint.value == 67
    opened.sliders[1][2].value = 4
    assert opened.effect_rows["tilt_x"][2].enabled
    path = tmp_path / "Dwa warianty.json"
    opened.package().save(path)
    saved = ThemePackage.load(path)
    assert saved.default == opened.card.theme
    assert saved.default.surface_style == replace(
        style, kind="glass", tint_opacity=0.67, depth_layers=4
    )
    assert saved.themes["dark"].surface_style.tilt_x == 19
    assert type(editor)(editor.app, editor.app.renderer, saved).package() == saved
    opened.name.value = "Nowa nazwa"
    opened.reset.emit("click")
    assert opened.package() == replace(source, name="Nowa nazwa")


def test_split_then_share_only_the_next_adjustment(editor):
    original = editor.package()
    assert not editor.separate.checked
    editor.separate.toggle()
    editor.hex_input.value = "#F"
    assert not editor.light.enabled
    editor.hex_input.value = "#FFAB76"
    editor.tint.value = 56
    editor.motion.checked = False
    editor.sliders[0][2].value = 6
    editor.effect_rows["glow_radius"][2].value = 46
    dark = editor.card.theme
    editor.light.checked = True
    assert editor.card.theme == original.themes["light"]
    editor.change(kind="acrylic")
    editor.tint.value = 89
    light = editor.card.theme
    editor.separate.toggle()
    editor.light.checked = False
    assert editor.card.theme == dark
    editor.sliders[1][2].value = 5
    editor.change(kind="solid")
    editor.change(kind="glass")
    for name, old in (("light", light), ("dark", dark)):
        style = replace(old.surface_style, kind="glass", depth_layers=5)
        assert editor.package().themes[name] == replace(old, surface_style=style)
    editor.reset.emit("click")
    assert editor.package() == original and not editor.separate.checked


def test_independent_accents_reset_and_keep_unfinished_hex(editor):
    source = custom_package(editor)
    opened = type(editor)(editor.app, editor.app.renderer, source)
    opened.light.checked = True
    opened.hex_input.value = "#F"
    assert not opened.light.enabled
    opened.hex_input.value = "#812345"
    assert opened.light.enabled
    opened.light.checked = False
    assert opened.package().default == source.default
    assert opened.package().themes["light"].palette.accent == "#812345"
    opened.light.checked = True
    opened.hex_input.value = "#aBcDEF"
    assert opened.card.theme == source.themes["light"]
    opened.name.value = "Nowy tytuł"
    opened.change(kind="acrylic", accent="#726546")
    opened.reset.emit("click")
    assert opened.package() == replace(source, name="Nowy tytuł")


def test_trying_the_other_swatch_does_not_relink_imported_accents(editor):
    source = custom_package(editor)
    opened = type(editor)(editor.app, editor.app.renderer, source)
    opened.light.checked = True
    opened.swatches["#72E7CA"].emit("click")
    opened.swatches["#FFA5CF"].emit("click")
    assert opened.package().themes["dark"] == source.default
    assert opened.package().themes["light"].palette.accent == "#FFA5CF"


def test_switch_preserves_partial_hex_and_guards_it_when_scope_changes(editor):
    editor.hex_input.value = "#F"
    editor.light.toggle()
    assert editor.hex_input.value == "#F" and "HEX" in editor.status.text
    editor.separate.toggle()
    assert not editor.light.enabled
    editor.hex_input.value = "#FF0011"
    editor.light.toggle()
    assert editor.hex_input.value == "#72E7CA"
    editor.separate.toggle()
    editor.light.toggle()
    assert editor.hex_input.value == "#FF0011"


def test_reopen_links_matching_accents_and_restores_solid(editor):
    editor.change(kind="solid")
    editor.motion.checked = False
    editor.light.checked = True
    original = editor.package()
    opened = type(editor)(editor.app, editor.app.renderer, original)
    assert opened.package() == original and not opened.tint.enabled
    opened.change(accent="#BB33CC", kind="glass")
    assert all(t.palette.accent == "#BB33CC" for t in opened.package().themes.values())
    opened.tint.value = 95
    opened.motion.checked = True
    opened.light.checked = False
    opened.reset.emit("click")
    assert opened.package() == original
    opened.change(kind="glass")
    assert opened.tint.value == 76


def test_reopening_solid_preserves_inactive_tint_and_generated_palette_cache(editor, monkeypatch):
    editor.change(kind="solid")
    original = editor.package()
    styles = {
        key: replace(t, surface_style=replace(t.surface_style, tint_opacity=0.83))
        for key, t in original.themes.items()
    }
    original = replace(original, themes=styles)
    opened = type(editor)(editor.app, editor.app.renderer, original)
    assert opened.tint.value == 100 and not opened.tint.enabled
    opened.change(kind="glass")
    opened.change(kind="solid")
    assert opened.package() == original
    opened.hex_input.value = "#185348"
    opened.package()
    monkeypatch.setattr(Theme, "with_accent", Mock(side_effect=AssertionError))
    opened.light.checked = True
    opened.effect_rows["depth_spacing"][2].value = 4
    assert opened.package().default == opened.card.theme


def test_open_from_command_line_reports_bad_json_before_running_app(tmp_path, monkeypatch):
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    main = runpy.run_path(str(EXAMPLE))["main"]
    monkeypatch.setattr(App, "run", Mock(side_effect=AssertionError))
    with pytest.raises(SystemExit) as failure:
        main([str(bad)])
    assert failure.value.code == 2


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
def test_opening_a_second_gpu_window_keeps_the_first_draft_and_shared_art(tmp_path, monkeypatch):
    app = App(renderer=WgpuRenderer())
    try:
        first = runpy.run_path(str(EXAMPLE))["Aurora"](app, app.renderer)
        first.animate()
        app.start()
        path = tmp_path / "Łąka.json"
        custom_package(first).save(path)
        first.hex_input.value = "#FD"
        initial = app.renderer._contexts[first.window.native_handle.value]
        monkeypatch.setattr(Window, "choose_open_file", Mock(return_value=path))
        first.open_button.emit("click")
        app.process_events()
        original, second = app.windows
        assert original is first.window and first.hex_input.value == "#FD"
        assert app.renderer._contexts[original.native_handle.value] is initial
        other = app.renderer._contexts[second.native_handle.value]
        assert other is not initial
        original.close()
        app.process_events()
        assert app.windows == [second] and len(app.renderer._contexts) == 1
        app.renderer.render(second, second.root)
        width, height, data = other.read_scene_rgba()
        assert (width, height) == (second.pixel_width, second.pixel_height)
        assert len(data) == width * height * 4 and app.renderer.last_image_count > 0
    finally:
        app.stop()


def test_open_cancel_and_bad_package_keep_current_edits(editor, tmp_path, monkeypatch):
    editor.name.value = "Niezapisana praca"
    old = editor.package()
    path = tmp_path / "example.json"
    dialog = Mock(return_value=None)
    monkeypatch.setattr(Window, "choose_open_file", dialog)
    editor.open_button.emit("click")
    assert not editor.status.text
    dialog.return_value = path
    editor.open_button.emit("click")
    assert editor.status.text
    path.write_text("{}", encoding="utf-8")
    editor.open_button.emit("click")
    assert editor.status.text
    for invalid in (
        replace(old.default, palette=replace(old.default.palette, accent="#ABCDEF00")),
        replace(old.default, control_radius=65),
        replace(old.default, surface_style=None),
    ):
        replace(old, themes={**old.themes, "light": invalid}).save(path)
        editor.open_button.emit("click")
        assert editor.status.text and editor.package() == old
        assert editor.app.windows == [editor.window]


@pytest.mark.parametrize("hex_value", ["#12AB34", "#FD"])
def test_successful_open_replaces_stale_error_without_losing_hex_draft(
    editor, tmp_path, monkeypatch, hex_value
):
    editor.app.start()
    path = tmp_path / "Aurora.json"
    source = editor.package()
    source.save(path)
    editor.name.value = "Niezapisana praca"
    editor.hex_input.value = hex_value
    editor.window.focus_component(editor.hex_input)
    draft = editor.package()
    dialog = Mock(return_value=tmp_path / "missing.json")
    monkeypatch.setattr(Window, "choose_open_file", dialog)
    assert editor.open_theme() is None
    error = editor.status.text
    assert "Nie można otworzyć" in error
    dialog.return_value = None
    assert editor.open_theme() is None and editor.status.text == error
    dialog.return_value = path
    opened = editor.open_theme()
    assert opened is not None and opened.package() == source
    assert editor.package() == draft and editor.hex_input.value == hex_value
    assert editor.window.focused_component is editor.hex_input
    expected = "" if editor.valid_accent() else "Wpisz sześć cyfr HEX, np. #72E7CA."
    assert editor.status.text == expected
    opened.window.close()


@pytest.mark.parametrize("failure", ["window", "surface"])
def test_failed_second_window_creation_keeps_first_editor_usable(
    editor, tmp_path, monkeypatch, failure
):
    app = editor.app
    app.start()
    path = tmp_path / "Aurora.json"
    editor.package().save(path)
    editor.name.value = "Niezapisana praca"
    editor.hex_input.value = "#FD"
    editor.window.focus_component(editor.hex_input)
    handle = editor.window.native_handle
    surface = app.renderer.surfaces[handle.value]
    monkeypatch.setattr(Window, "choose_open_file", Mock(return_value=path))
    with monkeypatch.context() as failing:
        if failure == "window":
            failing.setattr(
                app.platform_backend, "create_window", Mock(side_effect=OSError("window"))
            )
        else:
            create_surface = app.renderer.create_surface

            def fail_surface(window):
                create_surface(window)
                raise RuntimeError("GPU surface")

            failing.setattr(app.renderer, "create_surface", fail_surface)
        assert editor.open_theme() is None
    assert app.windows == [editor.window]
    assert list(app.platform_backend._windows) == [handle]
    assert app.renderer.surfaces == {handle.value: surface}
    assert set(app._window_unsubscribers) == {editor.window}
    assert set(app._frame_schedulers) == {editor.window}
    assert editor.name.value == "Niezapisana praca" and editor.hex_input.value == "#FD"
    assert editor.window.focused_component is editor.hex_input
    assert editor.status.text
    opened = editor.open_theme()
    assert opened is not None and app.windows == [editor.window, opened.window]
    opened.window.close()
    assert app.windows == [editor.window]


def test_failed_second_window_animation_releases_clock_and_window(editor, tmp_path, monkeypatch):
    from swirui import SurfaceInteraction

    app = editor.app
    editor.animate()
    app.start()
    path = tmp_path / "Aurora.json"
    editor.package().save(path)
    editor.name.value = "Niezapisana praca"
    editor.hex_input.value = "#FD"
    editor.window.focus_component(editor.hex_input)
    handle = editor.window.native_handle
    surface = app.renderer.surfaces[handle.value]
    listeners = tuple(app._listeners["frame_rendered"])
    monkeypatch.setattr(Window, "choose_open_file", Mock(return_value=path))
    with monkeypatch.context() as failing:
        # Fail after the new interaction has registered its event listeners.
        failing.setattr(SurfaceInteraction, "_focus", Mock(side_effect=RuntimeError("feedback")))
        assert editor.open_theme() is None
    assert app.windows == [editor.window]
    assert list(app.platform_backend._windows) == [handle]
    assert app.renderer.surfaces == {handle.value: surface}
    assert set(app._frame_schedulers) == {editor.window}
    assert set(app._window_unsubscribers) == {editor.window}
    assert tuple(app._listeners["frame_rendered"]) == listeners
    assert editor.name.value == "Niezapisana praca" and editor.hex_input.value == "#FD"
    assert editor.window.focused_component is editor.hex_input
    assert editor.status.text
    opened = editor.open_theme()
    assert opened is not None
    opened.window.close()
    assert app.windows == [editor.window]
    assert tuple(app._listeners["frame_rendered"]) == listeners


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


def test_matte_finish_remembers_each_translucent_tint_after_reopening(editor):
    editor.separate.checked = True
    editor.tint.value = 56
    editor.light.checked = True
    editor.tint.value = 89
    editor.separate.checked = False
    editor.change(kind="solid")
    package = ThemePackage.loads(editor.package().dumps())
    reopened = type(editor)(editor.app, editor.app.renderer, package)
    assert reopened.tint.value == 100 and not reopened.tint.enabled
    reopened.separate.checked = False
    reopened.change(kind="glass")
    assert reopened.tint.value == 89
    reopened.light.checked = False
    assert reopened.tint.value == 56


def test_opaque_surface_preserves_tint_for_glass_and_reset_keeps_name(editor):
    tint = editor.sliders[2][2]
    tint.value = 56
    editor.kinds["solid"].emit("click")
    assert tint.value == 100 and editor.sliders[2][1].text == "100%"
    editor.kinds["solid"].emit("click")
    style = editor.card.theme.surface_style
    assert not tint.enabled and style.tint_opacity == 0.56
    face = style.to_scene_node("card", editor.card.bounds, editor.card.theme).children[-1]
    assert face.key == "card:surface" and face.fill.a == 1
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
            assert editor.appearance_button.bounds.right < editor.effects_button.bounds.x
            assert editor.effects_button.bounds.right < editor.lighting_button.bounds.x
            assert editor.lighting_button.bounds.right <= window.width
            for rows in (editor.sliders, editor.effect_rows.values(), editor.light_rows.values()):
                bottom = editor.effects_button.bounds.bottom
                for title, value, slider, _ in rows:
                    assert bottom < title.bounds.y
                    assert title.bounds.right < value.bounds.x
                    assert title.bounds.bottom <= slider.bounds.y
                    assert slider.bounds.height >= slider.thumb_size
                    bottom = slider.bounds.bottom
                assert bottom < editor.light.bounds.y
            assert bottom < editor.preset_title.bounds.y
            right = 0
            for button in editor.presets.values():
                assert right < button.bounds.x
                assert editor.preset_title.bounds.bottom < button.bounds.y
                assert button.bounds.bottom < editor.light.bounds.y
                right = button.bounds.right
            assert right <= window.width
            assert editor.reset.bounds.bottom <= window.height
            assert editor.save.bounds.bottom <= editor.card.bounds.bottom
            assert editor.heading.bounds.right < editor.separate.bounds.x
            assert editor.separate.bounds.right < editor.card.bounds.right
            assert editor.separate.bounds.bottom < editor.caption.bounds.y
            assert editor.card.bounds.right < editor.appearance_button.bounds.x
    finally:
        app.stop()


def test_compact_layout_keeps_controls_reachable_and_restores_labels(editor):
    window = editor.window
    original = editor.package()
    for width, height in (
        (600, 280),
        (608, 284),
        (650, 342),
        (1110, 379),
        (600, 380),
        (650, 610),
        (600, 706),
        (1110, 706),
    ):
        window.resize(width, height)
        assert (window.width, window.height) == (width, height)
        assert editor.brand.bounds.right < editor.undo_button.bounds.x
        assert editor.open_button.bounds.bottom < editor.card.bounds.y
        assert editor.heading.bounds.right < editor.separate.bounds.x
        assert editor.separate.bounds.bottom < editor.caption.bounds.y
        assert editor.caption.bounds.bottom <= editor.name.bounds.y
        assert editor.name.bounds.bottom < editor.motion.bounds.y
        assert editor.motion.bounds.bottom < editor.save.bounds.y
        assert editor.save.bounds.bottom < editor.card.bounds.bottom < editor.status.bounds.y
        assert (
            editor.hex_input.bounds.x
            > max(button.bounds.right for button in editor.swatches.values())
            or editor.hex_input.bounds.bottom <= next(iter(editor.swatches.values())).bounds.y
        )
        for tab, panel in editor.panels:
            tab.emit("click")
            assert panel.visible
            bottom = tab.bounds.bottom
            for title, value, slider, _ in editor.fields.values():
                if slider.parent is not panel:
                    continue
                assert bottom < title.bounds.y
                assert title.bounds.right < value.bounds.x
                assert title.bounds.bottom <= slider.bounds.y
                assert slider.bounds.height >= slider.thumb_size
                bottom = slider.bounds.bottom
            assert bottom < editor.light.bounds.y
            if panel is editor.lighting:
                if editor.preset_title.visible:
                    assert bottom < editor.preset_title.bounds.y
                    bottom = editor.preset_title.bounds.bottom
                for button in editor.presets.values():
                    assert bottom < button.bounds.y < button.bounds.bottom < editor.light.bounds.y
            for widget in (*panel.children, editor.save, editor.reset, editor.light):
                if not widget.visible or not widget.focusable or not widget.enabled:
                    continue
                b = widget.bounds
                assert 0 <= b.x < b.right <= width and 0 <= b.y < b.bottom <= height
                hit = window.scene.hit_test(Point(b.x + b.width / 2, b.y + b.height / 2))
                assert hit.key == widget.key
    assert editor.accent_title.visible and editor.material_title.visible
    assert editor.preset_title.visible
    assert editor.package() == original


def test_switching_panels_moves_focus_out_of_the_hidden_panel(editor):
    editor.window.focus_component(editor.hex_input)
    editor.show_effects(True)
    assert editor.window.focused_component is editor.effects_button
    assert editor.window.focus_next() is editor.lighting_button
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


@pytest.mark.parametrize("running", [False, True])
@pytest.mark.parametrize(
    "primary_scale, target_scale, expected",
    [(1, 2, (928, 444)), (2, 1, (1110, 706)), (1, 1.5, (1110, 706))],
)
def test_initial_size_uses_the_actual_window_display(
    editor, monkeypatch, running, primary_scale, target_scale, expected
):
    app = editor.app
    backend = app.platform_backend
    primary = DisplayInfo(
        "primary", 1920, 1080, primary=True, scale=primary_scale, work_height=1000
    )
    if target_scale == 2:
        secondary = DisplayInfo("secondary", 1920, 1080, scale=target_scale, work_height=1000)
    else:
        secondary = DisplayInfo("secondary", 3840, 2160, scale=target_scale)
    monkeypatch.setattr(backend, "displays", lambda: (primary, secondary))
    monkeypatch.setattr(backend, "window_display", lambda _: secondary)
    monkeypatch.setattr(backend, "window_scale", lambda _: secondary.scale)
    if running:
        app.start()
    opened = type(editor)(app, app.renderer, artwork=editor.artwork)
    if not running:
        app.start()
    window = opened.window
    assert window.display == secondary
    assert window.scale == target_scale
    assert (window.width, window.height) == expected
    client = backend._windows[window.native_handle]
    assert (client.min_width, client.min_height) == (
        round(window.min_width * target_scale),
        round(window.min_height * target_scale),
    )
    surface = app.renderer.surfaces[window.native_handle.value]
    assert (client.width, client.height) == window.pixel_size == (surface.width, surface.height)
    assert window.pixel_width <= secondary.effective_work_width
    assert window.pixel_height <= secondary.effective_work_height
    assert opened.reset.bounds.bottom <= window.height

    # A subsequent user resize must not be overwritten when showing the window again.
    window.resize(1000, 500)
    window.hide()
    window.show()
    assert (window.width, window.height) == (1000, 500)


def test_reselecting_active_glass_keeps_the_other_material(editor):
    editor.separate.checked = True
    editor.light.checked = True
    editor.kinds["solid"].emit("click")
    editor.light.checked = False
    editor.separate.checked = False
    before = editor.package()
    assert before.default.surface_style.kind == "glass"
    assert before.themes["light"].surface_style.kind == "solid"
    editor.kinds["glass"].emit("click")
    assert editor.package() == before
    editor.kinds["acrylic"].emit("click")
    assert all(t.surface_style.kind == "acrylic" for t in editor.package().themes.values())


def test_lighting_controls_preview_and_save_only_the_selected_design(editor):
    original = editor.package()
    editor.separate.checked = True
    editor.kinds["acrylic"].emit("click")
    editor.lighting_button.emit("click")
    sliders = {key: row[2] for key, row in editor.light_rows.items()}
    assert {k: (s.minimum, s.maximum, s.step, s.value) for k, s in sliders.items()} == {
        "glow_opacity": (0, 100, 1, 10),
        "border_opacity": (0, 100, 1, 70),
        "border_width": (0, 16, 0.25, 1),
        "grain_samples": (0, 96, 1, 64),
        "reflection": (0, 100, 1, 0),
    }
    sliders["glow_opacity"].value = 37
    sliders["border_opacity"].value = 83
    sliders["border_width"].value = 2.75
    sliders["grain_samples"].value = 96
    sliders["reflection"].value = 39
    editor.effects_button.emit("click")
    editor.effect_rows["glow_radius"][2].value = 41
    expected = replace(
        original.default.surface_style,
        kind="acrylic",
        glow_radius=41,
        glow_opacity=0.37,
        border_opacity=0.83,
        border_width=2.75,
        grain_samples=96,
        reflection=0.39,
    )
    assert editor.card.theme.surface_style == expected
    saved = ThemePackage.loads(editor.package().dumps())
    assert saved.default == editor.card.theme
    assert saved.themes["light"] == original.themes["light"]
    editor.light.toggle()
    editor.light.toggle()
    assert editor.package() == saved
    editor.reset.emit("click")
    assert editor.package() == original


def test_lighting_preserves_imported_precision_until_each_control_is_edited(editor):
    source = custom_package(editor)
    light = source.themes["light"]
    style = replace(
        light.surface_style,
        kind="acrylic",
        glow_opacity=0.255555555555,
        border_opacity=0.827,
        border_width=0.375,
        reflection=0.827,
    )
    light = replace(light, surface_style=style)
    source = replace(source, themes={**source.themes, "light": light})
    opened = type(editor)(editor.app, editor.app.renderer, ThemePackage.loads(source.dumps()))
    opened.lighting_button.emit("click")
    opened.light.toggle()
    assert opened.card.theme == light
    assert opened.light_rows["border_width"][1].text.startswith("≈")
    _, label, slider, _ = opened.light_rows["reflection"]
    assert label.text == slider.accessible_value_text == "≈83%"
    opened.light.toggle()
    assert opened.package() == source
    opened.light.toggle()
    opened.light_rows["grain_samples"][2].value = 17
    edited = replace(light, surface_style=replace(style, grain_samples=17))
    expected = replace(source, themes={**source.themes, "light": edited}, default_theme="light")
    assert opened.package() == expected
    saved = ThemePackage.loads(opened.package().dumps())
    reopened = type(editor)(editor.app, editor.app.renderer, saved)
    assert reopened.package() == expected
    reopened.light_rows["border_width"][2].value = 1.25
    assert reopened.card.theme.surface_style == replace(edited.surface_style, border_width=1.25)
    assert reopened.light_rows["border_width"][1].text == "1,25 px"


def test_lighting_presets_apply_together_and_respect_independent_variants(editor):
    editor.separate.checked = True
    editor.change(kind="acrylic")
    editor.light_rows["grain_samples"][2].value = 43
    editor.light_rows["reflection"][2].value = 72
    editor.effect_rows["glow_radius"][2].value = 0
    editor.hex_input.value = "#A4"
    editor.lighting_button.emit("click")
    original = editor.package()
    scenes = []
    editor.window.on("scene_changed", lambda _: scenes.append(editor.card.theme))
    editor.presets["Neon"].emit("click")
    neon = replace(
        original.default.surface_style,
        glow_radius=64,
        glow_opacity=0.74,
        border_opacity=0.95,
        border_width=2.5,
    )
    assert scenes == [replace(original.default, surface_style=neon)]
    assert editor.hex_input.value == "#A4" and "HEX" in editor.status.text
    assert editor.effect_rows["glow_radius"][2].value == 64
    assert editor.light_rows["glow_opacity"][2].enabled
    assert editor.light_rows["border_width"][1].text == "2,5 px"
    assert editor.package().themes["light"] == original.themes["light"]
    editor.hex_input.value = "#72E7CA"
    saved = ThemePackage.loads(editor.package().dumps())
    other = type(editor)(editor.app, editor.app.renderer, saved)
    assert other.presets["Neon"].accessible_description == "Wybrano"
    other.light_rows["border_width"][2].value = 2
    assert other.presets["Neon"].accessible_description == "Nie wybrano"
    other.separate.checked = False
    for button in other.presets.values():
        button.emit("click")
        assert button.accessible_description == "Wybrano"
        package = other.package()
        dark = package.default.surface_style
        light = package.themes["light"].surface_style
        assert dark.glow_radius == light.glow_radius
        assert dark.border_width == light.border_width
        assert dark.grain_samples == 43 and light.grain_samples == 64
        assert dark.reflection == 0.72 and light.reflection == 0
        assert dark.kind == "acrylic" and light.kind == "glass"


def test_lighting_tab_releases_hidden_and_disabled_focus(editor):
    editor.window.focus_component(editor.hex_input)
    editor.lighting_button.emit("click")
    assert editor.lighting.visible and not editor.effects.visible and not editor.basics.visible
    assert editor.window.focused_component is editor.lighting_button
    tree = build_accessibility_tree(editor.root)
    assert tree.find(editor.lighting_button.key).description == "Wybrano"
    assert tree.find(editor.appearance_button.key).description == "Nie wybrano"
    assert tree.find(editor.effects_button.key).description == "Nie wybrano"
    glow, border, width, grain, reflection = (row[2] for row in editor.light_rows.values())
    assert editor.window.focus_next() is glow
    assert not grain.enabled and reflection.enabled
    editor.effect_rows["glow_radius"][2].value = 0
    assert not glow.enabled and editor.window.focused_component is editor.lighting_button
    assert editor.window.focus_next() is border
    width.value = 0
    assert not border.enabled and editor.window.focused_component is editor.lighting_button
    assert editor.window.focus_next() is width
    editor.change(kind="acrylic")
    assert grain.enabled and reflection.enabled
    editor.window.focus_component(grain)
    editor.change(kind="solid")
    assert not grain.enabled and editor.window.focused_component is editor.lighting_button
    assert not reflection.enabled
    editor.effect_rows["glow_radius"][2].value = 26
    width.value = 0.25
    assert glow.enabled and glow.value == 10
    assert border.enabled and border.value == 70
    editor.window.focus_component(glow)
    editor.effects_button.emit("click")
    assert not editor.lighting.visible and editor.window.focused_component is editor.effects_button
    editor.lighting_button.emit("click")
    editor.window.focus_component(border)
    editor.appearance_button.emit("click")
    assert not editor.lighting.visible
    assert editor.window.focused_component is editor.appearance_button
