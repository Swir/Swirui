"""Chroma — light a folded silk loop with an RGB or HSV palette. Try --wheel --lang pl."""

import argparse
import math
import re
from dataclasses import replace

import swirui as ui
from swirui.rendering import (
    Color,
    CornerRadius,
    Glow,
    LinearGradient,
    Rect,
    SceneNode,
    SceneNodeKind,
)

MESSAGES = {
    "en": {
        "title": "Mix your accent", "language": "Language", "swatches": "Presets",
        "red": "Red", "green": "Green", "blue": "Blue", "accent": "Theme accent",
        "mode": "Color model", "wheel": "Hue and saturation", "value": "Brightness",
        "hue": "Hue", "sat": "Saturation", "channel": "Color channel", "palette": "Harmony",
        "twist": "Twist", "turn": "Turn", "turn_hint": "Advance the fold by a quarter turn",
        "near": "Analogous", "triangle": "Triad", "split": "Split complement",
        "wheel_hint": "Choose a hue on the wheel. Adjust brightness below it.",
        "hint": "Drag up to brighten a channel. Hold Shift for fine control.",
        "slider_keys": "Use arrow keys to adjust, Page Up and Page Down for larger steps, "
                       "or Home and End for the minimum and maximum.",
        "wheel_keys": "Left and Right adjust hue, Up and Down adjust saturation, "
                      "Page Up and Page Down adjust brightness.",
    },
    "pl": {
        "title": "Dobierz kolor", "language": "Język", "swatches": "Gotowe kolory",
        "red": "Czerwony", "green": "Zielony", "blue": "Niebieski", "accent": "Kolor akcentu",
        "mode": "Model koloru", "wheel": "Odcień i nasycenie", "value": "Jasność",
        "hue": "Odcień", "sat": "Nasycenie", "channel": "Kanał koloru", "palette": "Harmonia",
        "twist": "Skręt", "turn": "Obróć", "turn_hint": "Przesuń fałdę o ćwierć obrotu",
        "near": "Pokrewne", "triangle": "Triada", "split": "Dzielona",
        "wheel_hint": "Wybierz odcień na kole. Paskiem pod kołem zmienisz jasność.",
        "hint": "Przesuń suwak w górę. Przytrzymaj Shift dla większej precyzji.",
        "slider_keys": "Użyj strzałek do regulacji, Page Up i Page Down do większych zmian, "
                       "a Home i End do ustawienia minimum i maksimum.",
        "wheel_keys": "Strzałki w lewo i w prawo zmieniają odcień, w górę i w dół nasycenie, "
                      "a Page Up i Page Down jasność.",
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


class Backlight(ui.Widget):
    """Two soft reflections behind the loop, independent of its moving folds."""

    reverse = Color(0, 0, 0, 0)

    def build_scene_node(self):
        b = self.bounds
        group = SceneNode(self.key, SceneNodeKind.GROUP, b, hit_testable=False)
        if b.width:
            accent = self.effective_theme.decorative_color("accent")
            spots = ((.34, .33, accent), (.65, .65, self.reverse))
            for i, (x, y, ink) in enumerate(spots):
                spot = Rect(b.x + x * b.width - 2, b.y + y * b.width - 2, 4, 4)
                glow = Glow(ink.with_alpha(.115), blur_radius=.47 * b.width)
                group.add(glow.to_scene_node(
                    f"{self.key}:spot:{i}", spot, corner_radius=CornerRadius.uniform(2),
                ))
        return group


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
parser.add_argument("--reduced-motion", action="store_true", help="Change folds instantly")
parser.add_argument("--accent", default=PRESETS[5], help="Six-digit sRGB color, e.g. A37BFF")
parser.add_argument("--harmony", choices=HARMONIES, default="triadic")
parser.add_argument("--phase", type=float, default=.125, help="Fold position in turns")
parser.add_argument("--twist", type=float, default=.78, help="Fold depth, from 0 to 1")
args = parser.parse_args()
if not re.fullmatch(r"#?[0-9a-fA-F]{6}", args.accent):
    parser.error("--accent must be a six-digit sRGB color")
if not 0 <= args.twist <= 1 or not math.isfinite(args.phase):
    parser.error("--twist must be between 0 and 1 and --phase must be finite")
strings = ui.Translations(MESSAGES, language=args.lang, fallback="en")
app = ui.App("Chroma")
window = app.add_window(ui.Window(title="SwirUI · Chroma", width=1040, height=670,
                                  min_width=880, min_height=580))
clock = ui.AnimationController(app, window)
window.on("closed", lambda _: clock.dispose())
theme = replace(
    ui.FUTURE_DARK, control_radius=18, reduced_motion=args.reduced_motion,
    palette=replace(ui.FUTURE_DARK.palette, surface="#171C31", raised="#222A44",
                    border="#4E5A78", text="#F2F6FF", canvas="#0A0E1C"),
    surface_style=ui.SurfaceStyle(kind="glass", reflection=.17, tint_opacity=.94, elevation=8),
)
root = ui.Panel(bounds=EMPTY, theme=theme, background=theme.surface_color("canvas"))
brand = label("SwirUI    /    Chroma", 22, align="left")
language = ui.SegmentedControl(("EN", "PL"), bounds=EMPTY, selected_index=int(args.lang == "pl"))
backlight = Backlight(bounds=EMPTY)
preview = ui.SilkLoop(bounds=EMPTY, animations=clock, phase=args.phase, twist=args.twist)
code = label(size=36)
caption = label(alpha=.72)
twist_label = label(size=17, align="left")
twist = ui.Slider(bounds=EMPTY, value=100 * args.twist, step=.1, glass_thumb=True)
turn = ui.Button("Turn", bounds=EMPTY, text_align="center", gloss=.37, animations=clock)
card = ui.ThemeSurface(bounds=EMPTY)
title = label(size=26, align="left")
mode = ui.SegmentedControl(("RGB", "HSV"), bounds=EMPTY, selected_index=int(args.wheel))
presets = label(size=16, align="left", alpha=.8)
hint = label(size=15, alpha=.75)
card.add(title, mode, presets)
root.add(backlight, brand, language, preview, code, caption, twist_label, twist, turn, card, hint)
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
                              selected_index=HARMONIES.index(args.harmony))
companions = [ui.ColorSwatch("#000000", bounds=EMPTY) for _ in range(2)]
card.add(*swatches, wheel, harmony, *companions)


def layout(_event=None):
    w, h = window.width, window.height
    width, height = 432, min(520, h - 132)
    x, y = w - width - max(24, round((w - 880) / 5)), (h - height) // 2 + 16
    middle = x // 2
    size = min(x - 44, height - 104)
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
        bottom = y + height
        preview.bounds = Rect(middle - size / 2, bottom - size - 135, size, size)
        backlight.bounds = preview.bounds
        code.bounds = Rect(middle - 160, bottom - 136, 320, 46)
        caption.bounds = Rect(middle - 160, bottom - 88, 320, 26)
        gutter = max(32, middle - 210)
        twist_label.bounds = Rect(gutter, bottom - 42, 60, 42)
        twist.bounds = Rect(gutter + 64, bottom - 42, x - 2 * gutter - 196, 42)
        turn.bounds = Rect(x - gutter - 108, bottom - 42, 108, 42)
        hint.bounds = Rect(x - 16, y + height + 4, width + 32, 34)


def refresh_palette(_event=None):
    with ui.state_transaction():
        wheel.harmony = HARMONIES[harmony.selected_index]
        colors = wheel.harmony_colors()
        for swatch, color in zip(companions, colors[1:], strict=True):
            swatch.value = color
            swatch.accessible_name = swatch.hex_value
        reverse = Color.from_srgb_hex(companions[0].hex_value)
        if preview.secondary != reverse:
            preview.secondary = backlight.reverse = reverse
            backlight.invalidate(reason="color")
        twist.fill_gradient = LinearGradient.from_srgb_hex(
            companions[0].hex_value, wheel.hex_value, companions[1].hex_value,
        )


def edit_channel(event):
    rgb = bytearray.fromhex(code.text[1:])
    rgb[sliders.index(event.source)] = int(event.data["value"])
    load_preset("#" + rgb.hex().upper())


syncing_wheel = False


def edit_wheel(event):
    if syncing_wheel:
        return
    color = event.data["hex_value"]
    if color == code.text:
        # Sub-byte movement can still change the rounded companion colors.
        refresh_palette()
    else:
        load_preset(color)


def load_preset(color):
    global syncing_wheel
    if code.text == color:
        return
    with ui.state_transaction():
        # Publish the hex value first. Mirrored slider events cannot feed back
        # or round away the wheel's high-precision drag position.
        code.text = color
        if wheel.hex_value != color:
            # The mirror emits color_changed synchronously. Refresh the palette
            # once below, after all controls have received the new color.
            syncing_wheel = True
            try:
                wheel.set_hex(color)
            finally:
                syncing_wheel = False
        for slider, value in zip(sliders, bytes.fromhex(color[1:]), strict=True):
            slider.value = value
        root.theme = theme.with_accent(color)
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
        twist_label.text = twist.accessible_name = tr("twist")
        twist.accessible_description = tr("slider_keys")
        turn.text = turn.accessible_name = tr("turn")
        turn.accessible_description = tr("turn_hint")
        language.accessible_name = tr("language")
        presets.text = tr("swatches")
        mode.accessible_name = tr("mode")
        wheel.accessible_name = tr("wheel")
        wheel.accessible_description = f'{tr("wheel_keys")} {tr("wheel_hint")}'
        wheel.set_channel_labels(hue=tr("hue"), saturation=tr("sat"), value=tr("value"),
                                 description=tr("channel"))
        harmony.accessible_name = tr("palette")
        harmony.labels = (tr("near"), tr("triangle"), tr("split"))
        change_mode()
        for channel, slider, name in zip(CHANNELS, sliders, names, strict=True):
            slider.accessible_name = name.text = tr(channel)
            slider.accessible_description = f'{tr("slider_keys")} {tr("hint")}'


def shape_loop(_event):
    preview.twist = twist.value / 100


layout()
translate()
load_preset("#" + args.accent.removeprefix("#").upper())
window.on("resized", layout)
language.on("changed", translate)
mode.on("changed", change_mode)
twist.on("changed", shape_loop)
turn.on("click", lambda _: preview.turn_by())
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
