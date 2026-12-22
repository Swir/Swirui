"""Exercise Gradient Lab as an application without opening windows or native dialogs."""

import sys
from dataclasses import replace
from pathlib import Path
from runpy import run_path

import pytest

import swirui as ui
from swirui.platforms import (
    NativeWindowHandle,
    NullPlatformBackend,
    PlatformEvent,
    PlatformEventKind,
    PointerButton,
)


@pytest.fixture
def lab(tmp_path, monkeypatch, request):
    dark = replace(
        ui.FUTURE_DARK, control_radius=17.25, font_family="Arial",
        surface_style=ui.SurfaceStyle(kind="glass", reflection=.8181, tilt_x=-7.5),
        button_style=ui.ButtonStyle(("#2F5FAAE3", "#FEE1BE"), angle=-26.135, gloss=.4478),
    )
    light = replace(
        ui.FUTURE_LIGHT, palette=replace(ui.FUTURE_LIGHT.palette, accent="#4378C3"),
        button_style=ui.ButtonStyle(
            ("#D7A1FF", "#42B0C5CC", "#8433B74D", "#EA84A5"),
            offsets=(0, .1765321, .80888, 1), angle=117.238, gloss=.7249,
        ),
    )
    package = ui.ThemePackage(
        "Północ", {"dark": dark, "light": light, "print": ui.FUTURE_LIGHT}, "light",
        author="Studio", version="3.1.4", description="Keep the print theme unchanged.",
    )
    path = tmp_path / "source.swirui-theme.json"
    package.save(path)
    script = Path(__file__).parents[1] / "examples" / "gradient_lab.py"
    monkeypatch.setattr("swirui.app.create_platform_backend", NullPlatformBackend)
    monkeypatch.setattr(ui.App, "run", lambda self: 0)
    monkeypatch.setattr(sys, "argv", [str(script), str(path), *getattr(request, "param", [])])
    demo = run_path(str(script))
    with demo["app"]:
        yield demo, package
    assert ui.ThemePackage.load(path) == package


def test_contrast_repair_is_one_keyboard_edit_in_the_current_variant(lab, tmp_path, monkeypatch):
    demo, original = lab
    window, editor = demo["window"], demo["editor"]
    repair, preview, save = demo["repair"], demo["preview"], demo["save"]
    assert not repair.visible and "background" in demo["contrast"].text
    assert save.fill_gradient is None
    ramp = ui.ButtonStyle(("#3619E8", "#2D105A", "#FFF078", "#4FE8FE"),
                          offsets=(0, .39, .60, 1), angle=15, gloss=.83)
    editor.value = ramp
    editor.selected_index = 2
    assert repair.visible and repair.enabled and save.fill_gradient is None
    assert preview.fill_gradient == ramp.gradient and preview.gradient_label_contrast < 4.5
    demo["strings"].language = "pl"
    assert repair.text == "Popraw" and "Cofnij" in repair.accessible_description
    window.focus_component(repair)
    for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
        window._apply_platform_event(PlatformEvent(kind, NativeWindowHandle(1), key_code=0x20))
    assert window.focused_component is preview and not repair.visible
    assert preview.gradient_label_contrast >= 4.5 and editor.selected_index == 2
    assert editor.value == ramp.with_text_contrast()
    assert preview.fill_gradient == save.fill_gradient == editor.value.gradient
    assert "Cofnij" in demo["status"].text
    demo["undo"].emit("click")
    assert repair.visible and editor.value == ramp
    demo["redo"].emit("click")
    assert not repair.visible and editor.value == ramp.with_text_contrast()
    path = tmp_path / "contrast.json"
    monkeypatch.setattr(ui.Window, "choose_save_file", lambda *a, **kw: path)
    save.emit("click")
    updated = replace(original.default, button_style=editor.value)
    assert ui.ThemePackage.load(path) == replace(
        original, themes={**original.themes, original.default_theme: updated}
    )


def test_contrast_repair_leaves_incomplete_or_translucent_hex_alone(lab):
    demo, _ = lab
    editor, repair, color = demo["editor"], demo["repair"], demo["color"]
    initial = ui.ButtonStyle(("#000000", "#000000", "#FFFFFF", "#FFFFFF"))
    editor.value = initial
    assert repair.enabled
    color.value = "#ABC"
    assert not repair.enabled
    repair.emit("click")
    assert editor.value == initial and color.value == "#ABC"
    color.value = initial.colors[0]
    assert repair.enabled
    color.value = "#00000080"
    repair.emit("click")
    assert not repair.visible and not repair.enabled
    assert editor.selected_color == "#00000080"
    assert demo["preview"].gradient_label_contrast is None


@pytest.mark.parametrize("size", [(748, 450), (1024, 620), (1280, 820)])
def test_contrast_readout_follows_window_and_language_without_rewriting_the_theme(lab, size):
    demo, _ = lab
    editor, window = demo["editor"], demo["window"]
    ramp = ui.ButtonStyle(("#895CFF", "#341061", "#341061", "#FEFFB0"),
                          offsets=(0, .30, .70, 1), gloss=.82)
    editor.value = ramp
    window.resize(*size)
    for scale in (1, 1.25, 2):
        window._set_scale(scale)
        for language in ("en", "pl"):
            demo["strings"].language = language
            ratio = demo["preview"].gradient_label_contrast
            readout, repair = demo["contrast"], demo["repair"]
            assert f"{ratio:.2f}" in readout.text.replace(",", ".")
            assert repair.visible == (ratio < 4.5)
            if repair.visible:
                assert readout.bounds.right < repair.bounds.x
                assert repair.bounds.bottom < demo["preview"].bounds.y
            assert editor.value == ramp


def test_language_switch_preserves_edits_and_translates_readouts_in_one_scene(lab):
    demo, package = lab
    language, editor = demo["language_switch"], demo["editor"]
    assert language.selected_index == 0 and demo["light"].text == "Light mode"
    assert demo["CAPTIONS"]["en"].keys() == demo["CAPTIONS"]["pl"].keys()
    editor.selected_index = 1
    editor.selected_color = "#AB3410"
    demo["mode"].emit("click")
    assert demo["position"].text == "Position   17.7%"
    edited = editor.value
    generations = []
    demo["window"].on("scene_changed", lambda _: generations.append(demo["selection"].text))
    language.selected_index = 1
    assert generations == ["Kolor 2 z 4"]
    assert demo["mode"].text == "Paleta kolorów" and not demo["plane"].visible
    assert demo["position"].text == "Pozycja   17,7%"
    assert demo["degrees"].text == "117,238°"
    assert demo["strength"].text == "72,5%"
    assert demo["angle"].accessible_name == "Kąt"
    assert demo["save"].accessible_name == "Zapisz jako…"
    assert editor.value == edited and editor.selected_index == 1
    demo["undo"].emit("click")
    assert editor.value == package.default.button_style and not demo["undo"].enabled
    demo["strings"].language = "en"
    assert language.selected_index == 0 and demo["mode"].text == "Color palette"
    demo["redo"].emit("click")
    assert editor.value == edited and not demo["redo"].enabled


@pytest.mark.parametrize("lab", [["--lang", "pl"]], indirect=True)
def test_polish_start_keyboard_switch_and_file_feedback(lab, tmp_path, monkeypatch):
    demo, package = lab
    language, window = demo["language_switch"], demo["window"]
    assert language.selected_index == 1 and language.accessible_name == "Język"
    assert demo["selection"].text == "Kolor 1 z 4"
    snapshot = demo["plane"].accessibility_snapshot()
    assert [c.name for c in snapshot.children] == ["Barwa", "Nasycenie", "Jasność", "Krycie"]
    assert all(c.description == "Kanał koloru" for c in snapshot.children)
    output = tmp_path / "stored.json"
    titles = []

    def save_as(*args, title):
        titles.append(title)
        return output

    monkeypatch.setattr(ui.Window, "choose_save_file", save_as)
    demo["save"].emit("click")
    assert titles == ["Zapisz motyw"] and "Zapisano" in demo["status"].text
    window.focus_component(language)
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=0x25,
    ))
    assert language.selected_index == 0 and window.focused_component is language
    assert demo["status"].text == "Theme saved with all variants."
    assert demo["plane"].accessibility_snapshot().children[0].name == "Hue"
    demo["save"].emit("click")
    assert titles[-1] == "Save theme" and ui.ThemePackage.load(output) == package
    assert not demo["undo"].enabled


def test_translation_preserves_invalid_input_caret_and_validation(lab):
    demo, package = lab
    field = demo["color"]
    demo["window"].focus_component(field)
    field.value = "#FA0"
    caret = field.caret_index
    demo["language_switch"].selected_index = 1
    assert field.value == "#FA0" and field.caret_index == caret
    assert "Wpisz kolor" in demo["status"].text and not demo["save"].enabled
    assert demo["editor"].value == package.default.button_style
    assert not demo["undo"].enabled
    demo["strings"].language = "en"
    assert "Enter a color" in demo["status"].text and not demo["save"].enabled


def test_lab_preserves_unedited_tokens_across_variants(lab, tmp_path, monkeypatch):
    demo, package = lab
    editor, preview, color = demo["editor"], demo["preview"], demo["color"]
    day, night = package.themes["light"], package.themes["dark"]
    assert demo["light"].checked and editor.value == day.button_style
    assert preview.fill_gradient == day.button_style.gradient and preview.gloss == .7249
    editor.selected_index = 1
    assert color.value == "#42B0C5CC"
    color.value = "#0DAB8EA6"
    edited_day = replace(day.button_style, colors=("#D7A1FF", "#0DAB8EA6", "#8433B74D", "#EA84A5"))
    assert editor.value == edited_day and preview.fill_gradient == edited_day.gradient

    demo["light"].checked = False
    assert editor.value == night.button_style
    demo["angle"].value = 42
    edited_night = replace(night.button_style, angle=42)
    assert editor.value == edited_night
    demo["light"].checked = True
    assert editor.value == edited_day
    output = tmp_path / "result.json"
    monkeypatch.setattr(ui.Window, "choose_save_file", lambda *a, **kw: output)
    demo["save"].emit("click")
    assert ui.ThemePackage.load(output) == replace(package, themes={
        **package.themes,
        "dark": replace(night, button_style=edited_night),
        "light": replace(day, button_style=edited_day),
    })


def test_plane_drag_updates_preview_as_one_undo_step_and_saves_alpha(lab, tmp_path, monkeypatch):
    demo, package = lab
    plane, editor, window = demo["plane"], demo["editor"], demo["window"]
    original = editor.value
    editor.selected_index = 1
    assert plane.hex_value == "#42B0C5CC"
    box = plane.plane_bounds()

    def pointer(kind, u, v):
        window._apply_platform_event(PlatformEvent(
            kind, NativeWindowHandle(1), x=box.x + u * box.width, y=box.y + v * box.height,
            button=PointerButton.LEFT,
        ))

    pointer(PlatformEventKind.POINTER_DOWN, .223, .365)
    pointer(PlatformEventKind.POINTER_MOVE, .501, .236)
    assert demo["color"].value == plane.hex_value == editor.selected_color
    assert demo["preview"].fill_gradient == editor.value.gradient
    pointer(PlatformEventKind.POINTER_UP, .751, .124)
    assert plane.channel_value("saturation") == pytest.approx(.751)
    assert plane.channel_value("value") == pytest.approx(.876)
    edited = editor.value
    assert edited != original and editor.selected_color.endswith("CC")
    demo["undo"].emit("click")
    assert editor.value == original and not demo["undo"].enabled
    assert plane.hex_value == "#42B0C5CC"
    demo["redo"].emit("click")
    assert editor.value == edited and plane.hex_value == editor.selected_color
    plane.set_channel_value("alpha", .25)
    assert editor.selected_color.endswith("40")
    path = tmp_path / "plane.swirui-theme.json"
    monkeypatch.setattr(ui.Window, "choose_save_file", lambda *a, **kw: path)
    demo["save"].emit("click")
    saved = ui.ThemePackage.load(path)
    assert saved.default.button_style == editor.value
    assert saved.themes["dark"] == package.themes["dark"]


def test_editing_finish_and_switching_variants_sync_the_hidden_plane(lab):
    demo, _ = lab
    plane, editor, mode = demo["plane"], demo["editor"], demo["mode"]
    assert plane.visible and not any(item.visible for item in demo["finish"])
    mode.emit("click")
    assert not plane.visible and all(item.visible for item in demo["finish"])
    demo["color"].value = "#702EE4"
    demo["gloss"].value = 82
    demo["light"].checked = False
    assert plane.hex_value == "#2F5FAAE3"
    demo["light"].checked = True
    mode.emit("click")
    assert plane.visible and plane.hex_value == "#702EE4FF"
    assert editor.value.gloss == .82
    plane.set_channel_value("value", .8)
    assert editor.selected_color == plane.hex_value[:7] == demo["color"].value


def test_lab_typing_alpha_after_six_hex_digits_preserves_channel_order(lab):
    demo, _ = lab
    window, color = demo["window"], demo["color"]
    window.focus_component(color)
    color.select_all()
    for char in "98765432":
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.TEXT_INPUT, NativeWindowHandle(1), text=char,
        ))
    assert demo["editor"].selected_color == "#98765432"
    assert color.caret_index == len(color.value)


def test_lab_opens_all_32_stops_and_switches_to_the_file_default(lab, tmp_path, monkeypatch):
    demo, package = lab
    path = tmp_path / "many-stops.json"
    style = ui.ButtonStyle(tuple(f"#1144{i:02X}" for i in range(32)))
    dark = replace(package.themes["dark"], button_style=style)
    replace(package, default_theme="dark", themes={**package.themes, "dark": dark}).save(path)
    monkeypatch.setattr(ui.Window, "choose_open_file", lambda *a, **kw: path)
    demo["open_button"].emit("click")
    assert not demo["light"].checked and demo["editor"].value == style
    demo["editor"].selected_index = 31
    assert demo["color"].value == style.colors[-1]


def test_lab_cancel_invalid_open_and_incomplete_hex_keep_the_last_good_design(
    lab, tmp_path, monkeypatch,
):
    demo, package = lab
    output = tmp_path / "existing.json"
    package.save(output)
    before = output.read_bytes()
    demo["color"].value = "#3482DF"
    edited = demo["editor"].value
    assert edited != package.default.button_style
    monkeypatch.setattr(ui.Window, "choose_save_file", lambda *a, **kw: None)
    monkeypatch.setattr(ui.Window, "choose_open_file", lambda *a, **kw: None)
    demo["save"].emit("click")
    demo["open_button"].emit("click")
    assert demo["editor"].value == edited
    broken = tmp_path / "broken.json"
    broken.write_text('{"themes":', encoding="utf-8")
    monkeypatch.setattr(ui.Window, "choose_open_file", lambda *a, **kw: broken)
    demo["open_button"].emit("click")
    assert demo["status"].text and demo["editor"].value == edited
    monkeypatch.setattr(ui.Window, "choose_save_file", lambda *a, **kw: output)
    demo["color"].value = "#A0F"
    demo["save"].emit("click")
    assert output.read_bytes() == before and demo["editor"].value == edited


def test_drag_then_keyboard_nudge_have_independent_undo_steps(lab):
    demo, _ = lab
    editor, window = demo["editor"], demo["window"]
    original = editor.value
    thumb = editor._thumb_bounds(original.offsets[1])
    x, y = thumb.x + thumb.width / 2, thumb.y + thumb.height / 2

    def pointer(kind, delta):
        window._apply_platform_event(PlatformEvent(
            kind, window.native_handle, x=(x + delta) * window.scale, y=y * window.scale,
            button=PointerButton.LEFT,
        ))

    pointer(PlatformEventKind.POINTER_DOWN, 0)
    pointer(PlatformEventKind.POINTER_MOVE, 42)
    dragged = editor.value
    assert dragged != original and window.pointer_capture_component is editor
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.KEY_DOWN, window.native_handle, key_code=0x27, shift=True,
    ))
    nudged = editor.value
    assert nudged.offsets[1] == pytest.approx(dragged.offsets[1] + .001)
    pointer(PlatformEventKind.POINTER_UP, 0)
    assert editor.value == nudged
    for action, expected in (("undo", dragged), ("undo", original),
                             ("redo", dragged), ("redo", nudged)):
        demo[action].emit("click")
        assert editor.value == expected


def test_undo_and_redo_follow_each_variant_independently(lab):
    demo, package = lab
    editor = demo["editor"]
    editor.insert_stop(.33, "#335588")
    updated = editor.value
    demo["light"].checked = False
    assert not demo["undo"].enabled
    demo["gloss"].value = 50
    demo["light"].checked = True
    demo["undo"].emit("click")
    assert editor.value == package.default.button_style
    demo["light"].checked = False
    assert editor.value.gloss == .5 and not demo["redo"].enabled
    demo["light"].checked = True
    demo["redo"].emit("click")
    assert editor.value == updated


@pytest.mark.parametrize("width,height", [(748, 450), (748, 710), (1440, 900)])
def test_layout_keeps_interactive_controls_inside_the_window(lab, width, height):
    demo, _ = lab
    demo["window"].resize(width, height)
    for control in demo["root"].walk():
        box = control.bounds
        assert 0 <= box.x < box.right <= width
        assert 0 <= box.y < box.bottom <= height
    assert demo["editor"].bounds.width >= 370
    assert demo["add"].bounds.bottom < demo["angle"].bounds.y
    assert demo["preview"].bounds.right < demo["open_button"].bounds.x
    assert demo["language_switch"].bounds.right < demo["light"].bounds.x


@pytest.mark.parametrize("edited", [False, True])
def test_switch_variant_finishes_color_drag_in_original_history(lab, edited):
    demo, package = lab
    plane, editor, window = demo["plane"], demo["editor"], demo["window"]
    original = editor.value
    box = plane.plane_bounds()
    x = box.x + plane.channel_value("saturation") * box.width
    y = box.y + (1 - plane.channel_value("value")) * box.height

    def pointer(kind, px, py):
        window._apply_platform_event(PlatformEvent(
            kind, NativeWindowHandle(1), x=px, y=py, button=PointerButton.LEFT,
        ))

    pointer(PlatformEventKind.POINTER_DOWN, x, y)
    assert window.pointer_capture_component is plane and editor.value == original
    if edited:
        pointer(PlatformEventKind.POINTER_MOVE, box.x + .8 * box.width, box.y + .2 * box.height)
        assert editor.value != original
    day = editor.value
    demo["light"].checked = False
    assert window.pointer_capture_component is None
    assert editor.value == package.themes["dark"].button_style
    pointer(PlatformEventKind.POINTER_MOVE, box.right, box.y)
    pointer(PlatformEventKind.POINTER_UP, box.right, box.y)
    assert editor.value == package.themes["dark"].button_style
    assert not demo["undo"].enabled
    demo["light"].checked = True
    assert editor.value == day
    assert demo["undo"].enabled is edited
    if edited:
        demo["undo"].emit("click")
        assert editor.value == original and not demo["undo"].enabled
        demo["redo"].emit("click")
        assert editor.value == day


def _open_lab(demo, package, tmp_path, monkeypatch):
    path = tmp_path / "incoming.json"
    package.save(path)
    monkeypatch.setattr(ui.Window, "choose_open_file", lambda *a, **kw: path)
    demo["open_button"].emit("click")


def test_custom_variants_keep_edits_stops_and_undo_per_key(lab, tmp_path, monkeypatch):
    demo, _ = lab
    package = ui.ThemePackage.load(
        Path(__file__).parents[1] / "examples" / "themes" / "chroma.swirui-theme.json"
    )
    _open_lab(demo, package, tmp_path, monkeypatch)
    picker, editor, window = demo["variant_picker"], demo["editor"], demo["window"]
    assert picker.visible and not demo["light"].visible
    assert picker.keys == ("tide", "ember", "iris", "pearl")
    assert picker.selected_key == "tide"
    editor.selected_index = 2
    editor.selected_color = "#52CAC2"
    tide = editor.value
    assert picker.selected_theme.button_style == tide
    window.focus_component(picker)
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.KEY_DOWN, window.native_handle, key_code=0x27,
    ))
    assert picker.selected_key == "ember" and editor.selected_index == 0
    assert editor.value == package.themes["ember"].button_style
    assert not demo["undo"].enabled
    editor.selected_color = "#FF7304"
    ember = editor.value
    demo["strings"].language = "pl"
    assert picker.accessible_name == "Wariant motywu" and picker.selected_key == "ember"
    picker.selected_key = "tide"
    assert editor.value == tide and editor.selected_index == 2
    demo["undo"].emit("click")
    assert editor.value == package.default.button_style and not demo["undo"].enabled
    picker.selected_key = "ember"
    assert editor.value == ember and not demo["redo"].enabled
    picker.selected_key = "tide"
    demo["redo"].emit("click")
    picker.selected_key = "pearl"
    destination = tmp_path / "result.json"
    monkeypatch.setattr(ui.Window, "choose_save_file", lambda *a, **kw: destination)
    demo["save"].emit("click")
    saved = ui.ThemePackage.load(destination)
    assert saved == package.with_variant(
        "tide", replace(package.default, button_style=tide)
    ).with_variant("ember", replace(package.themes["ember"], button_style=ember))


def test_facet_can_edit_either_side_of_a_highlight_without_rounding(lab, tmp_path, monkeypatch):
    demo, _ = lab
    source = Path(__file__).parents[1] / "examples/themes/facet.swirui-theme.json"
    package = ui.ThemePackage.load(source)
    _open_lab(demo, package, tmp_path, monkeypatch)
    editor, picker = demo["editor"], demo["variant_picker"]
    for variant in ("jade", "amber"):
        picker.selected_key = variant
        original = editor.value
        assert original.offsets[2:4] == (.202, .2020005)
        assert demo["preview"].gradient_label_contrast >= 4.5
        for index in (2, 3):
            box = editor.swatch_bounds(index)
            window = demo["window"]
            for kind in (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_UP):
                window._apply_platform_event(PlatformEvent(
                    kind, window.native_handle, x=(box.x + box.width / 2) * window.scale,
                    y=(box.y + box.height / 2) * window.scale, button=PointerButton.LEFT,
                ))
            assert editor.selected_index == index
            editor.selected_color = "#F8EECC"
            assert editor.value.offsets == original.offsets
            assert editor.value.colors[5 - index] == original.colors[5 - index]
            demo["undo"].emit("click")
            assert editor.value == original
    assert picker.package == package


def test_only_gradient_variants_are_editable_even_with_a_plain_default(lab, tmp_path, monkeypatch):
    demo, pair = lab
    pack = ui.ThemePackage("Mixed", {"print": ui.FUTURE_LIGHT, "tint": pair.default}, "print")
    _open_lab(demo, pack, tmp_path, monkeypatch)
    picker, editor = demo["variant_picker"], demo["editor"]
    assert not demo["light"].visible and picker.visible and picker.keys == ("tint",)
    assert editor.value == pair.default.button_style and picker.selected_key == "tint"
    editor.selected_color = "#FFDDAA"
    edited = editor.value
    assert picker.package.default_theme == "print" and picker.package.default == pack.default
    _open_lab(demo, ui.ThemePackage("Plain", {"print": ui.FUTURE_LIGHT}, "print"),
              tmp_path, monkeypatch)
    assert "gradient" in demo["status"].text and picker.selected_key == "tint"
    assert editor.value == edited and demo["undo"].enabled
    _open_lab(demo, pair, tmp_path, monkeypatch)
    assert demo["light"].visible and demo["light"].checked and not picker.visible
    assert editor.value == pair.default.button_style and not demo["undo"].enabled


def test_switch_last_of_32_variants_during_drag_keeps_the_edit(lab, tmp_path, monkeypatch):
    demo, original = lab
    themes = {f"theme{i}": replace(original.default, control_radius=i) for i in range(32)}
    _open_lab(demo, ui.ThemePackage("Mix", themes, "theme0"), tmp_path, monkeypatch)
    window, plane, picker = demo["window"], demo["plane"], demo["variant_picker"]
    box = plane.track_bounds("hue")

    def pointer(kind, u):
        window._apply_platform_event(PlatformEvent(
            kind, window.native_handle, x=box.x + u * box.width,
            y=box.y + box.height / 2, button=PointerButton.LEFT,
        ))

    pointer(PlatformEventKind.POINTER_DOWN, .1)
    pointer(PlatformEventKind.POINTER_MOVE, .7)
    assert window.pointer_capture_component is plane
    edited = demo["editor"].value
    assert edited != original.default.button_style and not demo["undo"].enabled
    picker.selected_key = "theme31"
    assert window.pointer_capture_component is None
    pointer(PlatformEventKind.POINTER_UP, .3)
    assert picker.selected_key == "theme31" and not demo["undo"].enabled
    assert demo["editor"].value == original.default.button_style
    assert demo["sample"].theme.control_radius == 31
    picker.selected_key = "theme0"
    assert demo["editor"].value == edited
    demo["undo"].emit("click")
    assert demo["editor"].value == original.default.button_style and not demo["undo"].enabled
