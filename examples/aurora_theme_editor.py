"""Aurora. Edytor motywów zbudowany w SwirUI dla Windows x64."""

import re
from contextlib import ExitStack
from dataclasses import replace
from math import sin
from random import Random

from swirui import (
    FUTURE_DARK,
    FUTURE_LIGHT,
    AnimationController,
    App,
    Button,
    ButtonVariant,
    Input,
    Label,
    Panel,
    Slider,
    SurfaceInteraction,
    SurfaceStyle,
    Switch,
    Theme,
    ThemePackage,
    ThemeSurface,
    Window,
    mount,
    state_transaction,
)
from swirui.media import decode_image
from swirui.rendering import Color, Rect, WgpuRenderer
from swirui.widgets import Image, ImageFit

ACCENTS = {
    "Mięta": "#72E7CA",
    "Błękit": "#74B8FF",
    "Irys": "#B3A0FF",
    "Róża": "#FFA5CF",
    "Morela": "#FFB089",
    "Cytryna": "#FAE387",
}
MATERIALS = {"glass": "Szkło", "acrylic": "Akryl", "solid": "Mat"}
EMPTY = Rect(0, 0, 1, 1)
PANEL = replace(FUTURE_DARK, control_radius=11).with_accent(ACCENTS["Mięta"])


def night_sky():
    """Narysuj krajobraz raz, a przy zmianie wymiarów dopasuj gotową teksturę."""
    rng = Random(37)
    lines = [
        """<svg xmlns="http://www.w3.org/2000/svg" width="900" height="800">
    <defs>
      <linearGradient id="sky" x1="0" x2="0.28" y1="0" y2="1">
        <stop stop-color="#080f28"/><stop offset=".42" stop-color="#1b3356"/>
        <stop offset=".68" stop-color="#8377bd"/><stop offset="1" stop-color="#ff8a7d"/>
      </linearGradient>
      <linearGradient id="light" x1="0" x2="0" y1="0" y2="1">
        <stop stop-color="#7791ff" stop-opacity="0"/>
        <stop offset=".49" stop-color="#698aff" stop-opacity=".14"/>
        <stop offset=".83" stop-color="#33d2ce" stop-opacity=".4"/>
        <stop offset=".98" stop-color="#78ffcd" stop-opacity=".65"/>
        <stop offset="1" stop-color="#aeffe9" stop-opacity="0"/>
      </linearGradient>
      <radialGradient id="haze">
        <stop stop-color="#74e8d4" stop-opacity=".42"/>
        <stop offset="1" stop-color="#3aaaf1" stop-opacity="0"/>
      </radialGradient>
    </defs>
    <rect width="900" height="800" fill="url(#sky)"/>
    <ellipse cx="680" cy="220" rx="525" ry="330" fill="url(#haze)"/>"""
    ]
    for _ in range(340):
        x, y = rng.randrange(900), rng.randrange(515)
        size = rng.choice((0.48, 0.65, 0.8, 1.2, 1.4))
        lines.append(
            f'<circle cx="{x}" cy="{y}" r="{size}" fill="#fff" '
            f'opacity="{rng.uniform(0.2, 0.95):.2f}"/>'
        )
    for x in range(-80, 930, 2):
        y = 303 + 112 * sin(x / 158 + 0.9) + 39 * sin(x / 78 + 0.45)
        intensity = 0.48 + 0.15 * sin(x / 30) + 0.13 * sin(x / 63) + rng.random() * 0.24
        height = 246 + 48 * sin(x / 120) + rng.random() * 30
        lines.append(
            f'<path d="M{x} {y:.2f} l-62 {-height:.1f} h4 l62 {height:.1f}Z" '
            f'fill="url(#light)" opacity="{intensity:.2f}"/>'
        )
    for j, color in enumerate(("#464675", "#302d58", "#1f2547", "#131c37", "#0b1127")):
        points = []
        rough = 0.0
        for x in range(0, 902, 3):
            rough = 0.89 * rough + rng.uniform(-4, 4)
            y = (
                550
                + 47 * j
                + 52 * sin(x / 145 + j * 1.7)
                + 18 * sin(x / 42 + j)
                + 5 * sin(x / 13)
                + rough
            )
            points.append(f"{x},{y:.1f}")
        lines.append(f'<polygon points="0,800 {" ".join(points)} 900,800" fill="{color}"/>')
    lines.append("</svg>")
    return decode_image("".join(lines).encode(), width=1800, height=1600)


def label(text, size, *, muted=False, bold=False, white=False):
    return Label(
        text,
        bounds=EMPTY,
        font_size=size,
        font_family="Segoe UI Semibold" if bold else "Segoe UI",
        color=Color(1, 1, 1) if white else PANEL.text_color("muted") if muted else None,
    )


class Aurora:
    def __init__(self, app, renderer):
        self.window = app.add_window(
            Window(
                title="Aurora · SwirUI",
                width=1110,
                height=706,
                min_width=850,
                min_height=610,
            )
        )
        art = night_sky()
        art.register_frame(renderer, "aurora")
        self.sky = Image(
            "aurora",
            pixel_width=art.width,
            pixel_height=art.height,
            bounds=EMPTY,
            fit=ImageFit.COVER,
            accessible_name="Zorza nad górami",
        )
        self.root = Panel(bounds=EMPTY, theme=PANEL, background=PANEL.surface_color("canvas"))
        self.brand = label("SwirUI    /    Aurora", 21, bold=True, white=True)
        self.card = ThemeSurface(bounds=EMPTY)
        self.heading = label("Twój motyw", 32, bold=True)
        self.caption = label("Nazwa motywu", 15)
        self.name = Input(
            "Zorza polarna",
            bounds=EMPTY,
            font_size=17,
            accessible_name="Nazwa motywu",
            max_length=120,
        )
        self.motion = Switch("Animacje", checked=True, bounds=EMPTY)
        self.save = Button(
            "Zapisz motyw…", bounds=EMPTY, text_align="center", font_family="Segoe UI Semibold"
        )
        self.status = label("", 14, white=True)
        self.card.add(self.heading, self.caption, self.name, self.motion, self.save)
        self.root.add(self.sky, self.brand, self.card, self.status)
        self.title = label("Wygląd", 28, bold=True)
        self.reset = Button(
            "Przywróć",
            variant=ButtonVariant.SECONDARY,
            bounds=EMPTY,
            font_size=14,
            text_align="center",
        )
        self.accent_title = label("Akcent", 16, bold=True)
        self.hex_input = Input(
            ACCENTS["Mięta"],
            bounds=EMPTY,
            font_size=14,
            padding=9,
            font_family="Consolas",
            accessible_name="Kolor akcentu HEX",
        )
        self.material_title = label("Materiał", 16, bold=True)
        self.swatches = {}
        self.kinds = {}
        self.root.add(self.title, self.reset, self.accent_title, self.hex_input)
        for name, accent in ACCENTS.items():
            palette = PANEL.with_accent(accent)
            color = palette.surface_color("accent")
            button = Button(
                "",
                key=name,
                bounds=EMPTY,
                corner_radius=20,
                background=color,
                hover_background=palette.surface_color("accent_hover"),
                focused_background=color,
                pressed_background=palette.surface_color("accent_pressed"),
                foreground=palette.text_color("on_accent"),
                text_align="center",
                font_size=17,
                padding=1,
                accessible_name=name,
            )
            button.on("click", lambda _, color=accent: self.change(accent=color))
            self.swatches[accent] = button
            self.root.add(button)
        self.root.add(self.material_title)
        for kind, text in MATERIALS.items():
            button = Button(text, bounds=EMPTY, text_align="center", font_size=15, padding=5)
            button.on("click", lambda _, value=kind: self.change(kind=value))
            self.kinds[kind] = button
            self.root.add(button)
        self.sliders = []
        for title, initial, low, high in (
            ("Zaokrąglenie", 18, 0, 24),
            ("Głębia", 3, 0, 6),
            ("Krycie", 76, 50, 100),
        ):
            title_label = label(title, 16, bold=True)
            value_label = label("", 15, muted=True)
            slider = Slider(
                bounds=EMPTY, minimum=low, maximum=high, value=initial, accessible_name=title
            )
            self.sliders.append((title_label, value_label, slider, initial))
            self.root.add(title_label, value_label, slider)
            slider.on("changed", self.change)
        self.light = Switch("Jasny wariant", bounds=EMPTY)
        self.root.add(self.light)
        self.light.on("changed", self.change)
        self.motion.on("changed", self.change)
        self.reset.on("click", self.restore)
        self.save.on("click", self.export)
        self.name.on("submitted", self.export)
        self.name.on("changed", self.edit_name)
        self.hex_input.on("changed", self.edit_accent)
        self.accent = ACCENTS["Mięta"]
        self._cached_accent: str | None = None
        self._accent_bases: dict[Theme, Theme] = {}
        self.material = "glass"
        self.tint = self.sliders[2][2]
        self.translucent_tint = self.tint.value
        self.change()
        self.layout()
        self.window.on("resized", self.layout)
        mount(self.window, self.root)

    def _accent_base(self, base: Theme) -> Theme:
        # Material and motion edits do not change the generated contrast roles.
        # Keep only the current accent, including its light and dark variants.
        if self._cached_accent != self.accent:
            self._accent_bases.clear()
            self._cached_accent = self.accent
        if base not in self._accent_bases:
            self._accent_bases[base] = base.with_accent(self.accent)
        return self._accent_bases[base]

    def theme(self, light):
        radius, depth, tint = (s.value for _, _, s, _ in self.sliders)
        style = SurfaceStyle(
            kind=self.material,
            tint_opacity=tint / 100,
            depth_layers=int(depth),
            depth_spacing=9,
            tilt_x=12,
            tilt_y=-14,
            blur_radius=26,
            elevation=12,
            glow_radius=18,
            glow_opacity=0.1,
            grain_samples=64,
        )
        base = FUTURE_LIGHT if light else FUTURE_DARK
        return replace(
            self._accent_base(base),
            surface_style=style,
            control_radius=radius,
            reduced_motion=not self.motion.checked,
        )

    def edit_name(self, _event):
        if self.valid_accent():
            self.status.text = ""

    def edit_accent(self, _event):
        if not self.valid_accent():
            self.status.text = "Wpisz sześć cyfr HEX, np. #72E7CA."
            return
        color = "#" + self.hex_input.value.strip().lstrip("#").upper()
        self.status.text = ""
        if color != self.accent:
            self.accent = color
            self.change()

    def valid_accent(self):
        return re.fullmatch(r"#?[0-9a-fA-F]{6}", self.hex_input.value.strip()) is not None

    def change(self, _event=None, *, accent=None, kind=None):
        if accent is not None:
            self.accent = accent
        with state_transaction():
            if kind is not None and kind != self.material:
                if kind == "solid":
                    self.translucent_tint = self.tint.value
                    self.tint.value = 100
                elif self.material == "solid":
                    self.tint.value = self.translucent_tint
                self.material = kind
                self.tint.enabled = kind != "solid"
            if accent is not None:
                self.hex_input.value = accent
            if self.valid_accent():
                self.status.text = ""
            self.root.theme = self._accent_base(PANEL)
            self.card.theme = self.theme(self.light.checked)
            for color, button in self.swatches.items():
                button.text = "✓" if color == self.accent else ""
            for material, button in self.kinds.items():
                button.variant = (
                    ButtonVariant.PRIMARY if material == self.material else ButtonVariant.SECONDARY
                )
            for (_, value, slider, _), unit in zip(self.sliders, (" px", "", "%"), strict=True):
                value.text = f"{slider.value:.0f}{unit}"

    def restore(self, _event):
        with state_transaction():
            self.change(accent=ACCENTS["Mięta"], kind="glass")
            for _, _, slider, initial in self.sliders:
                slider.value = initial
            self.light.checked = False
            self.motion.checked = True
            self.change()

    def package(self):
        return ThemePackage(
            self.name.value.strip(),
            {"dark": self.theme(False), "light": self.theme(True)},
            "light" if self.light.checked else "dark",
        )

    def export(self, _event):
        if not self.valid_accent():
            self.window.focus_component(self.hex_input)
            self.status.text = "Wpisz sześć cyfr HEX, np. #72E7CA."
            return
        try:
            package = self.package()
        except ValueError:
            self.window.focus_component(self.name)
            self.status.text = "Wpisz nazwę motywu."
            return
        try:
            path = self.window.choose_save_file("aurora.json", title="Zapisz motyw SwirUI")
            if path:
                package.save(path)
                self.status.text = "Zapisano oba warianty motywu."
            else:
                self.status.text = ""
        except (NotImplementedError, OSError):
            self.status.text = "Nie udało się zapisać pliku. Wybierz inną lokalizację."

    def layout(self, _event=None):
        w, h = self.window.width, self.window.height
        side = min(390, max(338, w * 0.342))
        left = w - side
        x, width = left + 32, side - 64
        card_width = min(440, left - 100)
        cx, cy = (left - card_width) / 2 - 6, (h - 322) / 2
        inner = card_width - 64
        gap = min(106, (h - 130) / 5.4)
        top = max(0, (h - 706) / 2)
        with state_transaction():
            self.root.bounds = Rect(0, 0, w, h)
            self.sky.bounds = Rect(0, 0, left, h)
            self.brand.bounds = Rect(36, 27, left - 72, 34)
            self.card.bounds = Rect(cx, cy, card_width, 318)
            self.heading.bounds = Rect(cx + 32, cy + 27, inner, 48)
            self.caption.bounds = Rect(cx + 32, cy + 92, inner, 25)
            self.name.bounds = Rect(cx + 32, cy + 124, inner, 48)
            self.motion.bounds = Rect(cx + 32, cy + 187, inner, 36)
            self.save.bounds = Rect(cx + 32, cy + 240, inner, 48)
            self.status.bounds = Rect(36, h - 56, left - 72, 30)
            self.title.bounds = Rect(x, top + 32, width - 110, 42)
            self.reset.bounds = Rect(x + width - 102, top + 34, 102, 36)
            y = top + 103
            self.accent_title.bounds = Rect(x, y, width - 100, 26)
            self.hex_input.bounds = Rect(x + width - 98, y - 6, 98, 32)
            for i, button in enumerate(self.swatches.values()):
                button.bounds = Rect(x + (width - 36) * i / 5, y + 36, 36, 36)
            y += gap
            self.material_title.bounds = Rect(x, y, width, 28)
            for i, button in enumerate(self.kinds.values()):
                button.bounds = Rect(x + (width + 8) * i / 3, y + 34, (width - 16) / 3, 40)
            for title, value, slider, _ in self.sliders:
                y += gap
                title.bounds = Rect(x, y, width - 75, 27)
                value.bounds = Rect(x + width - 50, y, 56, 27)
                slider.bounds = Rect(x, y + 30, width, 36)
            self.light.bounds = Rect(x, y + gap - 3, width, 38)


def main():
    renderer = WgpuRenderer()
    app = App("Aurora", renderer=renderer)
    with ExitStack() as resources:
        resources.callback(app.stop)
        editor = Aurora(app, renderer)
        clock = AnimationController(app, editor.window)
        resources.callback(clock.dispose)
        feedback = SurfaceInteraction(clock, editor.card, tilt_degrees=12)
        resources.callback(feedback.dispose)
        return app.run()


if __name__ == "__main__":
    raise SystemExit(main())
