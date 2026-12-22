"""Tune a two-color eclipse and get the equivalent Python card."""

import argparse
import re
from math import cos, radians, sin
from random import Random

import swirui as ui
from swirui.media import decode_image
from swirui.rendering import (
    Bloom,
    Color,
    DropShadow,
    Glow,
    LinearGradient,
    Point,
    Rect,
    WgpuRenderer,
)
from swirui.widgets import Image, ImageFit

PALETTES = {
    "Iris": ("#7345FF", "#FF6379"),
    "Tide": ("#157FFF", "#32FFD0"),
    "Ember": ("#E52B5E", "#FFAE38"),
}
THEMES = (ui.FUTURE_DARK, ui.FUTURE_DARK.with_accent("#42E3CC"),
          ui.FUTURE_DARK.with_accent("#FFAE60"))
# Reserve space for the largest glow even when the current radius is small.
MAX_RADIUS = 192
LIGHT_EXTENT = 124 + MAX_RADIUS + 1
MESSAGES = {
    "en": {
        "language": "Language", "light": "Light", "radius": "Radius",
        "power": "Intensity", "offset": "Offset", "angle": "Direction",
        "reset": "Reset", "edit": "Edit", "on": "Enabled", "palette": "Palette",
        "mode": "Light profile", "hint": "Drag the dot to rotate the light",
        "code": "Python for the card", "preview": "Light preview",
        "glow": "Glow color", "shadow": "Shadow color", "swap": "Swap colors",
        "done": "Done", "cancel": "Cancel", "colors": "Colors", "hex": "HEX color",
        "before": "Original",
        "bad": "Enter six HEX digits", "off": "Off", "hue": "Hue", "saturation": "Saturation",
        "value": "Brightness", "channel": "Color channel",
        "precision": "Hold Shift while dragging for finer control",
        "help": "Arrows adjust saturation and brightness. Page Up and Page Down adjust hue. "
                "Hold Shift while dragging for finer control.",
    },
    "pl": {
        "language": "Język", "light": "Światło", "radius": "Promień",
        "power": "Natężenie", "offset": "Przesunięcie", "angle": "Kierunek",
        "reset": "Przywróć", "edit": "Edytuj", "on": "Włączone", "palette": "Paleta",
        "mode": "Profil światła", "hint": "Przeciągnij kropkę, aby obrócić światło",
        "code": "Kod karty w Pythonie", "preview": "Podgląd światła",
        "glow": "Kolor poświaty", "shadow": "Kolor cienia", "swap": "Zamień kolory",
        "done": "Gotowe", "cancel": "Anuluj", "colors": "Kolory", "hex": "Kolor HEX",
        "before": "Oryginał",
        "bad": "Wpisz 6 cyfr HEX", "off": "Wył.", "hue": "Odcień", "saturation": "Nasycenie",
        "value": "Jasność", "channel": "Kanał koloru",
        "precision": "Przytrzymaj Shift, aby dokładniej dobrać kolor",
        "help": "Strzałki zmieniają nasycenie i jasność. Page Up i Page Down zmieniają odcień. "
                "Przytrzymaj Shift podczas przeciągania, aby dokładniej dobrać kolor.",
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
    """Keep the runnable example readable even in the smallest code pane."""
    shadow, glow = disk.shadow, disk.glow
    lines = [
        "import swirui as ui",
        "import swirui.rendering as r",
        "",
        "rgb = r.Color.from_srgb_hex",
    ]
    if shadow and glow:
        a, b = pairs[palette_name()]
        point = shadow.offset
        lines += [
            f"power = {shadow.color.a:g}",
            "shadow = r.DropShadow(",
            f'    rgb("{b}").with_alpha(power),',
            f"    offset=r.Point({point.x:g}, {point.y:g}),",
            f"    blur_radius={shadow.blur_radius:g}, steps=24)",
            f"halo = r.{type(glow).__name__}(",
            f'    rgb("{a}").with_alpha(power),',
            f"    blur_radius={glow.blur_radius:g}, spread=1, steps=32)",
        ]
    lines += [
        "",
        "card = ui.Card(",
        "    bounds=r.Rect(200, 200, 248, 248),",
        '    background=rgb("#07081A"),',
        '    border_color=rgb("#C7C9FF"),',
        "    corner_radius=124,",
        "    shadow=shadow, glow=halo)" if shadow and glow else "    show_shadow=False)",
    ]
    return "\n".join(lines)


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
reading = label("", 191, 340, 198, 16, "center")
dial = ui.AngleDial(bounds=Rect(126, 156, 328, 328), value=45, z_index=2)
language = ui.SegmentedControl(("EN", "PL"), bounds=Rect(438, 28, 108, 38), animations=clock)
hint = label("", 40, 565, 500, 16, "center", 42)
stage.add(disk, name, reading, dial, label("SwirUI    /    Halo Lab", 34, 30, 354, 19),
          language, hint)

heading = label("", 620, 16, 218, 32, height=52)
enabled = ui.Switch("", bounds=Rect(866, 22, 134, 42), checked=True, font_size=16)
compare = ui.Switch("", bounds=enabled.bounds, font_size=16)
palette = ui.SegmentedControl(tuple(PALETTES), bounds=Rect(620, 81, 380, 42), animations=clock)
pairs = PALETTES.copy()
swatches = tuple(ui.ColorSwatch(code, bounds=Rect(620 + 198 * i, 164, 182, 46))
                 for i, code in enumerate(pairs["Iris"]))
titles = (label("", 620, 130, 182, 15), label("", 818, 130, 182, 15))
profile = ui.SegmentedControl(("Glow", "Bloom"), bounds=Rect(620, 226, 380, 42),
                              animations=clock)
controls = [palette, profile]
settings = {}
for row, (key, initial, minimum, maximum, suffix) in enumerate((
    ("radius", 152, 4, MAX_RADIUS, " px"), ("power", 90, 0, 100, "%"),
    ("offset", 32, 0, 64, " px"), ("angle", 45, 0, 359, "°"),
)):
    top = 280 + row * 66
    caption = label("", 620, top, 236, 16)
    readout = label("", 862, top, 138, 16, "right")
    slider = ui.Slider(bounds=Rect(620, top + 29, 380, 32), value=initial, minimum=minimum,
                       maximum=maximum)
    settings[key] = slider, caption, readout, initial, suffix
    controls.extend((slider, caption, readout))

code = ui.CodeEditor(bounds=Rect(610, 82, 400, 462), read_only=True, font_size=13,
                     language="python", show_line_numbers=False, font_family="Consolas")
code.visible = False


def action(text, x, y, width, primary=False):
    variant = ui.ButtonVariant.PRIMARY if primary else ui.ButtonVariant.SECONDARY
    return ui.Button(text, bounds=Rect(x, y, width, 48), text_align="center",
                     variant=variant, animations=clock, font_size=16)


reset = action("", 620, 557, 152)
source = action("Python", 786, 557, 214, primary=True)
plane = ui.ColorPlane(bounds=Rect(620, 171, 380, 269), show_alpha=False,
                      stacked=True, drag_preview=True)
hex_label = label("", 620, 446, 228, 15)
hex_input = ui.Input("", bounds=Rect(620, 482, 182, 48), font_size=17, font_family="Consolas")
swap = action("", 818, 482, 182)
cancel = action("", 620, 557, 152)
done = action("", 786, 557, 214, primary=True)
editor = [compare, plane, hex_label, hex_input, swap, cancel, done]
for item in editor:
    item.visible = False
root.add(stage, heading, enabled, palette, *titles, *swatches, *controls[1:],
         *editor, code, reset, source)
design = [(widget, widget.bounds) for widget in root.walk(include_self=False)]
editing = None
original = None
syncing = False


def palette_name():
    return tuple(PALETTES)[palette.selected_index]


def update(_event=None):
    with ui.state_transaction():
        name.text = palette_name()
        values = {}
        for key, (slider, _, readout, _, unit) in settings.items():
            values[key] = slider.value
            readout.text = f"{slider.value:g}{unit}"
        dial.value = values["angle"]
        if enabled.checked:
            before = editing is not None and compare.checked
            pair = original if before else pairs[name.text]
            reading.text = (words.text("before") if before
                            else f'{dial.value}°    ·    {values["power"]:g}%')
            values["power"] /= 100
            disk.shadow, disk.glow = lighting(pair, profile.selected_index, **values)
        else:
            reading.text = words.text("off")
            disk.shadow = disk.glow = None
        if code.visible:
            code.value = python_card()


def set_pair(pair):
    with ui.state_transaction():
        pairs[palette_name()] = pair
        for sample, color in zip(swatches, pair, strict=True):
            sample.set_hex(color)
        update()


def apply_palette(_event=None):
    with ui.state_transaction():
        pair = pairs[palette_name()]
        theme = THEMES[palette.selected_index]
        colors = pair
        if pair != PALETTES[palette_name()]:
            # Lift very dark tones on the controls only. Keep the actual light colors exact.
            colors = []
            for code in pair:
                color = Color.from_srgb_hex(code)
                colors.append(Color(.12 + .88 * color.r, .12 + .88 * color.g,
                                    .12 + .88 * color.b).to_srgb_hex())
            theme = ui.FUTURE_DARK.with_accent(colors[1])
        gradient = LinearGradient.from_srgb_hex(*colors)
        root.theme = theme
        for slider, *_ in settings.values():
            slider.fill_gradient = gradient
        set_pair(pair)


def toggle_light(_event=None):
    with ui.state_transaction():
        dial.enabled = palette.enabled = profile.enabled = enabled.checked
        hint.visible = enabled.checked
        for slider, *_ in settings.values():
            slider.enabled = enabled.checked
        for sample in swatches:
            sample.enabled = enabled.checked
        update()


def validate(valid):
    done.enabled = swap.enabled = valid
    hex_label.text = words.text("hex" if valid else "bad")
    hex_label.color = root.theme.text_color("text" if valid else "error")
    hex_input.accessible_description = None if valid else hex_label.text


def load_sample():
    global syncing
    syncing = True
    try:
        for i, sample in enumerate(swatches):
            sample.selected = i == editing
        sample = swatches[editing]
        plane.accessible_name = sample.accessible_name
        plane.set_hex(sample.hex_value)
        hex_input.value = sample.hex_value
        validate(True)
    finally:
        syncing = False


def edit_pair(index):
    global editing, original
    if code.visible or not enabled.checked:
        return
    with ui.state_transaction():
        if editing is None:
            original = pairs[palette_name()]
        editing = index
        for item in (*controls, reset, source):
            item.visible = False
        for item in editor:
            item.visible = True
        enabled.visible = False
        layout()
        heading.text = words.text("colors")
        hint.text = words.text("precision")
        load_sample()
        window.focus_component(plane)


def edit_color(event):
    global syncing
    if editing is None or syncing:
        return
    from_input = event.source is hex_input
    text = hex_input.value if from_input else plane.hex_value
    valid = re.fullmatch(r"#?[0-9a-fA-F]{6}", text) is not None
    with ui.state_transaction():
        validate(valid)
        if not valid:
            return
        code = "#" + text.removeprefix("#").upper()
        syncing = True
        try:
            if from_input:
                plane.set_hex(code)
            else:
                hex_input.value = code
        finally:
            syncing = False
        pair = list(pairs[palette_name()])
        pair[editing] = code
        compare.checked = False
        set_pair(tuple(pair))


def swap_colors(_event):
    if editing is not None and swap.enabled:
        with ui.state_transaction():
            compare.checked = False
            set_pair(pairs[palette_name()][::-1])
            load_sample()


def finish(keep):
    global editing, original
    if editing is None or (keep and not done.enabled):
        return
    with ui.state_transaction():
        if not keep:
            pairs[palette_name()] = original
        sample = swatches[editing]
        sample.selected = False
        editing = original = None
        compare.checked = False
        for item in editor:
            item.visible = False
        for item in (*controls, reset, source):
            item.visible = True
        heading.text = words.text("light")
        hint.text = words.text("hint")
        apply_palette()
        enabled.visible = True
        layout()
        window.focus_component(sample)


def escape(event):
    key = event.data.get("event")
    if (editing is not None and key and key.editing_key_code == 0x1B
            and not (key.meta or key.ctrl or key.alt or event.default_prevented)):
        finish(False)
        event.prevent_default()


def translate(lang):
    tr = words.text
    language.selected_index = words.languages.index(lang)
    language.accessible_name = tr("language")
    heading.text = tr("colors" if editing is not None else "light")
    palette.accessible_name = tr("palette")
    profile.accessible_name = tr("mode")
    enabled.text, reset.text = tr("on"), tr("reset")
    code.accessible_name, disk.accessible_name = tr("code"), tr("preview")
    hint.text = tr("precision" if editing is not None else "hint")
    dial.accessible_name, dial.accessible_description = tr("angle"), tr("hint")
    source.text = tr("edit") if code.visible else "Python"
    for key, (slider, caption, *_) in settings.items():
        slider.accessible_name = caption.text = tr(key)
    for i, role in enumerate(("glow", "shadow")):
        titles[i].text = swatches[i].accessible_name = tr(role)
    done.text, cancel.text, swap.text = tr("done"), tr("cancel"), tr("swap")
    compare.text = tr("before")
    hex_input.accessible_name = tr("hex")
    validate(done.enabled)
    plane.set_channel_labels(hue=tr("hue"), saturation=tr("saturation"), value=tr("value"),
                             description=tr("channel"))
    plane.accessible_description = tr("help")
    if editing is not None:
        plane.accessible_name = swatches[editing].accessible_name
    if not enabled.checked:
        reading.text = tr("off")
    elif compare.checked:
        reading.text = tr("before")


def toggle_code(_event):
    with ui.state_transaction():
        code.visible = not code.visible
        for item in (*controls, *swatches, *titles):
            item.visible = not code.visible
        source.text = words.text("edit") if code.visible else "Python"
        if code.visible:
            code.value = python_card()


def defaults(_event):
    with ui.state_transaction():
        pairs.update(PALETTES)
        palette.selected_index = profile.selected_index = 0
        enabled.checked = True
        for slider, _, _, value, _ in settings.values():
            slider.value = value
        apply_palette()


def layout(_event=None):
    width, height = window.width, window.height
    split = min(width - 374, round(width * 580 / 1040))
    cx, cy = round(split / 2), round(height / 2)
    fit_scale = min(1., (min(split, height) - 12) / (2 * LIGHT_EXTENT))
    with ui.state_transaction():
        root.bounds = Rect(0, 0, width, height)
        disk.visual_scale = fit_scale
        name.font_size = round(48 * fit_scale)
        for widget, box in design:
            if box.x < 580:
                x, scale = 0, split / 580
            else:
                scale = (width - split) / 460
                x = split - 580 * scale
            left, right = round(x + scale * box.x), round(x + scale * box.right)
            shift = 57 if editing is not None and widget in (*titles, *swatches) else 0
            top = round(height * (box.y - shift) / 640)
            bottom = round(height * (box.bottom - shift) / 640)
            if widget is enabled or widget is compare:
                left = right - 138
            if widget is disk or widget is dial:
                radius = 124 if widget is disk else round(151 * fit_scale) + 13
                left, top = cx - radius, cy - radius
                right, bottom = cx + radius, cy + radius
            if widget is name or widget is reading:
                left = cx - box.width / 2
                top = round(cy + (box.y + box.height / 2 - 320) * fit_scale - box.height / 2)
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
palette.on("changed", apply_palette)
profile.on("changed", update)
enabled.on("changed", toggle_light)
compare.on("changed", update)
for index, swatch in enumerate(swatches):
    swatch.on("click", lambda _, i=index: edit_pair(i))
plane.on("color_changed", edit_color)
hex_input.on("changed", edit_color)
hex_input.on("submitted", lambda _: finish(True))
swap.on("click", swap_colors)
done.on("click", lambda _: finish(True))
cancel.on("click", lambda _: finish(False))
root.on("key_down", escape, capture=True)
language.on("changed", lambda e: setattr(words, "language", words.languages[e.data["index"]]))
words.subscribe(translate, immediate=True)
source.on("click", toggle_code)
reset.on("click", defaults)
window.on("resized", layout)
window.on("shown", fit)
layout()
apply_palette()
ui.mount(window, root)
app.run()
