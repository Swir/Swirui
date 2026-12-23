"""Exercise Aurora's per-window editing history without a native renderer."""

import runpy
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from swirui import FUTURE_DARK, FUTURE_LIGHT, App, SurfaceStyle, ThemePackage
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton

EXAMPLE = Path(__file__).parents[1] / "examples" / "aurora_theme_editor.py"


@pytest.fixture
def editor():
    app = App(platform_backend=NullPlatformBackend())
    cls = runpy.run_path(str(EXAMPLE))["Aurora"]
    try:
        yield cls(app, app.renderer, artwork=Mock(width=900, height=800))
    finally:
        app.stop()


def _open_another(editor, package):
    return type(editor)(editor.app, editor.app.renderer, package, artwork=editor.artwork)


def _assert_design(editor, expected):
    assert editor.package() == expected
    assert editor.card.theme == expected.default
    assert editor.material == expected.default.surface_style.kind
    assert editor.motion.checked == (not expected.default.reduced_motion)
    assert editor.hex_input.value.upper() == expected.default.palette.accent.upper()


def _ctrl(editor, letter, **modifiers):
    window = editor.window
    event = PlatformEvent(
        PlatformEventKind.KEY_DOWN,
        window.native_handle,
        key_code=ord(letter),
        ctrl=True,
        **modifiers,
    )
    events = []
    stop = window.on("key_down", events.append)
    try:
        window._apply_platform_event(event)
        return events[0].default_prevented
    finally:
        stop()


def test_window_shortcuts_consume_only_available_history_actions(editor):
    editor.app.start()
    initial = editor.package()
    editor.tint.value = 43
    changed = editor.package()
    assert not _ctrl(editor, "Z", alt=True) and not _ctrl(editor, "Z", meta=True)
    assert _ctrl(editor, "Z")
    _assert_design(editor, initial)
    assert not _ctrl(editor, "Z") and not _ctrl(editor, "Y", shift=True)
    assert _ctrl(editor, "Z", shift=True)
    _assert_design(editor, changed)
    editor.window.focus_component(editor.tint)
    assert _ctrl(editor, "z", editing_code=ord("Z")) and _ctrl(editor, "Y")
    _assert_design(editor, changed)
    assert editor.window.focused_component is editor.tint and not _ctrl(editor, "Y")


@pytest.mark.parametrize("field", ["name", "hex_input"])
def test_text_selection_and_both_history_directions_survive_input_shortcuts(editor, field):
    editor.app.start()
    editor.tint.value = 48
    middle = editor.package()
    editor.tint.value = 85
    assert _ctrl(editor, "Z")
    control = getattr(editor, field)
    editor.window.focus_component(control)
    _ctrl(editor, "A")
    assert control.selected_text == control.value
    for letter, shift in (("Z", False), ("Z", True), ("Y", False)):
        assert not _ctrl(editor, letter, shift=shift)
        _assert_design(editor, middle)
        assert editor.window.focused_component is control and control.selected_text == control.value
    assert editor.undo_button.enabled and editor.redo_button.enabled


@pytest.mark.parametrize("interrupt", ["prevent_default", "stop_propagation", "redirect"])
def test_intercepted_key_does_not_undo_a_design(editor, interrupt):
    editor.app.start()
    initial = editor.package()
    editor.tint.value = 40
    editor.window.focus_component(editor.tint)

    def intercept(event):
        if interrupt == "redirect":
            editor.window.focus_component(editor.motion)
        else:
            getattr(event, interrupt)()

    stop = editor.root.on("key_down", intercept, capture=True)
    assert not _ctrl(editor, "Z") and editor.tint.value == 40
    stop()
    assert _ctrl(editor, "Z")
    _assert_design(editor, initial)


def test_drag_is_one_edit_and_returning_to_the_same_tick_preserves_redo(editor):
    editor.app.start()
    window, slider = editor.window, editor.tint
    bounds = slider.bounds
    left = bounds.x + slider.thumb_size / 2
    track = bounds.width - slider.thumb_size

    def pointer(kind, tick):
        event = PlatformEvent(
            kind,
            window.native_handle,
            button=PointerButton.LEFT,
            x=(left + track * tick / 100) * window.scale,
            y=(bounds.y + bounds.height / 2) * window.scale,
        )
        window._apply_platform_event(event)
        assert slider.value == tick

    def drag(end):
        pointer(PlatformEventKind.POINTER_DOWN, 50)
        assert window.pointer_capture_component is slider
        for tick in (27, 35, 58):
            pointer(PlatformEventKind.POINTER_MOVE, tick)
        assert not _ctrl(editor, "Z") and slider.value == 58
        pointer(PlatformEventKind.POINTER_UP, end)
        assert window.pointer_capture_component is None

    slider.value = 50
    before = editor.package()
    drag(63)
    changed = editor.package()
    assert _ctrl(editor, "Z")
    _assert_design(editor, before)
    drag(50)
    _assert_design(editor, before)
    assert editor.redo_button.enabled and _ctrl(editor, "Y")
    _assert_design(editor, changed)


def test_scope_changes_and_repeated_preset_leave_history_and_redo_intact(editor):
    assert not editor.undo_button.enabled and not editor.redo_button.enabled
    editor.light.toggle()
    editor.separate.toggle()
    editor.lighting_button.emit("click")
    assert not editor.undo_button.enabled and not editor.redo_button.enabled
    initial = editor.package()
    editor.presets["Satyna"].emit("click")
    satin = editor.package()
    editor.presets["Satyna"].emit("click")
    editor.presets["Neon"].emit("click")
    neon = editor.package()
    assert initial != satin and satin != neon
    editor.undo_button.emit("click")
    _assert_design(editor, satin)
    editor.presets["Satyna"].emit("click")
    assert editor.undo_button.enabled and editor.redo_button.enabled
    editor.redo_button.emit("click")
    _assert_design(editor, neon)
    editor.undo_button.emit("click")
    editor.undo_button.emit("click")
    _assert_design(editor, initial)
    assert not editor.undo_button.enabled and editor.redo_button.enabled


def test_shared_preset_is_one_step_with_exact_imported_values(editor):
    glass = SurfaceStyle(
        kind="glass",
        glow_radius=55.2,
        glow_opacity=0.255555555555,
        border_width=0.375,
        border_opacity=0.827,
        depth_layers=8,
        depth_spacing=23.5,
        tint_opacity=0.325,
        grain_samples=11,
    )
    acrylic = replace(glass, kind="acrylic", glow_radius=1.25, glow_opacity=0.217, grain_samples=89)
    dark = replace(FUTURE_DARK, control_radius=8.5, surface_style=glass)
    light = replace(FUTURE_LIGHT, font_family="Arial", reduced_motion=True, surface_style=acrylic)
    source = ThemePackage(
        "Poświata",
        {"dark": dark, "light": light, "extra": FUTURE_DARK},
        "light",
        author="Łukasz",
        version="2.0.1",
        description="Dwa materiały",
    )
    opened = _open_another(editor, source)
    opened.separate.checked = False
    opened.lighting_button.emit("click")
    assert not opened.undo_button.enabled and not opened.redo_button.enabled
    opened.presets["Neon"].emit("click")
    themes = dict(source.themes)
    for key in ("dark", "light"):
        style = replace(
            themes[key].surface_style,
            glow_radius=64,
            glow_opacity=0.74,
            border_width=2.5,
            border_opacity=0.95,
        )
        themes[key] = replace(themes[key], surface_style=style)
    expected = replace(source, themes=themes)
    _assert_design(opened, expected)
    assert opened.undo_button.enabled and not opened.redo_button.enabled
    opened.undo_button.emit("click")
    _assert_design(opened, source)
    assert not opened.undo_button.enabled and opened.redo_button.enabled
    assert opened.light_rows["border_width"][1].text.startswith("≈")
    opened.redo_button.emit("click")
    _assert_design(opened, expected)
    assert opened.light_rows["border_width"][2].value == 2.5
    assert opened.undo_button.enabled and not opened.redo_button.enabled


def test_material_motion_hex_and_swatch_replay_in_order_and_new_edit_discards_redo(editor):
    initial = editor.package()
    editor.kinds["solid"].emit("click")
    matte = editor.package()
    assert matte.default.surface_style.kind == "solid" and not editor.tint.enabled
    editor.motion.toggle()
    still = editor.package()
    assert still.default.reduced_motion
    editor.hex_input.value = "#123abc"
    custom = editor.package()
    assert custom.default.palette.accent == "#123ABC"
    editor.swatches["#FFA5CF"].emit("click")
    rose = editor.package()
    assert rose.default.palette.accent == "#FFA5CF"
    for previous in (custom, still, matte, initial):
        editor.undo_button.emit("click")
        _assert_design(editor, previous)
    assert editor.tint.enabled and not editor.undo_button.enabled
    for following in (matte, still, custom, rose):
        editor.redo_button.emit("click")
        _assert_design(editor, following)
    assert not editor.tint.enabled and not editor.redo_button.enabled
    editor.undo_button.emit("click")
    assert editor.redo_button.enabled
    editor.kinds["acrylic"].emit("click")
    assert editor.material == "acrylic" and not editor.redo_button.enabled
    editor.undo_button.emit("click")
    _assert_design(editor, custom)


def test_reset_is_one_reversible_edit_and_keeps_the_current_name(editor):
    initial = editor.package()
    editor.tint.value = 59
    editor.motion.toggle()
    editor.swatches["#B3A0FF"].emit("click")
    editor.name.value = "Nowa nazwa"
    draft = editor.package()
    reset = replace(initial, name=editor.name.value)
    editor.reset.emit("click")
    _assert_design(editor, reset)
    editor.undo_button.emit("click")
    _assert_design(editor, draft)
    editor.redo_button.emit("click")
    _assert_design(editor, reset)
    assert editor.name.value == "Nowa nazwa" and not editor.redo_button.enabled


@pytest.mark.parametrize("changed", [False, True])
def test_import_reset_preserves_partial_hex_even_without_an_undo_step(editor, changed):
    source = editor.package()
    dark = replace(
        source.default,
        palette=replace(source.default.palette, accent="#abcDefFF", focus="#24FFFF"),
    )
    source = replace(source, themes={**source.themes, "dark": dark})
    opened = _open_another(editor, source)
    if changed:
        opened.hex_input.value = "#40E2BB"
    before = opened.package()
    opened.hex_input.value = "#A4"
    opened.hex_input.select(1, 3)
    opened.reset.emit("click")
    assert opened.package() == source and opened.undo_button.enabled == changed
    if changed:
        opened.undo_button.emit("click")
        assert opened.package() == before and opened.hex_input.value == "#A4"
        opened.redo_button.emit("click")
    assert opened.hex_input.value == "#A4" and opened.hex_input.selected_text == "A4"
    assert "HEX" in opened.status.text and not opened.light.enabled
    opened.hex_input.value = "aBcDeF"
    assert opened.light.enabled and opened.package() == source


def test_reflection_survives_solid_finish_history_and_reopening(editor):
    editor.lighting_button.emit("click")
    _, label, slider, _ = editor.light_rows["reflection"]
    assert slider.accessible_name == "Refleks" and slider.enabled
    slider.value = 100
    assert label.text == slider.accessible_value_text == "100%"
    glass = editor.package()
    assert all(theme.surface_style.reflection == 1 for theme in glass.themes.values())
    editor.window.focus_component(slider)
    editor.change(kind="solid")
    solid = editor.package()
    assert not slider.enabled and editor.window.focused_component is editor.lighting_button
    assert solid.default.surface_style.reflection == 1
    editor.undo_button.emit("click")
    _assert_design(editor, glass)
    assert slider.enabled and slider.value == 100
    editor.undo_button.emit("click")
    assert slider.value == 0 and not editor.undo_button.enabled
    editor.redo_button.emit("click")
    editor.redo_button.emit("click")
    _assert_design(editor, solid)
    opened = _open_another(editor, ThemePackage.loads(solid.dumps()))
    slider = opened.light_rows["reflection"][2]
    assert not slider.enabled and slider.value == 100
    opened.change(kind="acrylic")
    assert slider.enabled and opened.card.theme.surface_style.reflection == 1


@pytest.mark.parametrize("material", ["glass", "acrylic"])
def test_reflection_without_depth_enables_only_tilt_and_releases_focus_on_undo(editor, material):
    editor.app.start()
    editor.change(kind=material)
    editor.sliders[1][2].value = 0
    editor.lighting_button.emit("click")
    reflection = editor.light_rows["reflection"][2]
    axes = ("tilt_x", "tilt_y", "depth_spacing")
    tilt_x, tilt_y, spacing = (editor.effect_rows[k][2] for k in axes)
    editor.window.focus_component(reflection)
    reflection.value = 35
    assert editor.window.focused_component is reflection
    assert tilt_x.enabled and tilt_y.enabled and not spacing.enabled
    editor.effects_button.emit("click")
    editor.window.focus_component(tilt_x)
    assert _ctrl(editor, "Z")
    assert not tilt_x.enabled and not tilt_y.enabled and not spacing.enabled
    assert editor.window.focused_component is editor.effects_button
    assert _ctrl(editor, "Y")
    assert editor.window.focus_next() is editor.lighting_button
    assert editor.window.focus_next() is tilt_x
    assert editor.window.focus_next() is tilt_y
    editor.change(kind="solid")
    assert editor.window.focused_component is editor.effects_button
    assert not tilt_x.enabled and not tilt_y.enabled and not spacing.enabled
    editor.sliders[1][2].value = 2
    assert tilt_x.enabled and tilt_y.enabled and spacing.enabled


def test_history_never_overwrites_name_or_partial_hex_and_is_bounded(editor):
    editor.name.value = ""
    editor.hex_input.value = "#A4"
    editor.tint.value = 0
    for value in range(1, 71):
        editor.tint.value = value
    for _ in range(64):
        editor.undo_button.emit("click")
    assert not editor.undo_button.enabled and editor.tint.value == 6
    assert editor.hex_input.value == "#A4" and "HEX" in editor.status.text
    assert not editor.name.value and editor.card.theme.surface_style.tint_opacity == 0.06
    editor.redo_button.emit("click")
    assert editor.tint.value == 7 and editor.hex_input.value == "#A4"


def test_editor_setting_values_share_the_slider_edge_across_panels(editor):
    for size in ((600, 280), (1110, 706)):
        editor.window.resize(*size)
        for _, panel in editor.panels:
            editor.show_panel(panel)
            for title, value, slider, _ in editor.fields.values():
                if value.parent is panel:
                    line = value.build_scene_node().children[0]
                    assert line.text == value.text
                    assert title.bounds.right < line.bounds.x
                    assert line.bounds.right == pytest.approx(slider.bounds.right)


def test_history_toolbar_focus_stays_on_enabled_actions_and_fits_after_resize(editor):
    toolbar = (editor.undo_button, editor.redo_button, editor.background_button, editor.open_button)
    editor.tint.value = 38
    editor.window.focus_component(editor.undo_button)
    editor.undo_button.emit("click")
    assert editor.window.focused_component is editor.redo_button
    editor.redo_button.emit("click")
    assert editor.window.focused_component is editor.undo_button
    for w, h in ((650, 380), (650, 706), (1110, 380), (1110, 706)):
        editor.window.resize(w, h)
        right = editor.brand.bounds.right
        for button in toolbar:
            box = button.bounds
            assert right < box.x < box.right <= editor.preview.bounds.right
            assert 0 <= box.y < box.bottom < editor.card.bounds.y
            right = box.right


def test_background_failure_and_retry_are_independent_of_history_and_export(
    editor, tmp_path, monkeypatch
):
    before = editor.package()
    editor.tint.value = 41
    edited = editor.package()
    first = editor.sky.resource_id
    original_size = editor.sky.pixel_size
    visual = Mock(width=1350, height=1200)
    visual.register_frame.side_effect = [RuntimeError("upload failed"), None, None]
    decode = Mock(return_value=visual)
    monkeypatch.setitem(editor.change_background.__func__.__globals__, "decode_image", decode)

    def change():
        editor.background_button.emit("click")
        return editor.sky.resource_id

    assert change() == first and editor.backdrop == "Zorza" and editor.status.text
    assert editor.package() == edited and editor.sky.pixel_size == original_size
    dawn = change()
    assert dawn != first and not editor.status.text and editor.backdrop == "Świt"
    assert editor.sky.pixel_size == (1350, 1200)
    prism = change()
    assert prism not in (dawn, first) and editor.backdrop == "Pryzmat"
    assert change() == first and editor.sky.pixel_size == original_size
    assert change() == dawn
    assert editor.package() == edited
    editor.undo_button.emit("click")
    assert (
        editor.package() == before
        and editor.sky.resource_id == dawn
        and not editor.undo_button.enabled
    )

    path = tmp_path / "motyw.json"
    before.save(path)
    monkeypatch.setattr("swirui.Window.choose_open_file", Mock(return_value=path))
    other = editor.open_theme()
    assert other and other.sky.resource_id == first
    other.background_button.emit("click")
    other.background_button.emit("click")
    assert other.sky.resource_id == prism and editor.sky.resource_id == dawn
    assert other.package() == before and not other.undo_button.enabled
    assert decode.call_count == visual.register_frame.call_count == 3
    assert decode.call_args_list[1].args[0] != decode.call_args_list[2].args[0]
    other.window.close()
    editor.redo_button.emit("click")
    assert editor.package() == edited


def test_opening_a_copy_never_shares_undo_or_redo(editor):
    initial = editor.package()
    editor.tint.value = 62
    draft = editor.package()
    other = _open_another(editor, draft)
    assert not other.undo_button.enabled and not other.redo_button.enabled
    other.motion.toggle()
    changed = other.package()
    editor.undo_button.emit("click")
    _assert_design(editor, initial)
    _assert_design(other, changed)
    other.undo_button.emit("click")
    _assert_design(other, draft)
    editor.tint.value = 88
    assert not editor.redo_button.enabled and other.redo_button.enabled
    other.redo_button.emit("click")
    _assert_design(other, changed)
    assert editor.package().default.surface_style.tint_opacity == 0.88
