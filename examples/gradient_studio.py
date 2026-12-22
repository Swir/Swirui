"""Tune color and beveled reflections, then reuse the generated Python button."""

import re
from dataclasses import replace

import swirui as ui
from swirui.core import Event
from swirui.rendering import Color, LinearGradient, Rect
from swirui.rendering.geometry import linear_contrast_ratio

palettes = {
    "Aurora": ("#53F1CD", "#61C8FF", "#BC95FF"),
    "Sorbet": ("#FFD781", "#FF9375", "#FF80BE"),
    "Indigo": ("#16458C", "#4838A3", "#7D278C"),
}
app = ui.App("Gradient studio")
window = app.add_window(ui.Window(
    title="SwirUI — Gradient studio", width=950, height=580, min_width=950, min_height=580,
))
clock = ui.AnimationController(app, window)
window.on("closed", lambda _: clock.dispose())
root = ui.Panel(bounds=Rect(0, 0, 950, 580), theme=ui.FUTURE_DARK)
light = ui.Switch("Light theme", bounds=Rect(555, 28, 165, 44))
reduced = ui.Switch("Reduce motion", bounds=Rect(726, 28, 194, 44))
ribbon = ui.SilkRibbon(bounds=Rect(16, 125, 462, 415))
name = ui.Label("", bounds=Rect(42, 156, 418, 80), font_size=56)
glass = ui.ThemeSurface(
    bounds=Rect(38, 382, 430, 158),
    style=ui.SurfaceStyle(kind="glass", tint_opacity=.78, blur_radius=18, elevation=7),
)
contrast = ui.Label("", bounds=Rect(64, 405, 378, 30), font_size=17)
cycle = ui.Button("Next palette", bounds=Rect(64, 454, 304, 58), animations=clock,
                  font_size=20, text_align="center")
reverse = ui.IconButton("⇄", bounds=Rect(384, 454, 58, 58), animations=clock,
                        font_size=26, accessible_name="Reverse colors")
glass.add(contrast, cycle, reverse)
panel = ui.ThemeSurface(bounds=Rect(506, 110, 406, 430))
heading = ui.Label("Button style", bounds=Rect(532, 135, 225, 37), font_size=24)
source = ui.Button("Python", bounds=Rect(776, 132, 110, 38), text_align="center",
                   variant=ui.ButtonVariant.SECONDARY, animations=clock)
code = ui.TextArea(bounds=Rect(532, 184, 354, 326), read_only=True, font_size=14,
                   font_family="Cascadia Mono", accessible_name="Python button example")
code.visible = False
fields = [
    ui.Input(value, bounds=Rect(532 + 122 * i, 244, 110, 42), max_length=7,
             accessible_name=f"{label} hex color", font_size=16)
    for i, (label, value) in enumerate(zip(
        ("Start", "Middle", "End"), palettes["Aurora"], strict=True,
    ))
]
middle = ui.Slider(bounds=Rect(532, 332, 354, 36), minimum=5, maximum=95, value=45,
                   step=1, accessible_name="Middle stop in percent")
angle = ui.Slider(bounds=Rect(532, 406, 354, 36), minimum=0, maximum=180, value=18,
                  step=1, accessible_name="Direction in degrees")
gloss = ui.Slider(bounds=Rect(532, 480, 354, 36), minimum=0, maximum=100, value=80,
                  step=1, accessible_name="Button gloss in percent")
percent = ui.Label("", bounds=Rect(774, 304, 112, 30), font_size=18, text_align="right")
degrees = ui.Label("", bounds=Rect(774, 378, 112, 30), font_size=18, text_align="right")
strength = ui.Label("", bounds=Rect(774, 452, 112, 30), font_size=18, text_align="right")


def toggle_code(_event: Event) -> None:
    with ui.state_transaction():
        code.visible = not code.visible
        heading.text = "Python" if code.visible else "Button style"
        source.text = "Edit" if code.visible else "Python"
        for item in editors:
            item.visible = not code.visible


def refresh(_event: Event | None = None) -> None:
    with ui.state_transaction():
        base = ui.FUTURE_LIGHT if light.checked else ui.FUTURE_DARK
        root.theme = replace(base, reduced_motion=reduced.checked, control_radius=14)
        root.background = base.surface_color("canvas")
        degrees.text, percent.text = f"{angle.value:g}°", f"{middle.value:g}%"
        strength.text = f"{gloss.value:g}%"
        for button in (cycle, reverse, source, *presets):
            button.gloss = gloss.value / 100
        source.enabled = all(re.fullmatch("#?[0-9A-Fa-f]{6}", field.value) for field in fields)
        if not source.enabled:
            contrast.text = "Enter six hex digits for each color"
            return
        codes = tuple("#" + field.value.upper().removeprefix("#") for field in fields)
        name.text = next((key for key, value in palettes.items() if value == codes), "Custom")
        ribbon.theme = base.with_accent(codes[1])
        ribbon.glint_position = middle.value / 100
        offsets = (0, middle.value / 100, 1)
        ramp = LinearGradient.from_srgb_hex(*codes, angle=angle.value, offsets=offsets)
        cycle.fill_gradient = reverse.fill_gradient = ramp
        middle.fill_gradient = LinearGradient.from_srgb_hex(*codes, offsets=offsets)
        ratio = max(min(linear_contrast_ratio(stop.color, ink) for stop in ramp.stops)
                    for ink in (Color(0, 0, 0), Color(1, 1, 1)))
        status = "Low contrast" if ratio < 4.5 else "Label contrast"
        contrast.text = f"{status}    {ratio:.2f} ∶ 1"
        code.value = f"""from swirui import Button
from swirui.rendering import (
    LinearGradient, Rect,
)

face = LinearGradient.from_srgb_hex(
    "{codes[0]}", "{codes[1]}", "{codes[2]}",
    angle={angle.value:g}, offsets={offsets},
)
button = Button(
    "Continue", text_align="center",
    bounds=Rect(24, 24, 304, 58),
    corner_radius=14, font_size=20,
    fill_gradient=face, gloss={cycle.gloss:g},
)"""


def set_colors(colors: tuple[str, ...]) -> None:
    with ui.state_transaction():
        for field, code in zip(fields, colors, strict=True):
            field.value = code


def next_palette(_event: Event) -> None:
    keys = list(palettes)
    index = keys.index(name.text) + 1 if name.text in keys else 0
    set_colors(palettes[keys[index % len(keys)]])


cycle.on("click", next_palette)
source.on("click", toggle_code)
reverse.on("click", lambda _: set_colors(tuple(field.value for field in reversed(fields))))
for widget in (light, reduced, middle, angle, gloss, *fields):
    widget.on("changed", refresh)
panel.add(heading, source, code)
presets = []
for i, (title, colors) in enumerate(palettes.items()):
    preset = ui.Button(title, key=title, bounds=Rect(532 + 122 * i, 184, 110, 46),
                       text_align="center", fill_gradient=LinearGradient.from_srgb_hex(*colors),
                       animations=clock)
    preset.on("click", lambda _, values=colors: set_colors(values))
    presets.append(preset)
editors = (
    *presets, *fields,
    ui.Label("Midpoint", bounds=Rect(532, 304, 234, 30), font_size=18), percent, middle,
    ui.Label("Direction", bounds=Rect(532, 378, 234, 30), font_size=18), degrees, angle,
    ui.Label("Gloss", bounds=Rect(532, 452, 234, 30), font_size=18), strength, gloss,
)
panel.add(*editors)
root.add(
    ui.Label("Gradient studio", bounds=Rect(38, 18, 480, 60), font_size=38), light, reduced,
    ribbon, ui.Label("LIVE PREVIEW", bounds=Rect(46, 126, 320, 25), opacity=.75),
    name, glass, panel,
)
refresh()
ui.mount(window, root)
app.run()
