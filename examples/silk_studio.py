"""Move a satin highlight and compare glass and acrylic over the same fold."""

import argparse
from dataclasses import replace

import swirui as ui
from swirui.core import Event
from swirui.platforms import PointerButton
from swirui.rendering import Rect

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--accent", default="3CC9EE", help="Initial opaque color in RRGGBB hex.")
parser.add_argument("--lens", action="store_true", help="Show the adjustable material preview.")
args = parser.parse_args()
try:
    initial = ui.NEON_BLUE.with_accent(args.accent)
except ValueError as exc:
    parser.error(str(exc))

app = ui.App("Silk studio")
window = app.add_window(ui.Window(
    title="SwirUI — Silk studio", width=920, height=600, min_width=920, min_height=600,
))
clock = ui.AnimationController(app, window)
window.on("closed", lambda _: clock.dispose())
root = ui.Panel(bounds=Rect(0, 0, 920, 600), theme=initial)
ribbon = ui.SilkRibbon(key="silk", bounds=Rect(40, 72, 840, 370))
show_lens = ui.Switch("Show lens", bounds=Rect(352, 27, 154, 42), checked=args.lens)
light = ui.Switch("Light theme", bounds=Rect(518, 27, 169, 42))
reduced = ui.Switch("Reduce motion", bounds=Rect(690, 27, 198, 42))
lens = ui.ThemeSurface(key="lens", bounds=Rect(345, 104, 230, 230))
controls = ui.ThemeSurface(
    bounds=Rect(32, 370, 856, 198),
    style=ui.SurfaceStyle(kind="glass", tint_opacity=.72, elevation=6, blur_radius=14),
)
position = ui.Slider(
    key="highlight", bounds=Rect(62, 436, 474, 48), accessible_name="Highlight position",
    value=100 * ribbon.glint_position, step=.1,
)
percent = ui.Label("27%", bounds=Rect(386, 395, 150, 34), font_size=22, text_align="right")
upper_edge = ui.Label("Upper edge", bounds=Rect(62, 493, 155, 30), font_size=16)
fold = ui.Label("Fold", bounds=Rect(416, 493, 120, 30), font_size=16, text_align="right")
blur = ui.Slider(
    key="blur", bounds=Rect(122, 486, 192, 48), minimum=1, maximum=64, value=28,
    accessible_name="Lens blur radius",
)
radius = ui.Label("", bounds=Rect(316, 494, 58, 32), text_align="right")
acrylic = ui.Switch("Acrylic", bounds=Rect(404, 489, 132, 42))
blur_label = ui.Label("Blur", bounds=Rect(62, 494, 60, 32))
sweep = ui.Button("Sweep light", bounds=Rect(594, 490, 264, 48), text_align="center")
color_code = ui.Label("", bounds=Rect(710, 399, 148, 28), text_align="right", font_size=16)
accent = initial.palette.accent
destination = 100.0


def update_lens(_event: Event | None = None) -> None:
    with ui.state_transaction():
        for widget in (lens, blur_label, blur, radius, acrylic):
            widget.visible = show_lens.checked
        upper_edge.visible = fold.visible = not show_lens.checked
        radius.text = f"{blur.value:g}"
        lens.style = ui.SurfaceStyle(
            kind="acrylic" if acrylic.checked else "glass",
            blur_radius=blur.value, tint_opacity=.16, reflection=.72,
            border_opacity=.55, elevation=10, tilt_x=15, tilt_y=-23,
        )


def apply_theme(_event: Event | None = None) -> None:
    base = ui.FUTURE_LIGHT if light.checked else ui.NEON_BLUE
    with ui.state_transaction():
        theme = replace(base.with_accent(accent), reduced_motion=reduced.checked)
        root.theme = theme
        lens.theme = replace(
            theme, control_radius=38, palette=replace(theme.palette, border="#B5D9FF"),
        )
        color_code.text = accent
        if reduced.checked and clock.active_count:
            clock.cancel_all()
            position.value = destination


def change_color(color: str) -> None:
    global accent
    accent = color
    apply_theme()


def move_highlight(event: Event) -> None:
    if event.data.get("input_event") is not None:
        clock.cancel_all()
    ribbon.glint_position = position.value / 100
    percent.text = f"{position.value:g}%"


def grab_handle(event: Event) -> None:
    if not event.default_prevented and event.data["event"].button is PointerButton.LEFT:
        clock.cancel_all()


def sample(value: float) -> None:
    position.value = value


def sweep_light(_event: Event) -> None:
    global destination
    start = destination if clock.active_count else position.value
    destination = 0.0 if start >= 50 else 100.0
    clock.cancel_all()
    if reduced.checked:
        sample(destination)
    else:
        clock.play(ui.Tween(position.value, destination, 1.4, sample, easing=ui.ease_in_out_cubic))


light.on("changed", apply_theme)
reduced.on("changed", apply_theme)
show_lens.on("changed", update_lens)
blur.on("changed", update_lens)
acrylic.on("changed", update_lens)
position.on("pointer_down", grab_handle)
position.on("changed", move_highlight)
sweep.on("click", sweep_light)
controls.add(
    ui.Label("Highlight position", bounds=Rect(62, 395, 295, 34), font_size=22), percent,
    position, upper_edge, fold, blur_label, blur, radius, acrylic,
    ui.Label("Accent", bounds=Rect(594, 395, 110, 34), font_size=22), color_code,
)
base_name = "Ice" if accent == "#3CC9EE" else "Base"
for i, (name, color) in enumerate(((base_name, accent), ("Iris", "#A496FF"), ("Rose", "#FF789A"))):
    swatch = ui.Button(
        name, key=name, bounds=Rect(594 + 92 * i, 439, 80, 38),
        theme=ui.NEON_BLUE.with_accent(color), text_align="center", font_size=15,
        accessible_name=f"{name} accent {color}",
    )
    swatch.on("click", lambda _, hex_color=color: change_color(hex_color))
    controls.add(swatch)
controls.add(sweep)
root.add(
    ribbon, lens, ui.Label("Silk studio", bounds=Rect(40, 21, 300, 58), font_size=38),
    show_lens, light, reduced, controls,
)
apply_theme()
update_lens()
ui.mount(window, root)
app.run()
