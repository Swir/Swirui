"""Interactive retained slider and progress controls demo."""

import argparse
from dataclasses import replace

from swirui import (
    NEON_BLUE,
    AnimationController,
    App,
    Checkbox,
    Label,
    Panel,
    ProgressBar,
    ProgressRing,
    RangeSlider,
    SilkRibbon,
    Slider,
    SurfaceStyle,
    Switch,
    ThemeSurface,
    Translations,
    Window,
    mount,
    state_transaction,
)
from swirui.core import Event
from swirui.rendering import Color, GradientStop, LinearGradient, Point, Rect

MESSAGES = {
    "en": {
        "title": "Range and progress", "progress": "Preview progress",
        "bar": "Progress bar", "ring": "Progress ring", "range": "Allowed range",
        "lower": "Lower limit", "upper": "Upper limit", "lock": "Lock sliders",
        "disable": "Disable indicators", "motion": "Reduce motion",
        "hint": "Hold Shift for finer adjustments.",
    },
    "pl": {
        "title": "Zakres i postęp", "progress": "Podgląd postępu",
        "bar": "Pasek postępu", "ring": "Pierścień postępu", "range": "Dozwolony zakres",
        "lower": "Dolna granica", "upper": "Górna granica", "lock": "Blokuj suwaki",
        "disable": "Wyłącz wskaźniki", "motion": "Ogranicz ruch",
        "hint": "Przytrzymaj Shift, by zwolnić ruch.",
    },
}
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--lang", choices=MESSAGES, default="en")
parser.add_argument("--step", type=float, default=1, help="Step size for the progress slider.")
parser.add_argument("--range-step", type=float, default=5, help="Step size for both range limits.")
parser.add_argument("--tips", action="store_true", help="Show each handle's percentage above it.")
parser.add_argument(
    "--colors", nargs="+", type=Color.from_hex, metavar="HEX",
    help="Share 2 to 32 evenly spaced colors (RRGGBB or RRGGBBAA) across the four controls.",
)
args = parser.parse_args()
if args.colors and not 2 <= len(args.colors) <= 32:
    parser.error("--colors requires 2 to 32 colors")

extra = 26 if args.tips else 0
height = 420 + 2 * extra
tr = Translations(MESSAGES, language=args.lang).text
title = "SwirUI — " + tr("title")
app = App(title)
window = app.add_window(Window(title=title, width=700, height=height,
                               min_width=700, min_height=height))
clock = AnimationController(app, window)
window.on("closed", lambda _: clock.dispose())
theme = replace(NEON_BLUE.with_accent("#83E6C2"), control_radius=16,
                motion_duration=.32,
                surface_style=SurfaceStyle(kind="glass", tint_opacity=.83, elevation=6))
root = Panel(bounds=Rect(0, 0, 700, height), theme=theme)
card = ThemeSurface(bounds=Rect(30, 88, 640, 250 + 2 * extra))
stops = (
    GradientStop(0, Color.from_hex("#9234ED")),
    GradientStop(.48, Color.from_hex("#187BD8")),
    GradientStop(1, Color.from_hex("#14D789")),
)
if args.colors:
    last = len(args.colors) - 1
    stops = tuple(GradientStop(i / last, color) for i, color in enumerate(args.colors))
scale = LinearGradient(Point(0, .5), Point(1, .5), stops)


def number(value: float) -> str:
    text = f"{value:g}"
    return text.replace(".", ",") if args.lang == "pl" else text


def percentage(value: float) -> str:
    return number(value) + "%"


volume = Slider(
    key="volume",
    bounds=Rect(54, 148, 398, 40 + extra),
    value_tip=percentage if args.tips else None,
    value=42.0,
    step=args.step,
    glass_thumb=True,
    fill_gradient=scale,
    accessible_name=tr("progress"),
    accessible_description=tr("hint"),
)
progress = ProgressBar(
    key="progress",
    bounds=Rect(54, 198 + extra, 398, 6),
    value=volume.value,
    fill_gradient=scale,
    animations=clock,
    accessible_name=tr("bar"),
)
ring = ProgressRing(
    key="ring",
    bounds=Rect(512, 105 + extra / 2, 108, 108),
    value=volume.value,
    thickness=9.0,
    segments=64,
    sweep_stops=scale.stops,
    smooth_sweep=True,
    animations=clock,
    accessible_name=tr("ring"),
)
allowed = RangeSlider(
    key="allowed-range",
    bounds=Rect(54, 274 + extra, 570, 44 + extra),
    value_tip=percentage if args.tips else None,
    lower_value=20.0,
    upper_value=80.0,
    step=args.range_step,
    thumb_names=(tr("lower"), tr("upper")),
    glass_thumb=True,
    fill_gradient=scale,
    accessible_name=tr("range"),
    accessible_description=tr("hint"),
)
progress_value = Label(
    "", bounds=Rect(ring.bounds.x + 15, ring.bounds.y, ring.bounds.width - 30, ring.bounds.height),
    font_size=20, min_font_size=12, text_align="center", vertical_align="center",
)
range_value = Label("", bounds=Rect(422, 239 + extra, 193, 32), font_size=18, text_align="right")
disable_indicators = Checkbox(tr("disable"), bounds=Rect(475, height - 67, 200, 44))
lock_sliders = Checkbox(tr("lock"), bounds=Rect(301, height - 67, 156, 44))
reduced = Switch(tr("motion"), bounds=Rect(286, 106, 166, 38), font_size=15)
card.add(Label(tr("progress"), bounds=Rect(54, 112, 223, 34), font_size=21),
         volume, progress, ring, progress_value,
         Label(tr("range"), bounds=Rect(54, 237 + extra, 350, 34), font_size=21),
         range_value, allowed,
         reduced)
root.add(SilkRibbon(bounds=Rect(298, 0, 383, 186)),
         Label(tr("title"), bounds=Rect(30, 22, 390, 52), font_size=32),
         card,
         Label(tr("hint"), bounds=Rect(32, height - 60, 263, 36), font_size=15),
         lock_sliders, disable_indicators)
mount(window, root)


def update_progress(event: Event | None = None) -> None:
    # Ease track clicks and Home/End, but follow drags and repeated key steps directly.
    source = event.data.get("input_event") if event else None
    animate = source is None or source.type == "pointer_down" or (
        source.type == "key_down" and source.data["event"].editing_key_code in (0x23, 0x24)
    )
    progress.set_value(volume.value, animate=animate)
    ring.set_value(volume.value, animate=animate)
    progress_value.text = percentage(volume.value)


def update_range(*_args: object) -> None:
    range_value.text = number(allowed.lower_value) + "–" + percentage(allowed.upper_value)


def update_motion(_event: Event) -> None:
    root.theme = replace(theme, reduced_motion=reduced.checked)


def update_indicators(*_args: object) -> None:
    with state_transaction():
        progress.enabled = ring.enabled = not disable_indicators.checked


def update_sliders(*_args: object) -> None:
    with state_transaction():
        volume.enabled = allowed.enabled = not lock_sliders.checked


disable_indicators.on("changed", update_indicators)
lock_sliders.on("changed", update_sliders)
reduced.on("changed", update_motion)
volume.on("changed", update_progress)
allowed.on("changed", update_range)
update_progress()
update_range()

app.run()
