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
    Component,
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


def fit_to_desktop(app, window):
    """Dopasuj rozmiar roboczy przed utworzeniem okna systemowego."""
    displays = app.platform_backend.displays()
    if not displays:
        return
    display = next((item for item in displays if item.primary), displays[0])
    window.resize(
        min(window.width, int(display.effective_work_width / display.scale) - 32),
        min(window.height, int(display.effective_work_height / display.scale) - 56),
    )


class Aurora:
    def __init__(self, app, renderer):
        self.window = app.add_window(
            Window(
                title="Aurora · SwirUI",
                width=1110,
                height=706,
                min_width=650,
                min_height=380,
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
        # Przy dużym nachyleniu warstwy i poświata mogą wychodzić poza kartę.
        self.preview = Panel(bounds=EMPTY, clip_to_bounds=True)
        self.preview.add(self.sky, self.card, self.brand, self.status)
        self.root.add(self.preview)
        self.basics = Component("appearance")
        self.effects = Component("effects")
        self.appearance_button = Button("Wygląd", bounds=EMPTY, text_align="center")
        self.effects_button = Button("Efekty 3D", bounds=EMPTY, text_align="center")
        self.appearance_button.on("click", lambda _: self.show_effects(False))
        self.effects_button.on("click", lambda _: self.show_effects(True))
        self.root.add(self.appearance_button, self.effects_button, self.basics, self.effects)
        self.show_effects(False)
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
        self.basics.add(self.accent_title, self.hex_input)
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
            self.basics.add(button)
        self.basics.add(self.material_title)
        for kind, text in MATERIALS.items():
            button = Button(text, bounds=EMPTY, text_align="center", font_size=15, padding=5)
            button.on("click", lambda _, value=kind: self.change(kind=value))
            self.kinds[kind] = button
            self.basics.add(button)
        self.sliders = [
            self.setting(self.basics, "Zaokrąglenie", 18, 0, 24, " px"),
            self.setting(self.basics, "Głębia", 3, 0, 6),
            self.setting(self.basics, "Krycie", 76, 50, 100, "%"),
        ]
        self.effect_rows = {
            "tilt_x": self.setting(self.effects, "Nachylenie X", 12, -35, 35, "°"),
            "tilt_y": self.setting(self.effects, "Nachylenie Y", -14, -35, 35, "°"),
            "depth_spacing": self.setting(self.effects, "Odstęp warstw", 9, 1, 14, " px"),
            "elevation": self.setting(self.effects, "Wysokość cienia", 12, 0, 48, " px"),
            "glow_radius": self.setting(self.effects, "Poświata", 18, 0, 64, " px"),
            "blur_radius": self.setting(self.effects, "Rozmycie tła", 26, 1, 64, " px"),
        }
        self.light = Switch("Jasny wariant", bounds=EMPTY)
        self.root.add(self.light, self.reset)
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
        self.change(accent=ACCENTS["Mięta"])
        self.layout()
        self.window.on("resized", self.layout)
        if app.running:
            fit_to_desktop(app, self.window)
        else:
            detach = app.on("started", lambda _: fit_to_desktop(app, self.window))
            self.window.on("closed", lambda _: detach())
        mount(self.window, self.root)

    def show_effects(self, show):
        hidden = self.basics if show else self.effects
        active_button = self.effects_button if show else self.appearance_button
        with state_transaction():
            if any(item is self.window.focused_component for item in hidden.walk()):
                self.window.focus_component(active_button)
            self.basics.visible = not show
            self.effects.visible = show
            for button, selected in (
                (self.appearance_button, not show),
                (self.effects_button, show),
            ):
                button.variant = ButtonVariant.PRIMARY if selected else ButtonVariant.SECONDARY
                button.accessible_description = "Wybrano" if selected else "Nie wybrano"

    def setting(self, parent, title, initial, low, high, unit=""):
        title_label = label(title, 16, bold=True)
        value_label = label(f"{initial}{unit}", 15, muted=True)
        slider = Slider(
            bounds=EMPTY, minimum=low, maximum=high, value=initial, accessible_name=title
        )

        def update(_event):
            value_label.text = f"{slider.value:.0f}{unit}"
            self.change()

        parent.add(title_label, value_label, slider)
        slider.on("changed", update)
        return title_label, value_label, slider, initial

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
        effects = {key: row[2].value for key, row in self.effect_rows.items()}
        style = SurfaceStyle(
            kind=self.material,
            tint_opacity=tint / 100,
            depth_layers=int(depth),
            glow_opacity=effects["glow_radius"] / 180,
            grain_samples=64,
            **effects,
        )
        return replace(
            self._accent_base(FUTURE_LIGHT if light else FUTURE_DARK),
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
            self.change(accent=color, sync_field=False)

    def valid_accent(self):
        return re.fullmatch(r"#?[0-9a-fA-F]{6}", self.hex_input.value.strip()) is not None

    def change(self, _event=None, *, accent=None, kind=None, sync_field=True):
        with state_transaction():
            if kind is not None and kind != self.material:
                if kind == "solid":
                    self.translucent_tint = self.tint.value
                    self.tint.value = 100
                elif self.material == "solid":
                    self.tint.value = self.translucent_tint
                self.material = kind
                self.tint.enabled = kind != "solid"
                self.effect_rows["blur_radius"][2].enabled = kind != "solid"
            if accent is not None:
                self.accent = accent
                self.root.theme = self._accent_base(PANEL)
                for color, button in self.swatches.items():
                    selected = color == self.accent
                    button.text = "✓" if selected else ""
                    button.accessible_description = "Wybrano" if selected else "Nie wybrano"
                if sync_field:
                    self.hex_input.value = accent
            if self.valid_accent():
                self.status.text = ""
            for key in ("tilt_x", "tilt_y", "depth_spacing"):
                self.effect_rows[key][2].enabled = self.sliders[1][2].value > 0
            self.card.theme = self.theme(self.light.checked)
            for material, button in self.kinds.items():
                selected = material == self.material
                button.variant = ButtonVariant.PRIMARY if selected else ButtonVariant.SECONDARY
                button.accessible_description = "Wybrano" if selected else "Nie wybrano"

    def restore(self, _event):
        with state_transaction():
            self.change(accent=ACCENTS["Mięta"], kind="glass")
            for _, _, slider, initial in (*self.sliders, *self.effect_rows.values()):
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
            self.show_effects(False)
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
            self.status.text = "Błąd zapisu. Wybierz inny folder."

    def layout(self, _event=None):
        w, h = self.window.width, self.window.height
        side = min(390, max(298, min(338, w * 0.43), w * 0.342))
        left = w - side
        pad = min(32, (side - 264) / 2)
        x, width = left + pad, side - 2 * pad
        # Skróć odstępy na ekranach o dużej skali, zachowując rozmiar uchwytów.
        room = min(1, max(0, (h - 380) / 230))
        inset = min(32, max(18, (left - 278) * 0.2))
        card_width = min(440, left - 3 * inset)
        card_height = 240 + 78 * room
        cx, cy = (left - card_width) / 2 - 5, (h - card_height) / 2 - 3
        inner = card_width - 2 * inset
        top = max(0, (h - 706) / 2)
        start = top + 59 + 44 * room
        bottom = min(h - 44 - 24 * room, top + 630)
        row_height = 21 + 6 * room
        track_height = 22 + 14 * room
        with state_transaction():
            self.root.bounds = Rect(0, 0, w, h)
            self.preview.bounds = self.sky.bounds = Rect(0, 0, left, h)
            self.brand.bounds = Rect(inset, 12 + 15 * room, left - 2 * inset, 34)
            self.card.bounds = Rect(cx, cy, card_width, card_height)
            self.heading.font_size = 25 + 7 * room
            self.heading.bounds = Rect(cx + inset, cy + 15 + 12 * room, inner, 36 + 12 * room)
            self.caption.bounds = Rect(cx + inset, cy + 57 + 35 * room, inner, 25)
            self.name.bounds = Rect(cx + inset, cy + 86 + 38 * room, inner, 38 + 10 * room)
            self.motion.bounds = Rect(cx + inset, cy + 134 + 53 * room, inner, 36)
            self.save.bounds = Rect(cx + inset, cy + 181 + 59 * room, inner, 39 + 9 * room)
            self.status.bounds = Rect(inset, h - 37 - 19 * room, left - 2 * inset, 30)
            half = (width - 8) / 2
            tab_y = top + 10 + 20 * room
            self.appearance_button.bounds = Rect(x, tab_y, half, 34 + 10 * room)
            self.effects_button.bounds = Rect(x + half + 8, tab_y, half, 34 + 10 * room)
            y = start
            gap = (bottom - start) / 5
            self.accent_title.bounds = Rect(x, y, width - 100, row_height)
            self.hex_input.bounds = Rect(x + width - 98, y - 5, 98, 26 + 6 * room)
            diameter = 26 + 10 * room
            for i, button in enumerate(self.swatches.values()):
                button.bounds = Rect(
                    x + (width - diameter) * i / 5, y + diameter, diameter, diameter
                )
            y += gap
            self.material_title.bounds = Rect(x, y, width, row_height)
            for i, button in enumerate(self.kinds.values()):
                button.bounds = Rect(
                    x + (width + 8) * i / 3, y + 23 + 11 * room, (width - 16) / 3, 28 + 12 * room
                )
            for title, value, slider, _ in self.sliders:
                y += gap
                title.bounds = Rect(x, y, width - 75, row_height)
                value.bounds = Rect(x + width - 50, y, 56, row_height)
                slider.bounds = Rect(x, y + row_height + 2, width, track_height)
            for i, (title, value, slider, _) in enumerate(self.effect_rows.values()):
                row_y = start + i * (bottom - start) / len(self.effect_rows)
                title.bounds = Rect(x, row_y, width - 70, row_height)
                value.bounds = Rect(x + width - 52, row_y, 58, row_height)
                slider.bounds = Rect(x, row_y + row_height + 1, width, track_height)
            self.light.bounds = Rect(x, bottom, width - 106, 34 + 4 * room)
            self.reset.bounds = Rect(x + width - 100, bottom, 100, 34 + 4 * room)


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
