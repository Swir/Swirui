"""Exercise Halo Lab's live preview and its generated card without opening a window."""

import sys
from pathlib import Path
from runpy import run_path

import pytest

import swirui as ui
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Bloom, Color, Glow, Point


@pytest.fixture
def lab(monkeypatch, request):
    script = Path(__file__).parents[1] / "examples" / "halo_lab.py"
    monkeypatch.setattr("swirui.app.create_platform_backend", NullPlatformBackend)
    monkeypatch.setattr(ui.App, "run", lambda self: 0)
    monkeypatch.setattr(sys, "argv", [str(script), *getattr(request, "param", [])])
    demo = run_path(str(script))
    with demo["app"]:
        yield demo


def _press(window, control, key):
    window.focus_component(control)
    window._apply_platform_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, window.native_handle, key_code=key)
    )


def _check_snippet(lab):
    namespace = {}
    exec(lab["code"].value, namespace)
    card, preview = namespace["card"], lab["disk"]
    assert isinstance(card, ui.Card)
    assert card.shadow == preview.shadow and card.glow == preview.glow
    assert card.background == preview.background and card.border_color == preview.border_color
    assert card.corner_radius == preview.corner_radius


def _pair(lab):
    return tuple(swatch.hex_value for swatch in lab["swatches"])


@pytest.mark.parametrize("lab", [["--lang", "pl"]], indirect=True)
def test_language_switch_preserves_the_edited_preview_and_code(lab):
    language, disk = lab["language"], lab["disk"]
    assert language.selected_index == 1 and language.accessible_name == "Język"
    assert lab["heading"].text == "Światło" and lab["reset"].text == "Przywróć"
    assert lab["settings"]["angle"][0].accessible_name == "Kierunek"
    assert lab["dial"].accessible_name == "Kierunek"
    lab["palette"].selected_index = 1
    lab["settings"]["power"][0].value = 43
    effects = disk.shadow, disk.glow
    lab["source"].emit("click")
    code = lab["code"]
    assert code.visible and code.read_only and lab["source"].text == "Edytuj"
    before = code.value
    _press(lab["window"], language, 0x25)  # Left
    assert lab["words"].language == "en" and lab["source"].text == "Edit"
    assert code.accessible_name == "Python for the card" and code.value == before
    assert (disk.shadow, disk.glow) == effects
    lab["source"].emit("click")
    assert not code.visible and lab["palette"].selected_index == 1
    assert lab["settings"]["angle"][0].accessible_name == "Direction"
    assert lab["dial"].accessible_name == "Direction"
    assert lab["dial"].accessible_description == lab["hint"].text
    assert lab["settings"]["power"][0].value == 43


def test_dial_and_slider_drive_the_same_live_shadow_across_zero(lab):
    window, dial, disk = lab["window"], lab["dial"], lab["disk"]
    angle, _, readout, *_ = lab["settings"]["angle"]
    assert angle.maximum == 359 and angle.value == dial.value == 45
    angle.value = 90
    assert dial.value == 90 and disk.shadow.offset == Point(0, 32)
    dial.value = 180
    assert angle.value == 180 and readout.text == "180°"
    assert disk.shadow.offset == Point(-32, 0)
    _press(window, angle, 0x23)  # End
    assert dial.value == angle.value == 359
    _press(window, dial, 0x27)  # Right
    assert dial.value == angle.value == 0 and disk.shadow.offset == Point(32, 0)
    _press(window, dial, 0x25)  # Left
    assert dial.value == angle.value == 359 and readout.text == "359°"


def test_dragging_the_preview_updates_the_visible_python_and_hidden_slider(lab):
    window, dial = lab["window"], lab["dial"]
    window.resize(784, 500)
    lab["source"].emit("click")
    angle = lab["settings"]["angle"][0]
    assert not angle.visible and lab["code"].visible
    thumb, box = dial.thumb_center(), dial.bounds

    def pointer(kind, x, y):
        window._apply_platform_event(PlatformEvent(
            kind, window.native_handle, x=x, y=y, button=PointerButton.LEFT,
        ))

    pointer(PlatformEventKind.POINTER_DOWN, thumb.x, thumb.y)
    assert window.pointer_capture_component is dial
    pointer(PlatformEventKind.POINTER_MOVE, box.x + box.width / 2, box.y + 12)
    assert angle.value == dial.value == 270 and lab["disk"].shadow.offset == Point(0, -32)
    _check_snippet(lab)
    pointer(PlatformEventKind.POINTER_UP, box.right - 12, box.y + box.height / 2)
    assert window.pointer_capture_component is None and angle.value == dial.value == 0
    _check_snippet(lab)


@pytest.mark.parametrize(("profile", "effect"), [(0, Glow), (1, Bloom)])
def test_exported_card_recreates_edited_disabled_and_reset_effects(lab, profile, effect):
    disk, enabled = lab["disk"], lab["enabled"]
    original = disk.shadow, disk.glow
    lab["palette"].selected_index = 2
    lab["profile"].selected_index = profile
    for key, value in (("radius", 100), ("power", 73), ("offset", 19), ("angle", 134)):
        lab["settings"][key][0].value = value
    assert isinstance(disk.glow, effect)
    assert disk.glow.color == Color.from_srgb_hex("#E52B5E").with_alpha(.73)
    assert disk.shadow.color == Color.from_srgb_hex("#FFAE38").with_alpha(.73)
    lab["source"].emit("click")
    assert lab["code"].visible and not lab["palette"].visible
    _check_snippet(lab)
    enabled.checked = False
    assert disk.shadow is None and disk.glow is None
    _check_snippet(lab)
    lab["reset"].emit("click")
    assert enabled.checked and (disk.shadow, disk.glow) == original
    assert lab["profile"].selected_index == lab["palette"].selected_index == 0
    _check_snippet(lab)


def test_disabling_effects_preserves_adjustments_for_reactivation(lab):
    dial, disk = lab["dial"], lab["disk"]
    dial.value = 270
    lab["settings"]["offset"][0].value = 51
    assert disk.shadow.offset == Point(0, -51)
    effects = disk.shadow, disk.glow
    controls = [dial, lab["profile"], lab["palette"], *(row[0] for row in lab["settings"].values())]
    lab["enabled"].checked = False
    assert all(not control.enabled for control in controls)
    assert not lab["hint"].visible
    assert disk.shadow is disk.glow is None
    lab["enabled"].checked = True
    assert all(control.enabled for control in controls)
    assert (disk.shadow, disk.glow) == effects
    lab["reset"].emit("click")
    assert dial.value == lab["settings"]["angle"][0].value == 45
    assert lab["settings"]["offset"][0].value == 32


def test_editing_both_lights_is_live_and_cancel_restores_the_whole_pair(lab):
    glow, shadow = lab["swatches"]
    disk, plane = lab["disk"], lab["plane"]
    lab["settings"]["power"][0].value = 37
    original_pair = _pair(lab)
    original_effects = disk.glow, disk.shadow
    tools = [lab[key] for key in ("plane", "hex_input", "swap", "done", "cancel")]
    adjustments = [lab[key] for key in ("source", "reset", "palette", "profile")]
    adjustments.extend(row[0] for row in lab["settings"].values())
    glow.emit("click")
    assert all(item.visible for item in tools) and not any(item.visible for item in adjustments)
    assert glow.selected and not shadow.selected and not plane.show_alpha
    assert plane.hex_value == glow.hex_value
    plane.set_hex("#0a83be")
    assert _pair(lab) == ("#0A83BE", original_pair[1])
    assert disk.glow.color == Color.from_srgb_hex("#0A83BE").with_alpha(.37)
    assert disk.shadow == original_effects[1]
    shadow.emit("click")
    assert shadow.selected and not glow.selected and plane.hex_value == shadow.hex_value
    lab["hex_input"].value = "ef1c32"
    assert plane.hex_value == shadow.hex_value == "#EF1C32"
    assert disk.shadow.color == Color.from_srgb_hex("#EF1C32").with_alpha(.37)
    lab["swap"].emit("click")
    assert _pair(lab) == ("#EF1C32", "#0A83BE")
    assert disk.glow.color == Color.from_srgb_hex("#EF1C32").with_alpha(.37)
    assert disk.shadow.color == Color.from_srgb_hex("#0A83BE").with_alpha(.37)
    lab["cancel"].emit("click")
    assert _pair(lab) == original_pair and (disk.glow, disk.shadow) == original_effects
    assert not any(item.visible for item in tools) and all(item.visible for item in adjustments)


@pytest.mark.parametrize("partial", ["#fa", "a0x044"])
def test_invalid_hex_survives_translation_and_resize_until_the_plane_repairs_it(lab, partial):
    field, plane, disk = lab["hex_input"], lab["plane"], lab["disk"]
    lab["swatches"][1].emit("click")
    field.value = "#ac00f3"
    assert _pair(lab)[1] == plane.hex_value == "#AC00F3"
    valid = _pair(lab), disk.glow, disk.shadow
    field.value = partial
    assert not lab["done"].enabled
    lab["language"].selected_index = 1
    lab["window"].resize(784, 500)
    assert field.value == partial and not lab["done"].enabled
    assert (_pair(lab), disk.glow, disk.shadow) == valid
    active = lab["swatches"][1].accessibility_snapshot()
    assert active.selected and active.value_text == "#AC00F3"
    plane.set_hex("#D33117")
    assert lab["done"].enabled and _pair(lab)[1] == "#D33117"
    assert field.value.lstrip("#").upper() == "D33117"
    lab["done"].emit("click")
    assert not plane.visible and _pair(lab)[1] == "#D33117"


@pytest.mark.parametrize("target", ["hex_input", "plane"])
def test_escape_cancels_edits_from_either_color_control(lab, target):
    original = _pair(lab)
    lab["swatches"][0].emit("click")
    lab["plane"].set_hex("#292B86")
    lab["swap"].emit("click")
    assert _pair(lab) != original
    if target == "hex_input":
        lab["hex_input"].value = "#a2"
    _press(lab["window"], lab[target], 0x1B)
    assert _pair(lab) == original and not lab["plane"].visible and lab["source"].visible


def test_cancelling_mid_drag_cannot_leak_the_old_pointer_into_a_new_editor(lab):
    window, plane = lab["window"], lab["plane"]
    original = _pair(lab)
    lab["swatches"][0].emit("click")
    box = plane.plane_bounds()

    def point(kind, x):
        window._apply_platform_event(PlatformEvent(
            kind, window.native_handle, x=x, y=box.y + 20, button=PointerButton.LEFT,
        ))

    point(PlatformEventKind.POINTER_DOWN, box.x + 15)
    assert window.pointer_capture_component is plane and _pair(lab) != original
    _press(window, plane, 0x1B)
    assert window.pointer_capture_component is None and _pair(lab) == original
    lab["swatches"][1].emit("click")
    point(PlatformEventKind.POINTER_MOVE, box.right - 15)
    point(PlatformEventKind.POINTER_UP, box.right - 15)
    assert _pair(lab) == original and plane.hex_value == original[1]


def test_precision_hint_follows_language_and_color_editing(lab):
    assert lab["plane"].drag_preview and "Shift" not in lab["hint"].text
    lab["swatches"][1].emit("click")
    assert "Shift" in lab["plane"].accessible_description
    assert "Shift" in lab["hint"].text
    english = lab["hint"].text
    lab["language"].selected_index = 1
    assert "Shift" in lab["hint"].text != english
    lab["done"].emit("click")
    assert lab["hint"].text == lab["dial"].accessible_description
    assert "Shift" not in lab["hint"].text


def test_original_preview_keeps_edits_until_done_and_tracks_the_session(lab):
    original = _pair(lab)
    disk, compare = lab["disk"], lab["compare"]
    before = disk.glow, disk.shadow
    assert not compare.visible
    lab["swatches"][0].emit("click")
    lab["hex_input"].value = "#012345"
    after = disk.glow, disk.shadow
    assert before != after and compare.visible
    compare.checked = True
    lab["language"].selected_index = 1
    assert lab["reading"].text == "Oryginał"
    assert _pair(lab) == ("#012345", original[1]) and (disk.glow, disk.shadow) == before
    lab["done"].emit("click")
    assert not compare.visible and not compare.checked and (disk.glow, disk.shadow) == after
    lab["swatches"][1].emit("click")
    lab["plane"].set_hex("#000000")
    compare.checked = True
    assert (disk.glow, disk.shadow) == after
    lab["swap"].emit("click")
    assert not compare.checked and (disk.glow, disk.shadow) != after
    lab["cancel"].emit("click")
    assert (disk.glow, disk.shadow) == after


def test_committed_colors_belong_to_the_palette_and_export_with_the_card(lab):
    disk, palette, enabled = lab["disk"], lab["palette"], lab["enabled"]
    initial = _pair(lab), disk.glow, disk.shadow
    lab["profile"].selected_index = 1
    lab["settings"]["radius"][0].value = 136
    for swatch, value in zip(lab["swatches"], ("#374DE2", "#F48013"), strict=True):
        swatch.emit("click")
        lab["hex_input"].value = value
    lab["done"].emit("click")
    assert _pair(lab) == ("#374DE2", "#F48013") and isinstance(disk.glow, Bloom)
    edited = _pair(lab), disk.glow, disk.shadow
    palette.selected_index = 1
    assert _pair(lab) == ("#157FFF", "#32FFD0")
    palette.selected_index = 0
    assert (_pair(lab), disk.glow, disk.shadow) == edited
    lab["source"].emit("click")
    _check_snippet(lab)
    enabled.checked = False
    assert disk.glow is disk.shadow is None
    _check_snippet(lab)
    enabled.checked = True
    assert (_pair(lab), disk.glow, disk.shadow) == edited
    _check_snippet(lab)
    lab["source"].emit("click")
    lab["reset"].emit("click")
    assert (_pair(lab), disk.glow, disk.shadow) == initial


@pytest.mark.parametrize("size", [(784, 500), (784, 720), (1440, 900)])
def test_resize_keeps_controls_inside_and_the_preview_round(lab, size):
    window = lab["window"]
    window.resize(*size)
    for widget in lab["root"].walk():
        box = widget.bounds
        assert 0 <= box.x < box.right <= window.width
        assert 0 <= box.y < box.bottom <= window.height
    disk, dial = lab["disk"].bounds, lab["dial"].bounds
    assert disk.width == disk.height and dial.width == dial.height
    assert disk.width * lab["disk"].visual_scale < dial.width
    assert disk.x + disk.right == dial.x + dial.right
    assert disk.y + disk.bottom == dial.y + dial.bottom
    assert lab["language"].bounds.bottom < dial.y < dial.bottom < lab["hint"].bounds.y
    assert lab["stage"].bounds.right <= lab["palette"].bounds.x
    assert lab["reset"].bounds.right < lab["source"].bounds.x


def test_widest_halo_fits_the_stage_at_minimum_window_size(lab):
    lab["window"].resize(784, 500)
    lab["settings"]["radius"][0].value = 192
    disk, stage = lab["disk"], lab["stage"].bounds
    x = (disk.bounds.x + disk.bounds.right) / 2
    y = (disk.bounds.y + disk.bounds.bottom) / 2
    # 124 px disk radius + 1 px spread + 192 px halo.
    available = min(x - stage.x, stage.right - x, y - stage.y, stage.bottom - y)
    assert 317 * disk.visual_scale <= available


def test_save_then_reopen_exact_lighting_and_preview_in_either_language(lab, tmp_path, monkeypatch):
    dest = tmp_path / "Światło motywu.swirui-theme.json"
    monkeypatch.setattr(ui.Window, "choose_save_file", lambda *a, **kw: str(dest))
    monkeypatch.setattr(ui.Window, "choose_open_file", lambda *a, **kw: str(dest))
    lab["palette"].selected_index = 1
    lab["swatches"][1].emit("click")
    assert not lab["save"].enabled and not lab["open_button"].enabled
    lab["save"].emit("click")
    assert not dest.exists()
    lab["plane"].set_hex("#AC64FF")
    lab["done"].emit("click")
    lab["settings"]["power"][0].value = 87
    lab["profile"].selected_index = 1
    lab["view"].emit("click")
    assert lab["sample"].visible and not lab["dial"].visible
    lab["turn"].emit("click")
    expected = ui.CardLighting(glow_color="#157FFF", shadow_color="#AC64FF", profile="bloom",
                               intensity=.87, angle=90)
    assert lab["sample"].theme.card_lighting == expected
    lab["save"].emit("click")
    assert "Saved" in lab["hint"].text
    source = ui.ThemePackage.load(dest)
    assert set(source.themes) == {"dark", "light"}
    assert all(t.card_lighting == expected for t in source.themes.values())
    assert source.default == lab["sample"].theme
    lab["reset"].emit("click")
    assert lab["current_light"]() == ui.CardLighting() and lab["dial"].visible
    lab["open_button"].emit("click")
    assert lab["sample"].visible and lab["sample"].theme == source.default
    assert lab["current_light"]() == expected
    assert lab["palette"].selected_index == 1
    assert expected.effects() == (lab["disk"].shadow, lab["disk"].glow)
    lab["language"].selected_index = 1
    assert "Otwarto" in lab["hint"].text
    assert lab["view"].text == "Pokrętło" and lab["save"].text == "Zapisz jako…"
    lab["source"].emit("click")
    _check_snippet(lab)


def test_edit_a_package_preserves_variants_and_fractional_tokens(lab, tmp_path):
    from dataclasses import replace

    light = ui.CardLighting(
        "#2a5aff", "#30abcd", "bloom", 82.125, .53789, 42.98123, 359.875, enabled=False,
    )
    theme = replace(
        ui.FUTURE_DARK, card_lighting=light, reduced_motion=True, control_radius=12.25,
        button_style=ui.ButtonStyle(colors=("#304080", "#2ABBFF"), angle=15.32),
        surface_style=ui.SurfaceStyle(kind="acrylic", depth_layers=2, reflection=.6),
    )
    package = ui.ThemePackage("Night", {"print": ui.FUTURE_LIGHT, "night": theme}, "night",
                              author="SwirUI", description="Preserve me", version="7.2")
    source = tmp_path / "source.json"
    package.save(source)
    lab["load_package"](source)
    assert lab["export_theme"]() == package and lab["sample"].theme == theme
    assert lab["disk"].shadow is lab["disk"].glow is None
    assert not lab["turn"].enabled and lab["save"].enabled
    lab["enabled"].checked = True
    lab["source"].emit("click")
    _check_snippet(lab)
    assert lab["export_theme"]().default.card_lighting == replace(light, enabled=True)
    lab["source"].emit("click")
    lab["settings"]["radius"][0].value = 84
    expected = replace(theme, card_lighting=replace(light, enabled=True, radius=84))
    assert lab["export_theme"]() == replace(package, themes={**package.themes, "night": expected})
    lab["turn"].emit("click")
    rotated = replace(light, enabled=True, radius=84, angle=44.875)
    assert lab["sample"].theme.card_lighting == rotated
    assert lab["export_theme"]().default.card_lighting == rotated
    assert lab["dial"].value == 45
    assert ui.ThemePackage.load(source) == package


def test_add_light_to_old_theme_without_overwriting_its_style(lab, tmp_path):
    from dataclasses import replace

    old = replace(ui.FUTURE_LIGHT, surface_style=ui.SurfaceStyle(kind="glass", tilt_x=21),
                  button_style=ui.ButtonStyle(gloss=.35))
    path = tmp_path / "before.json"
    ui.ThemePackage("Original", {"day": old}, "day").save(path)
    lab["palette"].selected_index = 2
    light = lab["current_light"]()
    lab["load_package"](path)
    assert lab["sample"].theme == replace(old, card_lighting=light)
    assert lab["export_theme"]().default == lab["sample"].theme


def test_failed_or_cancelled_dialog_preserves_the_design(lab, tmp_path, monkeypatch):
    invalid = tmp_path / "invalid.json"
    invalid.write_text("{}", encoding="utf-8")
    before = lab["export_theme"]()
    for action in ("save", "open_button"):
        method = "choose_save_file" if action == "save" else "choose_open_file"
        monkeypatch.setattr(ui.Window, method, lambda *a, **kw: None)
        lab[action].emit("click")
        assert lab["export_theme"]() == before
    monkeypatch.setattr(ui.Window, "choose_open_file", lambda *a, **kw: str(invalid))
    lab["open_button"].emit("click")
    assert "Could not open" in lab["hint"].text and not lab["sample"].visible
    monkeypatch.setattr(ui.Window, "choose_save_file", lambda *a, **kw: str(tmp_path))
    lab["save"].emit("click")
    assert "Could not save" in lab["hint"].text and lab["export_theme"]() == before


@pytest.mark.parametrize("size", [(784, 500), (1040, 640), (1440, 960)])
def test_live_card_is_clear_of_actions_and_edits_use_the_same_light(lab, size):
    lab["window"].resize(*size)
    lab["view"].emit("click")
    card = lab["sample"]
    assert lab["language"].bounds.bottom < card.bounds.y
    assert card.bounds.bottom < lab["hint"].bounds.y
    assert lab["hint"].bounds.bottom < lab["view"].bounds.y
    assert lab["turn"].bounds.intersection(card.bounds) == lab["turn"].bounds
    lab["swatches"][0].emit("click")
    original = card.theme
    lab["plane"].set_hex("#FF2211")
    assert card.theme.card_lighting.glow_color == "#FF2211"
    lab["compare"].checked = True
    assert card.theme == original
    lab["cancel"].emit("click")
    assert card.theme == original
    lab["view"].emit("click")
    assert not card.visible and lab["dial"].visible
