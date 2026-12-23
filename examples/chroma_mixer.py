"""Chroma — edit a theme accent with RGB sliders or an HSV wheel. Try --wheel --lang pl."""

import argparse
import math
from dataclasses import replace

import swirui as ui
from swirui.rendering import (
    Color,
    LinearGradient,
    Rect,
    SceneNode,
    SceneNodeKind,
)
from swirui.widgets import Image

MESSAGES = {
    "en": {
        "title": "Mix your accent", "language": "Language", "swatches": "Presets",
        "red": "Red", "green": "Green", "blue": "Blue", "accent": "Theme accent",
        "mode": "Color model", "wheel": "Hue and saturation", "value": "Brightness",
        "hue": "Hue", "sat": "Saturation", "channel": "Color channel", "palette": "Harmony",
        "near": "Analogous", "triangle": "Triad", "split": "Split complement",
        "wheel_hint": "Choose a hue on the wheel. Adjust brightness below it.",
        "hint": "Drag up to brighten a channel. Hold Shift for fine control.",
    },
    "pl": {
        "title": "Dobierz kolor", "language": "Język", "swatches": "Gotowe kolory",
        "red": "Czerwony", "green": "Zielony", "blue": "Niebieski", "accent": "Kolor akcentu",
        "mode": "Model koloru", "wheel": "Odcień i nasycenie", "value": "Jasność",
        "hue": "Odcień", "sat": "Nasycenie", "channel": "Kanał koloru", "palette": "Harmonia",
        "near": "Pokrewne", "triangle": "Triada", "split": "Dzielona",
        "wheel_hint": "Wybierz odcień na kole. Paskiem pod kołem zmienisz jasność.",
        "hint": "Przesuń suwak w górę. Przytrzymaj Shift dla większej precyzji.",
    },
}
HARMONIES = ("analogous", "triadic", "split-complementary")
EMPTY = Rect(0, 0, 0, 0)
PRESETS = ("#FF596E", "#FF9A52", "#FFDC69", "#5AF1B2", "#38D7FF", "#A37BFF", "#FF6DDD")
CHANNELS = {
    "red": ("#922243", "#FF395E", "#FF969F"),
    "green": ("#00725A", "#00E096", "#9FFFF2"),
    "blue": ("#30369C", "#427CFF", "#77DDFF"),
}


def lighting_mask(size):
    """One reusable RGBA texture. The live accent shines through the translucent folds."""
    canvas = bytes.fromhex("0A0E1C")
    pixels = bytearray((canvas + b"\xff") * size * size)
    # A soft pool of the same accent fades to the canvas before the texture edges.
    for depth in range(40):
        radius = size * (.49 - depth * .006)
        color = canvas + bytes([255 - round(36 * (depth / 40) ** 2)])
        for row in range(round(size / 2 - radius), round(size / 2 + radius)):
            span = round(math.sqrt(max(0., radius ** 2 - (row + .5 - size / 2) ** 2)))
            center = row * size + size // 2
            pixels[4 * (center - span):4 * (center + span)] = color * (2 * span)
    angles = [math.tau * i / 180 for i in range(180)]
    directions = [(math.cos(a), math.sin(a), a) for a in angles]
    # Darken the accent towards the outer rim, catch a narrow white reflection,
    # then taper the reflected light into the shadow at the center.
    stops = (
        (0, canvas, 240), (.16, canvas, 0), (.23, b"\xf2\xff\xff", 251),
        (.39, canvas, 0), (.64, b"\x34\x18\x9d", 237), (.86, canvas, 0), (1, canvas, 255),
    )
    for layer in range(480):
        t = layer / 479
        edges = [[] for _ in range(size)]
        points = []
        for dx, dy, angle in directions:
            wave = math.sin(3 * angle + 4.8 * t) + .35 * math.cos(2 * angle - 5 * t)
            r = (.413 - .222 * t) * (1 + .145 * wave)
            points.append((size * (.5 + r * dx), size * (.5 + r * dy)))
        # Scan-convert from the outside in. The last contour wins at a fold.
        for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1], strict=True):
            for y in range(max(0, round(min(y1, y2))), min(size, round(max(y1, y2)))):
                edges[y].append(round(x1 + (x2 - x1) * (y + .5 - y1) / (y2 - y1)))
        for (lo, dark, a), (hi, light, b) in zip(stops, stops[1:], strict=False):
            if t <= hi:
                u = (t - lo) / (hi - lo)
                alpha = round(a + (b - a) * u * u * (3 - 2 * u))
                color = (dark if a > b else light) + bytes([alpha])
                break
        for y, row in enumerate(edges):
            row.sort()
            for left, right in zip(row[::2], row[1::2], strict=True):
                start, end = max(0, left) + y * size, min(size, right) + y * size
                pixels[4 * start:4 * end] = color * (end - start)
    return pixels


class Scale(ui.Widget):
    """Keep the end marks aligned with the 26 DIP glass handles."""

    def build_scene_node(self):
        b = self.bounds
        node = SceneNode(self.key, SceneNodeKind.GROUP, b, hit_testable=False)
        for i in range(17):
            y = b.y + 13 + i * (b.height - 26) / 16
            width = 12 if i % 4 == 0 else 5
            for side in (-1, 1):
                x = b.x + b.width / 2 + side * 25 - width / 2
                node.children.append(SceneNode(
                    f"{self.key}:{side}:{i}", SceneNodeKind.RECTANGLE, Rect(x, y, width, 1),
                    fill=Color(.57, .69, .96, .55 if width == 12 else .25), hit_testable=False,
                ))
        return node


def label(text="", size=17, *, align="center", alpha=1.):
    return ui.Label(text, bounds=EMPTY, font_size=size, min_font_size=13,
                    text_align=align, vertical_align="center", opacity=alpha)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--lang", choices=MESSAGES, default="en")
parser.add_argument("--wheel", action="store_true", help="Start with the HSV wheel")
args = parser.parse_args()
strings = ui.Translations(MESSAGES, language=args.lang, fallback="en")
app = ui.App("Chroma")
window = app.add_window(ui.Window(title="SwirUI · Chroma", width=1040, height=670,
                                  min_width=880, min_height=580))
theme = replace(
    ui.FUTURE_DARK, control_radius=18,
    palette=replace(ui.FUTURE_DARK.palette, surface="#171C31", raised="#222A44",
                    border="#4E5A78", text="#F2F6FF", canvas="#0A0E1C"),
    surface_style=ui.SurfaceStyle(kind="glass", reflection=.17, tint_opacity=.94, elevation=8),
)
root = ui.Panel(bounds=EMPTY, theme=theme, background=theme.surface_color("canvas"))
brand = label("SwirUI    /    Chroma", 22, align="left")
language = ui.SegmentedControl(("EN", "PL"), bounds=EMPTY, selected_index=int(args.lang == "pl"))
preview = ui.Panel(bounds=EMPTY, corner_radius=170)
if hasattr(app.renderer, "register_image_rgba"):
    app.renderer.register_image_rgba("folds", 800, 800, lighting_mask(800))
    mask = Image("folds", pixel_width=800, pixel_height=800, bounds=EMPTY)
else:
    mask = ui.SilkRibbon(bounds=EMPTY)
preview.add(mask)
code = label(size=39)
caption = label(alpha=.72)
card = ui.ThemeSurface(bounds=EMPTY)
title = label(size=26, align="left")
mode = ui.SegmentedControl(("RGB", "HSV"), bounds=EMPTY, selected_index=int(args.wheel))
presets = label(size=16, align="left", alpha=.8)
hint = label(size=15, alpha=.75)
card.add(title, mode, presets)
root.add(brand, language, preview, code, caption, card, hint)
sliders, names, numbers, scales = [], [], [], []
for colors in CHANNELS.values():
    slider = ui.Slider(
        bounds=EMPTY, orientation="vertical", maximum=255, glass_thumb=True,
        fill_gradient=LinearGradient.from_srgb_hex(*colors, angle=270),
    )
    sliders.append(slider)
    names.append(label(size=16, alpha=.86))
    numbers.append(label(size=25))
    scales.append(Scale(bounds=EMPTY))
    card.add(scales[-1], slider, names[-1], numbers[-1])
swatches = [ui.ColorSwatch(hex_code, bounds=EMPTY) for hex_code in PRESETS]
wheel = ui.ColorWheel(bounds=EMPTY, show_alpha=False, drag_preview=True)
harmony = ui.SegmentedControl(("Analogous", "Triad", "Split complement"), bounds=EMPTY,
                              selected_index=1)
companions = [ui.ColorSwatch("#000000", bounds=EMPTY) for _ in range(2)]
card.add(*swatches, wheel, harmony, *companions)


def layout(_event=None):
    w, h = window.width, window.height
    width, height = 432, min(520, h - 132)
    x, y = w - width - max(24, round((w - 880) / 5)), (h - height) // 2 + 16
    middle = x // 2
    size = min(x - 44, height - 66)
    with ui.state_transaction():
        root.bounds = Rect(0, 0, w, h)
        brand.bounds = Rect(38, 20, 290, 40)
        language.bounds = Rect(x + width - 120, 22, 120, 36)
        card.bounds = Rect(x, y, width, height)
        title.bounds = Rect(x + 36, y + 20, 210, 46)
        mode.bounds = Rect(x + 254, y + 25, 142, 36)
        wheel.bounds = Rect(x + 36, y + 75, 360, height - 206)
        harmony.bounds = Rect(x + 36, y + height - 118, 360, 36)
        for i, swatch in enumerate(companions):
            swatch.bounds = Rect(x + 36 + 186 * i, y + height - 70, 174, 44)
        for i, control in enumerate(sliders):
            left = x + 36 + 120 * i
            names[i].bounds = Rect(left, y + 78, 120, 26)
            numbers[i].bounds = Rect(left, y + 104, 120, 36)
            scales[i].bounds = control.bounds = Rect(left + 16, y + 152, 88, height - 282)
        presets.bounds = Rect(x + 36, y + height - 108, 300, 26)
        for i, control in enumerate(swatches):
            control.bounds = Rect(x + 36 + 52 * i, y + height - 70, 48, 44)
        top = y + (height - size - 94) // 2
        mask.bounds = Rect(middle - size / 2, top, size, size)
        preview.bounds = Rect(mask.bounds.x + 1, top + 1, size - 2, size - 2)
        code.bounds = Rect(middle - 160, y + height - 101, 320, 56)
        caption.bounds = Rect(middle - 160, y + height - 43, 320, 26)
        hint.bounds = Rect(x - 16, y + height + 4, width + 32, 34)


def refresh_palette(_event=None):
    with ui.state_transaction():
        wheel.harmony = HARMONIES[harmony.selected_index]
        colors = wheel.harmony_colors()
        for swatch, color in zip(companions, colors[1:], strict=True):
            swatch.value = color
            swatch.accessible_name = swatch.hex_value


def edit_channel(event):
    rgb = bytearray.fromhex(code.text[1:])
    rgb[sliders.index(event.source)] = int(event.data["value"])
    load_preset("#" + rgb.hex().upper())


def edit_wheel(event):
    color = event.data["hex_value"]
    if color == code.text:
        # Sub-byte movement can still change the rounded companion colors.
        refresh_palette()
    else:
        load_preset(color)


def load_preset(color):
    if code.text == color:
        return
    with ui.state_transaction():
        # Publish the hex value first. Mirrored slider events cannot feed back
        # or round away the wheel's high-precision drag position.
        code.text = color
        if wheel.hex_value != color:
            wheel.set_hex(color)
        for slider, value in zip(sliders, bytes.fromhex(color[1:]), strict=True):
            slider.value = value
        root.theme = theme.with_accent(color)
        preview.background = root.theme.surface_color("accent")
        refresh_palette()
        for control, number in zip(sliders, numbers, strict=True):
            number.text = f"{control.value:g}"
        for swatch, preset in zip(swatches, PRESETS, strict=True):
            swatch.selected = preset == color


def change_mode(_event=None):
    hsv = mode.selected_index == 1
    rgb_widgets = (presets, *sliders, *names, *numbers, *scales, *swatches)
    hsv_widgets = (wheel, harmony, *companions)
    outgoing = rgb_widgets if hsv else hsv_widgets
    with ui.state_transaction():
        # End edits before hiding the focused control; keep unrelated focus intact.
        if window.focused_component in outgoing:
            window.focus_component(mode)
        captured = window.pointer_capture_component
        if captured in outgoing:
            window.release_pointer_capture(captured)
        for widget in rgb_widgets:
            widget.visible = not hsv
        for widget in hsv_widgets:
            widget.visible = hsv
        hint.text = strings.text("wheel_hint" if hsv else "hint")


def translate(_event=None):
    strings.language = ("en", "pl")[language.selected_index]
    tr = strings.text
    with ui.state_transaction():
        title.text = tr("title")
        caption.text = tr("accent")
        language.accessible_name = tr("language")
        presets.text = tr("swatches")
        mode.accessible_name = tr("mode")
        wheel.accessible_name = tr("wheel")
        wheel.accessible_description = tr("wheel_hint")
        wheel.set_channel_labels(hue=tr("hue"), saturation=tr("sat"), value=tr("value"),
                                 description=tr("channel"))
        harmony.accessible_name = tr("palette")
        harmony.labels = (tr("near"), tr("triangle"), tr("split"))
        change_mode()
        for channel, slider, name in zip(CHANNELS, sliders, names, strict=True):
            slider.accessible_name = name.text = tr(channel)
            slider.accessible_description = tr("hint")


layout()
translate()
load_preset(PRESETS[5])
window.on("resized", layout)
language.on("changed", translate)
mode.on("changed", change_mode)
wheel.on("color_changed", edit_wheel)
harmony.on("changed", refresh_palette)
for swatch in companions:
    swatch.on("click", lambda _, item=swatch: load_preset(item.hex_value))
for slider in sliders:
    slider.on("changed", edit_channel)
for swatch, preset in zip(swatches, PRESETS, strict=True):
    swatch.on("click", lambda _, color=preset: load_preset(color))
ui.mount(window, root)
app.run()
