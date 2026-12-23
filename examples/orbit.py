"""Orbit — compare angular color, faceted color and track contrast on a live ring."""

import argparse
import math
from dataclasses import replace

import swirui as ui
from swirui.rendering import Color, CornerRadius, LinearGradient, Rect, SceneNode, SceneNodeKind

RAMPS = {
    "Aurora": ("#88FFE3", "#32DAFB", "#4176FF", "#C080FF", "#FF6FB1", "#FFBF82", "#88FFE3"),
    "Solar": ("#FFF2A4", "#FFC34A", "#FF632C", "#EC2869", "#B453FF", "#FD8A69", "#FFF2A4"),
    "Prism": ("#A4B7FF", "#CC75FF", "#FF66B5", "#FFC466", "#8BFC90", "#55E8FF", "#A4B7FF"),
}
MESSAGES = {
    "en": {
        "title": "Ring settings", "palette": "Color palette", "progress": "Progress",
        "track": "Track opacity", "smooth": "Smooth gradient", "language": "Language",
        "dial": "Progress dial",
        "hint": "Drag the ring or a slider. Hold Shift for finer control.",
    },
    "pl": {
        "title": "Ustawienia pierścienia", "palette": "Paleta kolorów", "progress": "Postęp",
        "track": "Krycie tła", "smooth": "Płynny gradient", "language": "Język",
        "dial": "Pokrętło postępu",
        "hint": "Przeciągnij pierścień lub suwak. Z Shift ruch jest 10× wolniejszy.",
    },
}


class DialMarks(ui.Widget):
    """Draw the scale in a single decorative widget, outside the ring."""

    def build_scene_node(self):
        node = SceneNode(self.key, SceneNodeKind.RECTANGLE, self.bounds, fill=Color(0, 0, 0, 0),
                         hit_testable=False)
        b = self.bounds
        radius = b.width / 2 - 3
        for i in range(60):
            angle = i * math.tau / 60
            x = b.x + b.width / 2 + math.sin(angle) * radius
            y = b.y + b.height / 2 - math.cos(angle) * radius
            r, alpha = (2.5, .72) if i % 5 == 0 else (1.2, .24)
            node.children.append(SceneNode(
                f"{self.key}:mark:{i}", SceneNodeKind.RECTANGLE, Rect(x - r, y - r, 2 * r, 2 * r),
                corner_radius=CornerRadius.uniform(r), fill=Color(.68, .8, 1, alpha),
                hit_testable=False,
            ))
        return node


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--lang", choices=MESSAGES, default="en")
args = parser.parse_args()
strings = ui.Translations(MESSAGES, language=args.lang, fallback="en")
app = ui.App("Orbit")
window = app.add_window(ui.Window(title="SwirUI · Orbit", width=1024, height=620,
                                  min_width=900, min_height=560))
theme = replace(
    ui.FUTURE_DARK, control_radius=20,
    palette=replace(ui.FUTURE_DARK.palette, surface="#181E31", raised="#242C43",
                    border="#627092", text="#F1F6FF", canvas="#0A0F1D"),
    surface_style=ui.SurfaceStyle(kind="glass", reflection=.16, tint_opacity=.91, elevation=6),
)
root = ui.Panel(bounds=Rect(0, 0, 1024, 620), theme=theme, background=theme.surface_color("canvas"))


def label(text, x, y, width, height, size, align="left", alpha=1.):
    return ui.Label(text, bounds=Rect(x, y, width, height), font_size=size, min_font_size=13,
                    text_align=align, vertical_align="center", opacity=alpha)


brand = label("SwirUI    /    Orbit", 40, 21, 300, 40, 21)
language = ui.SegmentedControl(("EN", "PL"), bounds=Rect(866, 22, 118, 36),
                               selected_index=int(args.lang == "pl"))
marks = DialMarks(bounds=Rect(64, 126, 410, 410))
ring = ui.RadialSlider(bounds=Rect(85, 147, 368, 368), value=78, thickness=34, segments=48,
                       smooth_sweep=True, track_opacity=.28)
percent = label("78%", 142, 265, 254, 104, 84, "center")
caption = label("", 142, 367, 254, 34, 18, "center", .75)

ribbon = ui.SilkRibbon(bounds=Rect(456, 22, 610, 592))
card = ui.ThemeSurface(bounds=Rect(540, 95, 444, 474))
title = label("", 576, 119, 372, 48, 28)
palette_label = label("", 576, 186, 372, 30, 16, alpha=.8)
palette = ui.SegmentedControl(tuple(RAMPS), bounds=Rect(576, 225, 372, 42))
amount_label = label("", 576, 296, 276, 30, 17)
amount = ui.Slider(bounds=Rect(576, 329, 372, 36), value=78, step=1, glass_thumb=True)
amount_value = label("", 852, 296, 96, 30, 17, "right")
opacity_label = label("", 576, 384, 276, 30, 17)
opacity = ui.Slider(bounds=Rect(576, 417, 372, 36), value=28, step=1, glass_thumb=True)
opacity_value = label("", 852, 384, 96, 30, 17, "right")
smooth = ui.Switch("", bounds=Rect(576, 489, 372, 44), checked=True, font_size=17)
hint = label("", 536, 574, 452, 36, 14, "center", .68)
card.add(title, palette_label, palette, amount_label, amount_value, amount,
         opacity_label, opacity_value, opacity, smooth)
root.add(ribbon, brand, language, marks, ring, percent, caption, card, hint)


def layout(_event):
    w, h = window.width, window.height
    # Reserve room for both the language switch and the keyboard hint.
    right = w - max(24, 40 + round((w - 1024) / 4))
    left = right - 444
    top = max(72, round((h - 430) / 2))
    height = min(474, h - top - 46)
    x, y = round(left / 2), round(top + height / 2)
    size = min(left - 116, h - 196, 560)
    with ui.state_transaction():
        root.bounds = Rect(0, 0, w, h)
        language.bounds = Rect(right - 118, 22, 118, 36)
        marks.bounds = Rect(x - size / 2, y - size / 2, size, size)
        ring.bounds = Rect(x - size / 2 + 21, y - size / 2 + 21, size - 42, size - 42)
        width = min(230, size - 156)
        percent.bounds = Rect(x - width / 2, y - 64, width, 96)
        caption.bounds = Rect(x - 115, y + 34, 230, 34)
        card.bounds = Rect(left, top, 444, height)
        ribbon.bounds = Rect(left - 50, top - 42, 568, height + 44)
        hint.bounds = Rect(left, top + height + 5, 444, 36)
        for widget, b in design:
            dy = round((b.y - 95) * height / 474)
            widget.bounds = Rect(left + b.x - 540, top + dy, b.width, b.height)


def turn_dial(event):
    amount.value = event.data["value"]


def refresh(_event=None):
    with ui.state_transaction():
        if ring.value != amount.value:
            ring.value = amount.value
        percent.text = amount_value.text = f"{amount.value:g}%"
        ring.track_opacity = opacity.value / 100
        opacity_value.text = f"{opacity.value:g}%"
        ring.smooth_sweep = smooth.checked


def recolor(_event=None):
    colors = tuple(RAMPS.values())[palette.selected_index]
    ramp = LinearGradient.from_srgb_hex(*colors, offsets=(0, .12, .27, .46, .61, .78, 1))
    with ui.state_transaction():
        root.theme = theme.with_accent(colors[0])
        amount.fill_gradient = ramp
        ring.sweep_stops = ramp.stops


def translate(_event=None):
    strings.language = ("en", "pl")[language.selected_index]
    tr = strings.text
    with ui.state_transaction():
        title.text = tr("title")
        language.accessible_name = tr("language")
        palette_label.text = palette.accessible_name = tr("palette")
        caption.text = amount_label.text = tr("progress")
        amount.accessible_name = tr("progress")
        ring.accessible_name = tr("dial")
        opacity_label.text = opacity.accessible_name = tr("track")
        smooth.text = smooth.accessible_name = tr("smooth")
        hint.text = ring.accessible_description = tr("hint")
        amount.accessible_description = opacity.accessible_description = tr("hint")


design = [(widget, widget.bounds) for widget in card.children]
layout(None)
window.on("resized", layout)
ring.on("changed", turn_dial)
for control in (amount, opacity, smooth):
    control.on("changed", refresh)
palette.on("changed", recolor)
language.on("changed", translate)
recolor()
translate()
refresh()
ui.mount(window, root)
app.run()
