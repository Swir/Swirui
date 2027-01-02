"""Move a satin highlight and compare glass and acrylic over the same fold."""

import argparse
from dataclasses import replace

import swirui as ui
from swirui.core import Event
from swirui.rendering import Rect


class _SweepSlider(ui.Slider):
    def _finish_keyboard_adjustment(self, event: Event) -> None:
        # Only a key actually handled by Slider takes ownership of the sweep.
        # An intercepted key can also be default-prevented without adjusting it.
        super()._finish_keyboard_adjustment(event)
        stop_sweep(self)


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
position = _SweepSlider(
    key="highlight", bounds=Rect(62, 436, 474, 48), accessible_name="Highlight position",
    value=100 * ribbon.glint_position, step=.1,
    accessible_description=(
        "Arrow keys adjust the highlight by 0.1 percentage point; Page Up and Page Down "
        "by 1 percentage point; Home and End select the endpoints."
    ),
)
percent = ui.Label("27%", bounds=Rect(386, 395, 150, 34), font_size=22, text_align="right")
upper_edge = ui.Label("Upper edge", bounds=Rect(62, 493, 155, 30), font_size=16)
fold = ui.Label("Fold", bounds=Rect(416, 493, 120, 30), font_size=16, text_align="right")
blur = _SweepSlider(
    key="blur", bounds=Rect(122, 486, 192, 48), minimum=1, maximum=64, value=28,
    step=.1, accessible_name="Lens blur radius",
    accessible_description=(
        "Arrow keys adjust blur by 0.1 logical pixel; Page Up and Page Down "
        "by 1 logical pixel; Home and End select the minimum and maximum."
    ),
)
radius = ui.Label("", bounds=Rect(316, 494, 58, 32), text_align="right")
acrylic = ui.Switch("Acrylic", bounds=Rect(404, 489, 132, 42))
blur_label = ui.Label("Blur", bounds=Rect(62, 494, 60, 32))
LIGHT_SWEEP_HELP = "Press Space or Enter to move the highlight; press again to reverse."
BLUR_SWEEP_HELP = "Press Space or Enter to change blur; press again to reverse."
sweep = ui.Button(
    "Sweep light", bounds=Rect(594, 490, 264, 48), text_align="center",
    accessible_description=LIGHT_SWEEP_HELP,
)
blur_sweep = ui.Button(
    "Sweep blur", bounds=Rect(732, 490, 126, 48), text_align="center",
    accessible_description=BLUR_SWEEP_HELP,
)
color_code = ui.Label(
    "", bounds=Rect(710, 399, 148, 28), text_align="right", font_size=16,
    accessible_description="Current accent color",
)
accent = initial.palette.accent
base_name = "Ice" if accent == "#3CC9EE" else "Base"
active_swatch = base_name
swatches: list[ui.Button] = []
motions: dict[ui.Slider, ui.Tween] = {}


def dispose_motions(_event: Event | None = None) -> None:
    try:
        clock.dispose()
    finally:
        motions.clear()


def stop_sweep(slider: ui.Slider, *, finish: bool = False) -> None:
    motion = motions.pop(slider, None)
    if motion is not None:
        clock.cancel(motion)
        if finish:
            slider.value = motion.to_value


def sweep_slider(slider: ui.Slider, duration: float) -> None:
    # A second click reverses the destination, even before crossing the midpoint.
    # Ignore delayed activations after teardown and preserve manual pointer ownership.
    # During focus restoration the lens controls are still visible, but the
    # switch already reflects the requested hidden state.
    if (window.closed or clock.disposed or not slider.visible
            or (slider is blur and not show_lens.checked)
            or window.pointer_capture_component is slider):
        return
    motion = motions.get(slider)
    start = motion.to_value if motion else slider.value
    midpoint = (slider.minimum + slider.maximum) / 2
    target = slider.minimum if start >= midpoint else slider.maximum
    stop_sweep(slider)
    if reduced.checked or slider.value == target:
        slider.value = target
        return

    def sample(value: float) -> None:
        slider.value = value

    def done() -> None:
        # The final value can synchronously start another sweep via a listener.
        if motions.get(slider) is motion:
            motions.pop(slider, None)

    motion = ui.Tween(slider.value, target, duration, sample,
                      easing=ui.ease_in_out_cubic, on_complete=done)
    motions[slider] = motion
    clock.play(motion)


def layout_sweep() -> None:
    dx, dy = window.width - 920, window.height - 600
    sweep.bounds = Rect(594 + dx / 2, 490 + dy, 126 if show_lens.checked else 264, 48)


layout_in_progress = False


def layout_studio(_event: Event | None = None) -> None:
    global layout_in_progress
    # Invalidation listeners may resize the window synchronously. Finish one
    # pass at a time, then reconcile against the latest logical dimensions.
    if layout_in_progress:
        return
    layout_in_progress = True
    try:
        while True:
            width, height = window.width, window.height
            dx, dy = width - 920, height - 600
            with ui.state_transaction():
                root.bounds = Rect(0, 0, width, height)
                ribbon.bounds = Rect(40, 72, 840 + dx, 370 + dy)
                lens.bounds = Rect(345 + dx / 2, 104 + dy / 2, 230, 230)
                controls.bounds = Rect(32, 370 + dy, 856 + dx, 198)
                for widget, bounds in header_bounds.items():
                    widget.bounds = Rect(bounds.x + dx, bounds.y, bounds.width, bounds.height)
                for widget, bounds in control_bounds.items():
                    widget.bounds = Rect(
                        bounds.x + dx / 2, bounds.y + dy, bounds.width, bounds.height,
                    )
                layout_sweep()
            if (width, height) == (window.width, window.height):
                break
    finally:
        layout_in_progress = False


def toggle_lens(_event: Event | None = None) -> None:
    shown = show_lens.checked
    with ui.state_transaction():
        if not shown:
            stop_sweep(blur)
            if window.focused_component in (blur, acrylic, blur_sweep):
                window.focus_component(show_lens)
            # Focus listeners can synchronously reopen the lens. The nested
            # toggle has already applied the new state; do not overwrite it.
            if show_lens.checked:
                return
        for widgets, visible in (
            ((lens, blur_label, blur, radius, acrylic, blur_sweep), shown),
            ((upper_edge, fold), not shown),
        ):
            for widget in widgets:
                widget.visible = visible
                # Capture loss or invalidation can synchronously toggle the lens.
                # The nested update owns the remaining visibility and geometry.
                if show_lens.checked != shown:
                    return
        layout_sweep()
        # Focus/visibility listeners may redirect focus to another lens control
        # while it is still visible. Reconcile after all controls have settled,
        # without stealing focus from an unrelated control or a reopened lens.
        if not show_lens.checked and window.focused_component in (blur, acrylic, blur_sweep):
            window.focus_component(show_lens)


def update_lens(_event: Event | None = None) -> None:
    with ui.state_transaction():
        radius.text = f"{blur.value:g}"
        unit = "logical pixel" if blur.value == 1 else "logical pixels"
        blur.accessible_value_text = f"{blur.value:g} {unit}"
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
        # A synchronous theme observer may apply a newer accent or motion setting.
        # The nested update owns the lens; never restore the obsolete snapshot.
        if root.theme != theme:
            return
        lens.theme = replace(
            theme, control_radius=38, palette=replace(theme.palette, border="#B5D9FF"),
        )
        color_code.text = accent
        for button in swatches:
            # Keep each preview palette, but honor the shared motion preference.
            if button.theme is not None:
                button.theme = replace(button.theme, reduced_motion=reduced.checked)
            # Match ColorSwatch semantics without changing the button appearance.
            selected = button.key == active_swatch
            button.accessible_checked = selected
            button.accessible_description = (
                "Current accent. Press Space or Enter to apply." if selected
                else "Press Space or Enter to apply this accent."
            )
        # Report the actual keyboard action, including when animation is disabled.
        sweep.accessible_description = (
            "Press Space or Enter to instantly move the highlight to an endpoint."
            if reduced.checked else LIGHT_SWEEP_HELP
        )
        blur_sweep.accessible_description = (
            "Press Space or Enter to instantly set blur to an endpoint."
            if reduced.checked else BLUR_SWEEP_HELP
        )
        if reduced.checked:
            for slider in tuple(motions):
                # Finishing a sweep emits a synchronous value change. A listener
                # may resume motion and start another sweep before we return.
                if not reduced.checked:
                    break
                stop_sweep(slider, finish=True)


def change_color(color: str, swatch_key: str) -> None:
    global accent, active_swatch
    # A custom base can have the same RGB value as a named preset. Keep
    # exactly one selected control, even when applying it leaves the theme unchanged.
    accent = color
    active_swatch = swatch_key
    apply_theme()


def move_highlight(_event: Event | None = None) -> None:
    ribbon.glint_position = position.value / 100
    percent.text = f"{position.value:g}%"
    position.accessible_value_text = percent.text


def take_control(event: Event) -> None:
    # Grabbing the current thumb can leave the value unchanged.
    if isinstance(event.source, ui.Slider):
        stop_sweep(event.source)


light.on("changed", apply_theme)
reduced.on("changed", apply_theme)
show_lens.on("changed", toggle_lens)
for control in (position, blur):
    control.on("pointer_capture_gained", take_control)
blur.on("changed", update_lens)
acrylic.on("changed", update_lens)
position.on("changed", move_highlight)
sweep.on("click", lambda _: sweep_slider(position, 1.4))
blur_sweep.on("click", lambda _: sweep_slider(blur, 2.0))
controls.add(
    ui.Label("Highlight position", bounds=Rect(62, 395, 295, 34), font_size=22), percent,
    position, upper_edge, fold, blur_label, blur, radius, acrylic,
    ui.Label("Accent", bounds=Rect(594, 395, 110, 34), font_size=22), color_code,
)
for i, (name, color) in enumerate(((base_name, accent), ("Iris", "#A496FF"), ("Rose", "#FF789A"))):
    swatch = ui.Button(
        name, key=name, bounds=Rect(594 + 92 * i, 439, 80, 38),
        theme=ui.NEON_BLUE.with_accent(color), text_align="center", font_size=15,
        accessible_name=f"{name} accent {color}",
    )
    swatch.on("click", lambda _, hex_color=color, key=name: change_color(hex_color, key))
    swatches.append(swatch)
    controls.add(swatch)
controls.add(sweep, blur_sweep)
root.add(
    ribbon, lens, ui.Label("Silk studio", bounds=Rect(40, 21, 300, 58), font_size=38),
    show_lens, light, reduced, controls,
)
header_bounds = {widget: widget.bounds for widget in (show_lens, light, reduced)}
control_bounds = {widget: widget.bounds for widget in controls.children if widget is not sweep}
window.on("resized", layout_studio)
apply_theme()
toggle_lens()
update_lens()
move_highlight()
ui.mount(window, root)
# Subscribe only after the scene has been assembled successfully.
clock = ui.AnimationController(app, window)
window.on("closed", dispose_motions)

if __name__ == "__main__":
    try:
        app.run()
    finally:
        try:
            app.stop(app.exit_code)
        finally:
            dispose_motions()
