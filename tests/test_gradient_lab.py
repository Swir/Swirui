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
)


@pytest.fixture
def lab(tmp_path, monkeypatch):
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
    monkeypatch.setattr(sys, "argv", [str(script), str(path)])
    demo = run_path(str(script))
    with demo["app"]:
        yield demo, package
    assert ui.ThemePackage.load(path) == package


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
