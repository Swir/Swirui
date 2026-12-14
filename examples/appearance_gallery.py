"""Live application appearance choices with read-only Windows synchronization."""

from contextlib import ExitStack
from dataclasses import replace

from swirui import (
    FUTURE_DARK,
    FUTURE_LIGHT,
    AnimationController,
    App,
    Button,
    ButtonVariant,
    Card,
    Input,
    Label,
    Panel,
    SilkRibbon,
    SurfaceStyle,
    Switch,
    ThemeController,
    ThemeMode,
    ThemeSurface,
    Window,
    mount,
    state_transaction,
)
from swirui.core import Event
from swirui.rendering import Rect, WgpuRenderer


def main() -> int:
    root = Panel(bounds=Rect(0, 0, 1000, 700))
    window = Window(title="SwirUI — Appearance", width=1000, height=700,
                    min_width=1000, min_height=700)
    app = App("SwirUI Appearance", renderer=WgpuRenderer())
    app.add_window(window)
    with ExitStack() as cleanup:
        cleanup.callback(lambda: app.stop(app.exit_code))
        animations = AnimationController(app, window)
        cleanup.callback(animations.dispose)
        choices = {
            mode: Button(label, bounds=Rect(40 + index * 200, 188, 180, 48),
                         variant=ButtonVariant.SECONDARY)
            for index, (mode, label) in enumerate([
                (ThemeMode.SYSTEM, "Use system"),
                (ThemeMode.LIGHT, "Light"),
                (ThemeMode.DARK, "Dark"),
            ])
        }
        status = Label("", bounds=Rect(40, 252, 900, 28), font_size=16)
        draft = Input("Aurora workspace", bounds=Rect(64, 388, 512, 48), font_size=19)
        ribbon = SilkRibbon(bounds=Rect(24, 194, 934, 354))
        preview = ThemeSurface(bounds=Rect(40, 320, 560, 290))
        preview.add(
            Label("Your workspace", bounds=Rect(64, 340, 512, 36), font_size=24), draft,
            Switch("Keep notifications on", bounds=Rect(64, 462, 430, 44), checked=True,
                   animations=animations),
            Button("Create something", bounds=Rect(64, 534, 220, 48)),
        )
        pinned = Card(bounds=Rect(632, 320, 328, 290), theme=FUTURE_DARK, show_shadow=False)
        pinned.add(
            Label("A space of its own", bounds=Rect(656, 344, 280, 40), font_size=23),
            Label("This panel keeps its dark theme.", bounds=Rect(656, 400, 280, 60), font_size=16),
            Label("Your app can mix local styles\nwith a shared appearance.",
                  bounds=Rect(656, 466, 280, 70), font_size=16),
        )
        root.add(
            ribbon,
            Label("swir / appearance", bounds=Rect(40, 30, 800, 36), font_size=20),
            Label("Make yourself at home.", bounds=Rect(40, 90, 900, 64), font_size=40),
            *choices.values(), status, preview, pinned,
            Label("Edit your workspace name. Switch looks. Your draft stays with you.",
                  bounds=Rect(40, 652, 920, 32), font_size=16),
        )
        mount(window, root)
        glass = SurfaceStyle(kind="glass", blur_radius=12, tint_opacity=.82, elevation=6,
                             glow_radius=8, depth_layers=4, depth_spacing=3, tilt_x=-8, tilt_y=6)
        dark = replace(FUTURE_DARK.with_accent("#85DECB"), surface_style=glass)
        light = replace(FUTURE_LIGHT, surface_style=replace(
            glass, blur_radius=26, tint_opacity=.76, elevation=14, glow_radius=20,
            depth_spacing=8, tilt_x=26, tilt_y=-28,
        ))
        controller = ThemeController(window, animations=animations, dark=dark, light=light)
        cleanup.callback(controller.close)

        def update_labels(event: Event | None = None) -> None:
            with state_transaction():
                for mode, button in choices.items():
                    button.variant = (ButtonVariant.PRIMARY if mode is controller.mode
                                      else ButtonVariant.SECONDARY)
                detected = controller.system_scheme
                if controller.mode is ThemeMode.SYSTEM:
                    status.text = (
                        f"Following Windows · {controller.effective_scheme.value.title()}"
                        if detected is not None else
                        f"System appearance unavailable · {controller.fallback.value.title()}"
                    )
                else:
                    status.text = f"Your choice · {controller.effective_scheme.value.title()}"

        for mode, button in choices.items():
            button.on("click", lambda _, mode=mode: setattr(controller, "mode", mode))
        controller.on("changed", update_labels)
        update_labels()
        window.focus_component(draft)
        return app.run()


if __name__ == "__main__":
    raise SystemExit(main())
