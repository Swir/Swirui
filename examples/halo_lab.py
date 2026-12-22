"""Tune a two-color eclipse and get the equivalent Python card."""

import argparse
from math import cos, radians, sin
from random import Random

import swirui as ui
from swirui.media import decode_image
from swirui.rendering import Bloom, Color, DropShadow, Glow, Point, Rect, WgpuRenderer
from swirui.widgets import Image, ImageFit

PALETTES = {
    "Iris": ("#7345FF", "#FF6379"),
    "Tide": ("#157FFF", "#32FFD0"),
    "Ember": ("#E52B5E", "#FFAE38"),
}
THEMES = (ui.FUTURE_DARK, ui.FUTURE_DARK.with_accent("#42E3CC"),
          ui.FUTURE_DARK.with_accent("#FFAE60"))
MESSAGES = {
    "en": {
        "language": "Language", "light": "Light", "radius": "Radius",
        "power": "Intensity", "offset": "Offset", "angle": "Direction",
        "reset": "Reset", "edit": "Edit", "on": "Enabled", "palette": "Palette",
        "mode": "Light profile", "hint": "Drag the dot to rotate the light",
        "code": "Python for the card", "preview": "Light preview",
    },
    "pl": {
        "language": "Język", "light": "Światło", "radius": "Promień",
        "power": "Natężenie", "offset": "Przesunięcie", "angle": "Kierunek",
        "reset": "Przywróć", "edit": "Edytuj", "on": "Włączone", "palette": "Paleta",
        "mode": "Profil światła", "hint": "Przeciągnij kropkę, aby obrócić światło",
        "code": "Kod karty w Pythonie", "preview": "Podgląd światła",
    },
}


def sky():
    """The background contains only stars and fine orbital guides."""
    rng = Random(174)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="580" height="640">',
           '<rect width="580" height="640" fill="#080A19"/>']
    for _ in range(320):
        x, y = rng.randrange(580), rng.randrange(640)
        size = rng.choice((.45, .55, .7, 1.1))
        svg.append(f'<circle cx="{x}" cy="{y}" r="{size}" fill="#C8C6FF" '
                   f'opacity="{rng.uniform(.1, .72):.2f}"/>')
    for angle, rx, ry in ((-32, 342, 164), (-32, 319, 157), (38, 310, 213)):
        svg.append(f'<ellipse cx="290" cy="320" rx="{rx}" ry="{ry}" '
                   f'transform="rotate({angle} 290 320)" fill="none" stroke="#A7B7FA" '
                   'stroke-opacity=".23" stroke-width=".8"/>')
    for x, y in ((96, 174), (484, 482), (479, 150), (68, 414)):
        svg.append(f'<path transform="translate({x} {y})" fill="#DEE4FF" '
                   'd="M0 -6 Q.6 -.6 5 0 Q.6 .6 0 6 Q-.6 .6 -5 0 Q-.6 -.6 0 -6"/>')
    return ("".join(svg) + "</svg>").encode()


def paint(hex_color, opacity):
    return Color.from_srgb_hex(hex_color).with_alpha(opacity)


def lighting(pair, bloom, radius, power, offset, angle):
    """Use two independent light sources with the same circular silhouette."""
    direction = radians(angle)
    displacement = Point(round(offset * cos(direction), 2), round(offset * sin(direction), 2))
    shadow = DropShadow(color=paint(pair[1], power), offset=displacement,
                        blur_radius=round(radius * .58, 2), steps=24)
    effect = Bloom if bloom else Glow
    halo = effect(color=paint(pair[0], power), blur_radius=radius, spread=1, steps=32)
    return shadow, halo


def python_card():
    """Produce standalone Python for the current card, independent of the lab."""
    shadow, glow = disk.shadow, disk.glow
    lines = [
        "import swirui as ui",
        "from swirui.rendering import (",
        "    Bloom, Color, DropShadow, Glow,",
        "    Point, Rect,",
        ")", "",
        "rgb = Color.from_srgb_hex",
        "card = ui.Card(",
        "    bounds=Rect(200, 200, 248, 248),",
        '    background=rgb("#07081A"),',
        '    border_color=rgb("#C7C9FF"),',
        "    corner_radius=124,",
    ]
    if shadow and glow:
        a, b = PALETTES[palette_name()]
        point = shadow.offset
        lines += [
            "    shadow=DropShadow(",
            f'        color=rgb("{b}").with_alpha({shadow.color.a:g}),',
            f"        offset=Point({point.x:g}, {point.y:g}),",
            f"        blur_radius={shadow.blur_radius:g}, steps=24,",
            "    ),",
            f"    glow={type(glow).__name__}(",
            f'        color=rgb("{a}").with_alpha({glow.color.a:g}),',
            f"        blur_radius={glow.blur_radius:g},",
            "        spread=1, steps=32,",
            "    ),",
        ]
    else:
        lines.append("    show_shadow=False,")
    return "\n".join([*lines, ")"])


def label(text, x, y, width, size=17, align="left", height=32):
    return ui.Label(text, bounds=Rect(x, y, width, height), font_size=size,
                    text_align=align, vertical_align="center", min_font_size=12)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--lang", choices=tuple(MESSAGES), default="en")
words = ui.Translations(MESSAGES, language=parser.parse_args().lang)
app = ui.App("Halo Lab")
window = app.add_window(ui.Window(title="SwirUI · Halo Lab", width=1040, height=640,
                                 min_width=784, min_height=500))
clock = ui.AnimationController(app, window)
window.on("closed", lambda _: clock.dispose())
root = ui.Panel(bounds=Rect(0, 0, 1040, 640), background=Color.from_srgb_hex("#11131F"),
                theme=ui.FUTURE_DARK)
stage = ui.Panel(bounds=Rect(0, 0, 580, 640), clip_to_bounds=True,
                 background=Color.from_srgb_hex("#080A19"))
if isinstance(app.renderer, WgpuRenderer):
    art = decode_image(sky(), width=1160, height=1280)
    art.register_frame(app.renderer, "sky")
    stage.add(Image("sky", pixel_width=1160, pixel_height=1280, bounds=stage.bounds,
                    fit=ImageFit.COVER))

disk = ui.Card(bounds=Rect(166, 196, 248, 248), corner_radius=124,
               background=Color.from_srgb_hex("#07081A"),
               border_color=Color.from_srgb_hex("#C7C9FF"), show_shadow=False)
name = label("", 177, 264, 226, 48, "center", 70)
colors = label("", 171, 340, 238, 15, "center")
disk.add(name, colors)
dial = ui.AngleDial(bounds=Rect(126, 156, 328, 328), value=45, z_index=2)
language = ui.SegmentedControl(("EN", "PL"), bounds=Rect(438, 28, 108, 38), animations=clock)
hint = label("", 40, 565, 500, 16, "center", 42)
stage.add(disk, dial, label("SwirUI    /    Halo Lab", 34, 30, 354, 19), language, hint)

heading = label("", 620, 22, 218, 34, height=56)
enabled = ui.Switch("", bounds=Rect(866, 31, 134, 42), checked=True, font_size=16)
palette = ui.SegmentedControl(tuple(PALETTES), bounds=Rect(620, 94, 380, 46), animations=clock)
profile = ui.SegmentedControl(("Glow", "Bloom"), bounds=Rect(620, 155, 380, 44),
                              animations=clock)
controls = [palette, profile]
settings = {}
for row, (key, initial, minimum, maximum, suffix) in enumerate((
    ("radius", 152, 4, 192, " px"), ("power", 90, 0, 100, "%"),
    ("offset", 32, 0, 64, " px"), ("angle", 45, 0, 359, "°"),
)):
    top = 218 + row * 82
    caption, readout = label("", 620, top, 236), label("", 862, top, 138, 17, "right")
    slider = ui.Slider(bounds=Rect(620, top + 31, 380, 36), value=initial, minimum=minimum,
                       maximum=maximum, value_tip=lambda v, unit=suffix: f"{v:g}{unit}")
    settings[key] = slider, caption, readout, initial, suffix
    controls.extend((slider, caption, readout))

code = ui.CodeEditor(bounds=Rect(612, 94, 396, 444), read_only=True, font_size=13,
                     language="python", show_line_numbers=False, font_family="Consolas")
code.visible = False
reset = ui.Button("", bounds=Rect(620, 557, 152, 48), text_align="center",
                  variant=ui.ButtonVariant.SECONDARY, font_size=16)
source = ui.Button("Python", bounds=Rect(786, 557, 214, 48), text_align="center",
                   animations=clock, font_size=17)
root.add(stage, heading, enabled, *controls, code, reset, source)
design = [(widget, widget.bounds) for widget in root.walk(include_self=False)]


def palette_name():
    return tuple(PALETTES)[palette.selected_index]


def update(_event=None):
    with ui.state_transaction():
        root.theme = THEMES[palette.selected_index]
        dial.enabled = palette.enabled = profile.enabled = enabled.checked
        hint.visible = enabled.checked
        name.text = palette_name()
        pair = PALETTES[name.text]
        colors.text = "    ·    ".join(pair)
        values = {}
        for key, (slider, _, readout, _, unit) in settings.items():
            slider.enabled = enabled.checked
            values[key] = slider.value
            readout.text = f"{slider.value:g}{unit}"
        dial.value = values["angle"]
        values["power"] /= 100
        if enabled.checked:
            disk.shadow, disk.glow = lighting(pair, profile.selected_index, **values)
        else:
            disk.shadow = disk.glow = None
        if code.visible:
            code.value = python_card()


def translate(lang):
    tr = words.text
    language.selected_index = words.languages.index(lang)
    language.accessible_name = tr("language")
    heading.text = tr("light")
    palette.accessible_name = tr("palette")
    profile.accessible_name = tr("mode")
    enabled.text, reset.text = tr("on"), tr("reset")
    code.accessible_name, disk.accessible_name = tr("code"), tr("preview")
    hint.text = tr("hint")
    dial.accessible_name, dial.accessible_description = tr("angle"), tr("hint")
    source.text = tr("edit") if code.visible else "Python"
    for key, (slider, caption, *_) in settings.items():
        slider.accessible_name = caption.text = tr(key)


def toggle_code(_event):
    with ui.state_transaction():
        code.visible = not code.visible
        for item in controls:
            item.visible = not code.visible
        source.text = words.text("edit") if code.visible else "Python"
        if code.visible:
            code.value = python_card()


def defaults(_event):
    with ui.state_transaction():
        palette.selected_index = profile.selected_index = 0
        enabled.checked = True
        for slider, _, _, value, _ in settings.values():
            slider.value = value


def layout(_event):
    width, height = window.width, window.height
    split = min(width - 374, round(width * 580 / 1040))
    with ui.state_transaction():
        root.bounds = Rect(0, 0, width, height)
        for widget, box in design:
            if box.x < 580:
                x, scale = 0, split / 580
            else:
                scale = (width - split) / 460
                x = split - 580 * scale
            left, right = round(x + scale * box.x), round(x + scale * box.right)
            top, bottom = round(height * box.y / 640), round(height * box.bottom / 640)
            if widget is enabled:
                left = right - 138
            if widget is disk or widget is dial:
                left, top = round(split / 2) - box.width / 2, round(height / 2) - box.height / 2
                right, bottom = left + box.width, top + box.height
            if widget is name or widget is colors:
                left, top = round(split / 2 - box.width / 2), round(height / 2 + box.y - 320)
                right, bottom = left + box.width, top + box.height
            widget.bounds = Rect(left, top, right - left, bottom - top)


def fit(_event):
    display = window.display
    if display:
        window.resize(min(1040, int(display.effective_work_width / display.scale) - 32),
                      min(640, int(display.effective_work_height / display.scale) - 56))
    window.off("shown", fit)


for slider, *_ in settings.values():
    slider.on("changed", update)
dial.on("changed", lambda e: setattr(settings["angle"][0], "value", e.data["value"]))
for control in (palette, profile, enabled):
    control.on("changed", update)
language.on("changed", lambda e: setattr(words, "language", words.languages[e.data["index"]]))
words.subscribe(translate, immediate=True)
source.on("click", toggle_code)
reset.on("click", defaults)
window.on("resized", layout)
window.on("shown", fit)
update()
ui.mount(window, root)
app.run()
