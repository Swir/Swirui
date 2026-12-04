"""Author and reuse a complete custom theme, including materials and depth."""

from dataclasses import replace

from swirui import (
    FUTURE_LIGHT,
    NEON_BLUE,
    App,
    Button,
    Column,
    CrossAxisAlignment,
    Input,
    Label,
    MainAxisAlignment,
    Panel,
    RadioButton,
    SurfaceStyle,
    Switch,
    Theme,
    ThemePackage,
    ThemeSurface,
    Window,
    mount,
    state_transaction,
)
from swirui.core import Event
from swirui.rendering import Rect, WgpuRenderer
from swirui.rendering.geometry import mix_linear_colors

OCEAN_LIGHT = replace(FUTURE_LIGHT, palette=replace(
    FUTURE_LIGHT.palette, canvas="#ECF5FA", surface="#F8FCFF", raised="#E1EDF5",
    text="#102E43", muted="#37576C", border="#95AFBE",
)).with_accent("#006788")


def make_package(base: Theme = NEON_BLUE) -> ThemePackage:
    glass = SurfaceStyle(kind="glass", tint_opacity=.66, blur_radius=28, elevation=14,
                         glow_radius=20, depth_layers=3, depth_spacing=12)
    ocean = replace(base, control_radius=20, surface_style=glass)
    acrylic = replace(glass, kind="acrylic", grain_samples=48)
    return ThemePackage(
        "Ocean Studio", {
            "glass": ocean,
            "acrylic": replace(ocean, surface_style=acrylic),
            "solid": replace(ocean, surface_style=replace(glass, kind="solid")),
        },
        "glass", description="A custom palette, material, glow and perspective backplates.",
    )


def build_window() -> Window:
    dark_package = make_package()
    light_package = make_package(OCEAN_LIGHT)
    window = Window(title="SwirUI — Custom Materials", width=960, height=640,
                    min_width=400, min_height=560)
    initial = Rect(0, 0, 1, 1)
    root = Panel(bounds=initial)
    ocean = Panel(bounds=initial, corner_radius=150)
    violet = Panel(bounds=initial, corner_radius=120)
    brand = Label("swir / custom materials", bounds=initial, font_size=19)
    title = Label("Give your ideas depth.", bounds=initial, font_size=40, min_font_size=28)
    footer = Label("", bounds=initial, font_size=18)
    heading = Label("", bounds=Rect(0, 0, 1, 38), font_size=28, min_font_size=21)
    surface = ThemeSurface(bounds=initial)
    form = Column(bounds=initial, cross_alignment=CrossAxisAlignment.STRETCH,
                  main_alignment=MainAxisAlignment.SPACE_BETWEEN)
    action = Button("Start creating", bounds=Rect(0, 0, 240, 40))
    dark_mode = Switch("Dark appearance", bounds=Rect(0, 0, 1, 34), checked=True)
    action.set_layout_constraints(max_width=240)
    form.add(
        heading,
        Label("A workspace with dimension.", bounds=Rect(0, 0, 1, 28), font_size=20),
        Input("Ocean Studio", bounds=Rect(0, 0, 1, 44), font_size=20),
        dark_mode,
        action,
    )
    surface.add(form)
    aside = ThemeSurface(bounds=initial,
                         style=SurfaceStyle(kind="acrylic", tint_opacity=.8, elevation=8))
    aside_title = Label("Made by you.", bounds=initial, font_size=28, min_font_size=18)
    aside_copy = Label("Your colors.\nYour materials.\nYour sense of depth.",
                       bounds=initial, font_size=19)
    aside.add(aside_title, aside_copy)
    picker = Panel(key="material-picker", bounds=initial, border_width=1, corner_radius=20,
                   accessible_name="Preview material")
    choices = {name: RadioButton(name.title(), bounds=initial, group="material")
               for name in dark_package.themes}
    picker.add(*choices.values())

    def update_preview(_event: Event) -> None:
        name = next((name for name, option in choices.items() if option.checked), None)
        if name is None:  # The outgoing radio clears before the new radio takes its place.
            return
        package = dark_package if dark_mode.checked else light_package
        theme = package.themes[name]
        canvas = theme.surface_color("canvas")
        accent = theme.surface_color("accent")
        dusk = mix_linear_colors(accent, theme.surface_color("error"), .68)
        with state_transaction():
            root.theme = theme
            root.background = canvas
            ocean.background = mix_linear_colors(canvas, accent, .35)
            violet.background = mix_linear_colors(canvas, dusk, .32)
            heading.text = f"{name.title()} / your own signature"

    for control in (*choices.values(), dark_mode):
        control.on("changed", update_preview)
    root.add(ocean, violet, brand, title, picker, surface, aside, footer)

    def resize(*_args: object) -> None:
        width, height = window.width, window.height
        stacked = width < 800
        tight = stacked or height < 680
        content = min(996, width - 2 * max(20, width * .045))
        left = (width - content) / 2
        top = 148 if tight else 226
        footer_top = height - (44 if tight else 60)
        # Leave room for the projected backplates beyond the card bounds.
        preview_width = content - 18 if stacked else (content - 48) * .61
        preview_height = min(380, footer_top - top - (136 if stacked else 60))
        inset = 16 if tight else 28
        with state_transaction():
            root.bounds = Rect(0, 0, width, height)
            brand.bounds = Rect(left, 12 if tight else 24, content, 30)
            title.bounds = Rect(left, 42 if tight else 72, content, 48 if tight else 62)
            title.font_size = 32 if stacked else 40
            picker.bounds = Rect(left, 94 if tight else 148, min(content, 420), 40 if tight else 46)
            choice_width = (picker.bounds.width - 24) / len(choices)
            for index, option in enumerate(choices.values()):
                option.bounds = Rect(left + 12 + index * choice_width, picker.bounds.y,
                                     choice_width, picker.bounds.height)
            surface.bounds = Rect(left, top, preview_width, preview_height)
            form.bounds = Rect(left + inset, top + inset, preview_width - 2 * inset,
                               preview_height - 2 * inset)
            ocean.bounds = Rect(left + 10, top + 18, preview_height * .8, preview_height * .8)

            if stacked:
                side = Rect(left, surface.bounds.bottom + 48, content, 76)
                aside_title.bounds = Rect(side.x + 16, side.y + 21, content * .40, 36)
                body_x = side.x + 24 + content * .40
                aside_copy.bounds = Rect(body_x, side.y + 8, side.right - body_x - 12, 64)
            else:
                side_x = surface.bounds.right + 48
                side_height = min(270, preview_height - 40)
                side = Rect(side_x, top + (preview_height - side_height) / 2,
                            left + content - side_x, side_height)
                aside_title.bounds = Rect(side.x + 24, side.y + 26, side.width - 48, 42)
                aside_copy.bounds = Rect(side.x + 24, side.y + 88, side.width - 48, 92)
            aside.bounds = side
            aside_copy.font_size = 15 if stacked else 19
            diameter = min(side.height, side.width) * .86
            violet.bounds = Rect(side.right - diameter, side.y, diameter, diameter)
            narrow_footer = content < 540
            footer.text = ("One theme. Your palette, glass, glow\nand layered perspective."
                           if narrow_footer else
                           "One theme. Your palette, glass, glow and layered perspective.")
            footer.font_size = 15 if tight else 18
            footer.bounds = Rect(left, footer_top, content, 40)

    choices[dark_package.default_theme].checked = True
    resize()
    window.on("resized", resize)
    mount(window, root)
    return window


def main() -> int:
    app = App("SwirUI Custom Materials", renderer=WgpuRenderer())
    app.add_window(build_window())
    return app.run()


if __name__ == "__main__":
    raise SystemExit(main())
