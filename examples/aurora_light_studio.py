"""Studio światła. Porównaj trzy ustawienia i otwórz własny wariant w Aurorze."""

from contextlib import ExitStack
from dataclasses import replace
from math import cos, sin, tau
from random import Random

from aurora_theme_editor import LIGHTS, PANEL, Aurora, fit_to_desktop, night_sky

import swirui as ui
from swirui.media import decode_image
from swirui.rendering import Color, Rect, WgpuRenderer
from swirui.widgets import Image, ImageFit

BOX = Rect(0, 0, 1, 1)
# Kolor poświaty, szkła, akcentu dziennego i cienia w ilustracji.
PALETY = (
    ("#FFB698", "#261D28", "#A53E35", "#C33272"),
    ("#66E9DF", "#0B2334", "#00716F", "#1966D4"),
    ("#C4A1FF", "#211939", "#6E3FC8", "#7834D7"),
)


def tlo():
    rng = Random(82)
    svg = [
        """<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="800">
    <defs><radialGradient id="night" cx="0.51" cy="0.13" r="0.93">
    <stop stop-color="#182340"/><stop offset=".55" stop-color="#0C1328"/>
    <stop offset="1" stop-color="#060919"/></radialGradient>
    <linearGradient id="dust"><stop stop-color="#FD866D"/><stop offset=".5" stop-color="#57DBFA"/>
    <stop offset="1" stop-color="#9858FF"/></linearGradient></defs>
    <rect width="1200" height="800" fill="url(#night)"/>"""
    ]
    for i in range(66):
        y = i * 3
        svg.append(
            f'<path d="M-20 {480 + y} C 380 {140 + 3 * y} 900 {880 - 2 * y} 1230 {330 + y}" '
            f'fill="none" stroke="url(#dust)" opacity="{0.08 * sin(i / 66 * tau / 2):.3f}"/>'
        )
    for _ in range(260):
        svg.append(
            f'<circle cx="{rng.randrange(1200)}" cy="{rng.randrange(800)}" '
            f'r="{rng.uniform(0.28, 1.15):.2f}" fill="white" '
            f'opacity="{rng.uniform(0.1, 0.55):.2f}"/>'
        )
    return decode_image(("".join(svg) + "</svg>").encode(), width=2400, height=1600)


def rzezba(n):
    """Rysuj kolejne przekroje wstęgi w układzie biegunowym."""
    light, _, _, deep = PALETY[n]
    parts = [
        f'''<svg xmlns="http://www.w3.org/2000/svg" width="360" height="220">
    <defs><linearGradient id="silk" x1="0" y1="0" x2="1" y2=".78">
    <stop stop-color="{deep}"/><stop offset=".32" stop-color="{light}"/>
    <stop offset=".48" stop-color="#FFFFFF"/><stop offset=".56" stop-color="{light}"/>
    <stop offset=".84" stop-color="{deep}"/><stop offset="1" stop-color="{light}"/>
    </linearGradient><radialGradient id="mist"><stop stop-color="{light}" stop-opacity=".2"/>
    <stop offset="1" stop-color="{light}" stop-opacity="0"/></radialGradient></defs>
    <ellipse cx="180" cy="110" rx="168" ry="110" fill="url(#mist)"/>'''
    ]
    curves = []
    for i in range(212):
        t = tau * i / 212
        fold = (n + 2) * t + n
        radius = 85 + (11 + 3 * n) * cos(fold)
        x = 180 + radius * cos(t)
        y = 110 + 0.63 * radius * sin(t) + 15 * sin(fold)
        angle = t * 360 / tau + 40 * cos(fold) - 24
        z = 0.5 + 0.5 * cos(fold - 1.4)
        curve = (
            f'<ellipse cx="{x:.2f}" cy="{y:.2f}" '
            f'rx="{20 + 17 * z:.2f}" ry="{12 + 15 * (1 - z):.2f}" '
            f'transform="rotate({angle:.2f} {x:.2f} {y:.2f})" stroke="url(#silk)" '
            f'stroke-width="1.15" stroke-opacity="{0.52 + 0.45 * z:.2f}" '
            f'fill="{deep}" fill-opacity=".18"/>'
        )
        curves.append((z, curve))
    parts.extend(line for _, line in sorted(curves))
    return decode_image(("".join(parts) + "</svg>").encode(), width=1080, height=660)


def image(app, key, art):
    art.register_frame(app.renderer, key)
    return Image(
        key, pixel_width=art.width, pixel_height=art.height, bounds=BOX, fit=ImageFit.CONTAIN
    )


class Karta:
    def __init__(self, app, number, name):
        self.app, self.number, self.name = app, number, name
        self.values = LIGHTS[name]
        self.surface = ui.ThemeSurface(bounds=BOX)
        self.index = ui.Label(
            f"0{number + 1}    /    {self.values['glow_radius']} px", bounds=BOX, font_size=14
        )
        self.art = image(app, name, rzezba(number))
        self.name_label = ui.Label(name, bounds=BOX, font_size=33, font_family="Segoe UI Semibold")
        self.caption = ui.Label("Poświata", bounds=BOX, font_size=15)
        self.level = ui.Label("", bounds=BOX, font_size=15)
        self.slider = ui.Slider(
            bounds=BOX,
            minimum=0,
            maximum=100,
            value=self.values["glow_opacity"],
            accessible_name=f"{name}, siła poświaty",
        )
        self.edit = ui.Button(
            "Edytuj w Aurorze",
            bounds=BOX,
            text_align="center",
            padding=4,
            accessible_name=f"Edytuj w Aurorze motyw {name}",
        )
        self.surface.add(
            self.index, self.art, self.name_label, self.caption, self.level, self.slider, self.edit
        )
        self.edit.on("click", lambda _: app.open_editor(self.package()))
        self.slider.on("changed", self.refresh)

    def package(self):
        night, face, day, _ = PALETY[1 if self.app.same.checked else self.number]
        themes = {}
        for key, source in (("dark", ui.FUTURE_DARK), ("light", ui.FUTURE_LIGHT)):
            dark = key == "dark"
            accent = night if dark else day
            rim = ("#9F7465", "#3E8C94", "#856AAF")[1 if self.app.same.checked else self.number]
            palette = replace(
                source.palette,
                surface=face if dark else "#F8F7FF",
                border=rim if dark else "#B4B5D8",
            )
            style = ui.SurfaceStyle(
                kind="glass" if dark else "acrylic",
                blur_radius=32 if dark else 24,
                grain_samples=64 if dark else 88,
                elevation=18 if dark else 14,
                glow_radius=self.values["glow_radius"],
                glow_opacity=self.slider.value / 100,
                border_width=self.values["border_width"],
                border_opacity=self.values["border_opacity"] / 100,
                tilt_x=10,
                tilt_y=-10,
                depth_layers=3,
                depth_spacing=5,
                tint_opacity=0.89 if dark else 0.95,
            )
            themes[key] = replace(
                source, palette=palette, control_radius=22, surface_style=style
            ).with_accent(accent)
        return ui.ThemePackage(self.name, themes, "light" if self.app.light.checked else "dark")

    def refresh(self, _=None):
        with ui.state_transaction():
            self.surface.theme = self.package().default
            self.level.text = f"{self.slider.value:.0f}%"
            self.art.resource_id = "Łuna" if self.app.same.checked else self.name

    def layout(self, x, y, width, h, room):
        pad = 14 + 12 * room
        self.surface.bounds = Rect(x, y, width, h)
        self.art.bounds = Rect(x + 7, y + 33 + 10 * room, width - 14, h - 208 - 78 * room)
        x += pad
        width -= 2 * pad
        self.index.bounds = Rect(x, y + pad - 2, width, 20)
        self.name_label.font_size = 24 + 10 * room
        self.name_label.bounds = Rect(x, y + h - 175 - 78 * room, width, 42 + 14 * room)
        top = y + h - 123 - 54 * room
        self.caption.bounds = Rect(x, top, width - 48, 22)
        self.level.bounds = Rect(x + width - 44, top, 50, 22)
        self.slider.bounds = Rect(x, top + 23 + 3 * room, width, 26 + 10 * room)
        self.edit.bounds = Rect(x, y + h - pad - 38 - 10 * room, width, 38 + 10 * room)


class Studio(ui.App):
    def __init__(self, *, platform_backend=None, renderer=None):
        super().__init__(
            "Studio światła", platform_backend=platform_backend, renderer=renderer or WgpuRenderer()
        )
        self.window = self.add_window(
            ui.Window(
                title="SwirUI · Studio światła",
                width=1110,
                height=706,
                min_width=650,
                min_height=380,
            )
        )
        self.artwork = None
        self.root = ui.Panel(bounds=BOX, theme=PANEL)
        self.back = image(self, "noc", tlo())
        self.back.fit = ImageFit.COVER
        self.title = ui.Label(
            "SwirUI    /    Studio światła",
            bounds=BOX,
            font_size=23,
            font_family="Segoe UI Semibold",
        )
        self.tip = "Porównaj efekty na jednej palecie lub dostosuj każdy motyw w Aurorze."
        self.note = ui.Label(
            self.tip,
            bounds=BOX,
            font_size=14,
            color=Color.from_hex("#BDCCE7"),
        )
        self.same = ui.Switch("Wspólny kolor", bounds=BOX, font_size=15)
        self.light = ui.Switch("Jasny wariant", bounds=BOX, font_size=15)
        self.preview = ui.Panel(bounds=BOX, background=Color(0, 0, 0, 0), clip_to_bounds=True)
        self.cards = [Karta(self, i, name) for i, name in enumerate(LIGHTS)]
        self.preview.add(*(c.surface for c in self.cards))
        self.root.add(self.back, self.title, self.same, self.light, self.preview, self.note)
        self.light.on("changed", self.refresh)
        self.same.on("changed", self.refresh)
        self.refresh()
        self.layout()
        self.window.on("resized", self.layout)
        self.detach_fit = self.window.on("shown", self.first_show)
        ui.mount(self.window, self.root)

    def refresh(self, _=None):
        with ui.state_transaction():
            for card in self.cards:
                card.refresh()

    def first_show(self, _):
        self.detach_fit()
        fit_to_desktop(self, self.window)

    def open_editor(self, package):
        editor = None
        try:
            if self.artwork is None:
                artwork = night_sky()
                artwork.register_frame(self.renderer, "aurora")
                self.artwork = artwork
            editor = Aurora(self, self.renderer, package, artwork=self.artwork)
            editor.animate()
            editor.lighting_button.emit("click")
            self.note.text = self.tip
            return editor
        except (OSError, ValueError, RuntimeError):
            if editor is not None:
                editor.window.close()
            self.note.text = "Nie udało się otworzyć edytora. Spróbuj ponownie."
            return None

    def layout(self, _=None):
        w, h = self.window.width, self.window.height
        room = min(1, (h - 380) / 300)
        width = min(340, w * 0.275)
        pad = min(64, w * 0.044)
        height = 276 + 194 * room
        y = (h - height) / 2 + 3
        spacing = min(440, (w - 2 * pad - width) / 2)
        with ui.state_transaction():
            self.root.bounds = self.back.bounds = Rect(0, 0, w, h)
            top = 43 + 18 * room
            footer = h - 32 - 14 * room
            self.preview.bounds = Rect(0, top, w, footer - top)
            self.title.font_size = 19 + 4 * room
            self.title.bounds = Rect(pad, 6 + 18 * room, w - 2 * pad - 348, 36)
            self.same.bounds = Rect(w - pad - 334, 6 + 18 * room, 164, 36)
            self.light.bounds = Rect(w - pad - 154, 6 + 18 * room, 156, 36)
            self.note.bounds = Rect(pad, footer, w - 2 * pad, 25)
            for i, card in enumerate(self.cards):
                card.layout((w - width) / 2 + (i - 1) * spacing, y, width, height, room)

    def show(self):
        with ExitStack() as cleanup:
            cleanup.callback(self.stop)
            clock = ui.AnimationController(self, self.window)
            cleanup.callback(clock.dispose)
            for card in self.cards:
                fx = ui.SurfaceInteraction(clock, card.surface, tilt_degrees=12)
                cleanup.callback(fx.dispose)
            return self.run()


if __name__ == "__main__":
    raise SystemExit(Studio().show())
