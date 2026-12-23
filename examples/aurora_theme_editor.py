"""Aurora. Edytor motywów zbudowany w SwirUI dla Windows x64."""

import argparse
import re
from collections import deque
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, replace
from math import sin
from pathlib import Path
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
from swirui.rendering import Color, Point, Rect, WgpuRenderer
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
LIGHTS = {
    "Satyna": dict(glow_radius=12, glow_opacity=6, border_opacity=43, border_width=0.75),
    "Łuna": dict(glow_radius=38, glow_opacity=32, border_opacity=76, border_width=1.25),
    "Neon": dict(glow_radius=64, glow_opacity=74, border_opacity=95, border_width=2.5),
}
EMPTY = Rect(0, 0, 1, 1)
DEFAULT_STYLE = SurfaceStyle(grain_samples=64)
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


def sunrise():
    """Świt nad jeziorem. Góry i świerki odbijają się w skróconej perspektywie."""

    rng = Random(142)
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="800" '
        'xmlns:xlink="http://www.w3.org/1999/xlink"><defs>'
    ]
    add = svg.append
    for name, colors in (
        ("sky", ("171337", "463577", "a05eab", "ec7a9e", "ffaf79", "ffe89b", "e77e87")),
        ("lake", ("ffbb93", "b571a5", "5e548e", "393462", "1a1c42", "0c102b")),
        ("veil", ("110c33", "0a0b20")),
    ):
        add(f'<linearGradient id="{name}" x2="0" y2="1">')
        for i, c in enumerate(colors):
            a = i * 0.92 if name == "veil" else 1
            add(f'<stop offset="{i / (len(colors) - 1)}" stop-color="#{c}" stop-opacity="{a}"/>')
        add("</linearGradient>")
    add("""<radialGradient id="haze">
    <stop stop-color="#fffdac"/><stop offset=".27" stop-color="#ffb956" stop-opacity=".92"/>
    <stop offset=".68" stop-color="#ff8259" stop-opacity=".55"/>
    <stop offset="1" stop-color="#ff5d9e" stop-opacity="0"/></radialGradient>
    <path id="fir" d="M0 -100L5 -73L2 -75L10 -57L5 -60L14 -39L7 -44L16 -26L10 -28
    L21 -8L3 -12L2 2H-2L-3 -11L-20 -6L-11 -27L-17 -24L-7 -44L-13 -40L-5 -60
    L-10 -55L-2 -76L-5 -72Z"/></defs><rect width="900" height="460" fill="url(#sky)"/>
    <ellipse cx="615" cy="155" rx="415" ry="318" fill="url(#haze)"/>
    <circle cx="615" cy="155" r="35" fill="#fffbd0"/>""")
    for _ in range(105):
        x, y = rng.randrange(900), rng.randrange(96)
        add(f'<circle cx="{x}" cy="{y}" r=".8" fill="#ffdbdc" opacity="{rng.random() * 0.6:.2f}"/>')
    for _ in range(80):
        x, y = rng.randrange(-150, 920), rng.randrange(96, 290)
        length = rng.randrange(42, 231)
        dy = (615 - x) / 31
        add(
            f'<path d="M{x} {y}q{length // 2} {dy * 0.75:.1f} {length} {dy:.1f}'
            f'Q{x + length // 2} {y + dy * 0.75 + rng.random() * 7:.1f} {x} {y}" '
            'fill="#ffdfa9" opacity=".26"/>'
        )
    for x, y, s in ((345, 165, 1), (388, 129, 1.35), (414, 140, 0.7), (448, 114, 0.55)):
        add(
            f'<path transform="translate({x} {y}) scale({s})" fill="#532756" '
            'd="M-14 -5Q-4 -5 0 0Q7 -7 14 -5Q6 -4 0 4Q-5 -3 -14 -5"/>'
        )
    add('<g id="range">')
    for n, (color, ridge) in enumerate(
        (
            ("cc668c", (214, 259, 211, 272, 223, 284, 254, 312, 293, 277, 236, 190, 248)),
            ("854d91", (255, 234, 169, 246, 288, 255, 338, 312, 355, 301, 245, 272, 225)),
            ("503675", (291, 307, 278, 330, 352, 340, 389, 372, 396, 351, 338, 291, 282)),
            ("30275d", (328, 353, 369, 388, 384, 420, 411, 435, 418, 400, 371, 357, 322)),
            ("171943", (359, 385, 393, 420, 428, 441, 451, 459, 456, 424, 408, 383, 389)),
        )
    ):
        points, rough = [], 0.0
        for x in range(900):
            i, dx = divmod(x, 75)
            rough = 0.92 * rough + rng.uniform(-3, 3) / (1 + n * 0.3)
            y = min(460, ridge[i] + (ridge[i + 1] - ridge[i]) * dx / 75 + rough + 4 * sin(x / 8))
            points.append(f"{x},{y:.1f}")
        add(f'<polygon fill="#{color}" points="0,460 {" ".join(points)} 900,460"/>')
        if n < 2:
            for i in range(12):
                direction = 1 if i < 8 else -1
                if (ridge[i + 1] - ridge[i]) * direction > 30:
                    start = i * 75 if direction > 0 else (i + 1) * 75 - 1
                    edge = [points[start + direction * j] for j in range(64)]
                    add(
                        f'<polygon fill="#ffb78c" opacity=".68" points="{" ".join(edge)} '
                        f'{start + direction * 20},{ridge[round(start / 75)] + 57}"/>'
                    )
    add("""</g><ellipse cx="573" cy="409" rx="420" ry="206" fill="url(#haze)" opacity=".45"/>
    <rect y="460" width="900" height="340" fill="url(#lake)"/>
    <use xlink:href="#range" transform="translate(0 759) scale(1 -.65)" opacity=".55"/>
    <ellipse cx="615" cy="480" rx="164" ry="278" fill="url(#haze)" opacity=".76"/>""")
    for _ in range(1700):
        y = rng.randrange(461, 782)
        lit = rng.random() < 0.43
        x = int(rng.gauss(615, (y - 353) / 5)) if lit else rng.randrange(900)
        length = rng.randrange(2, 42 if lit else 110)
        color = rng.choice(("fff5b6", "ffaf47", "ffdb91") if lit else ("ecc6f5", "262453"))
        a = rng.uniform(0.25, 0.94) if lit else rng.uniform(0.04, 0.24)
        add(
            f'<path d="M{x - length // 2} {y}l{length} -1l{-length} 2Z" '
            f'fill="#{color}" opacity="{a:.2f}"/>'
        )
    for side, shore, width, height, color in (
        (0, 487, 362, 78, "202049"),
        (900, 507, 214, 109, "202049"),
        (0, 567, 197, 243, "0e1232"),
        (900, 638, 140, 301, "0e1232"),
    ):
        add(
            f'<g fill="#{color}" transform="translate({side} {shore}) '
            f'scale({-1 if side else 1} 1)">'
        )
        add(f'<path d="M0 -43Q{width // 2} -11 {width} 0L0 12Z"/>')
        for x in range(0, width, 3):
            scale = height * (1 - x / width) ** 1.3 * rng.uniform(0.36, 1.1) / 100
            add(
                f'<use xlink:href="#fir" transform="translate({x} {-scale * 10:.1f}) '
                f'scale({scale:.3f})"/>'
            )
        add("</g>")
    add('<rect y="608" width="900" height="192" fill="url(#veil)"/></svg>')
    return "".join(svg).encode()


def prism():
    """Translucent folds and fine lines for comparing the strength of a blur."""
    svg = [
        """<svg xmlns="http://www.w3.org/2000/svg" width="900" height="800">
    <defs><radialGradient id="space" cx=".52" cy=".5" r=".68">
    <stop stop-color="#423485"/><stop offset=".55" stop-color="#192255"/>
    <stop offset="1" stop-color="#050820"/></radialGradient>
    <linearGradient id="arc" x1="0" x2="1" y2=".06">
    <stop stop-color="#3046FF"/><stop offset=".13" stop-color="#36F4F2"/>
    <stop offset=".28" stop-color="#477FFF"/><stop offset=".52" stop-color="#9367FF"/>
    <stop offset=".77" stop-color="#FF66D8"/><stop offset=".92" stop-color="#FFB890"/>
    <stop offset="1" stop-color="#F350A9"/></linearGradient>
    <linearGradient id="shade" x2="0" y2="1">
    <stop stop-color="#080925" stop-opacity=".9"/>
    <stop offset=".14" stop-color="#080925" stop-opacity="0"/>
    <stop offset=".8" stop-color="#080925" stop-opacity="0"/>
    <stop offset="1" stop-color="#080925" stop-opacity=".97"/></linearGradient></defs>
    <rect width="900" height="800" fill="url(#space)"/>"""
    ]
    for band in range(3):
        svg.append(f'<g transform="rotate({(-14, 18, -32)[band]} 450 400)" fill="none">')
        for i in range(73):
            v = i / 72
            start = 385 + (band - 1) * 285 + v * (218 - 35 * band)
            left = 85 + 630 * v + 110 * sin(band * 2)
            right = 832 - 810 * v + 90 * sin(band * 2)
            path = (
                f"M-310 {start:.1f} C30 {start - 390:.1f} 85 {left:.1f} 360 {left:.1f} "
                f"S660 {right:.1f} 812 {right:.1f} Q1030 {right:.1f} 1240 {start - 180:.1f}"
            )
            shine = (0.5 + 0.5 * sin(14 * v + band)) ** 6
            alpha = 0.13 + 0.57 * shine
            svg.append(
                f'<path d="{path}" stroke="url(#arc)" stroke-width="4.2" '
                f'stroke-opacity="{alpha:.2f}"/>'
            )
            if i % 4 == 0 or i == 1:
                svg.append(
                    f'<path d="{path}" stroke="#F0FEFF" stroke-width=".7" '
                    f'stroke-opacity="{0.15 + shine * 0.65:.2f}"/>'
                )
        svg.append("</g>")
    svg.append('<rect width="900" height="800" fill="url(#shade)"/></svg>')
    return "".join(svg).encode()


def label(text, size, *, muted=False, bold=False, white=False):
    return Label(
        text,
        bounds=EMPTY,
        font_size=size,
        font_family="Segoe UI Semibold" if bold else "Segoe UI",
        color=Color(1, 1, 1) if white else PANEL.text_color("muted") if muted else None,
    )


def fit_to_desktop(app, window, *, preferred=None):
    """Dopasuj rozmiar do monitora okna lub głównego ekranu przed jego utworzeniem."""
    display = window.display
    if display is None:
        displays = app.platform_backend.displays()
        if not displays:
            return
        display = next((item for item in displays if item.primary), displays[0])
    width, height = preferred or (window.width, window.height)
    window.resize(
        min(width, int(display.effective_work_width / display.scale) - 32),
        min(height, int(display.effective_work_height / display.scale) - 56),
    )


def editable_themes(package):
    keys = ("dark", "light")
    if package.default_theme not in keys or not all(k in package.themes for k in keys):
        raise ValueError("Wymagane są warianty dark i light.")
    variants = tuple(package.themes[key] for key in keys)
    for theme in variants:
        if theme.surface_style is None or any(
            theme.surface_color(role).a != 1 for role in ("accent", "canvas")
        ):
            raise ValueError("Wymagany materiał i kryjące kolory.")
        if theme.control_radius > 64:
            raise ValueError("Zaokrąglenie poza zakresem Aurory.")
    return variants


@dataclass
class Draft:
    designs: list[dict]
    colors: list[str]
    light: bool
    separate: bool


class Aurora:
    def __init__(self, app, renderer, package=None, *, artwork=None, backdrops=None):
        self.app = app
        self.source = package
        self.variants = (FUTURE_DARK, FUTURE_LIGHT)
        self.initial_colors = (ACCENTS["Mięta"],) * 2
        if package is not None:
            self.variants = editable_themes(package)
            self.initial_colors = tuple(t.palette.accent[:7].upper() for t in self.variants)
        # Show a single line in the text field and the window title. An untouched
        # name, including whitespace from a programmatic theme, round-trips verbatim.
        self.initial_name = " ".join(package.name.split()) if package else "Zorza polarna"
        self._loading = False
        self.window = Window(
            title=f"Aurora · {self.initial_name}" if package else "Aurora · SwirUI",
            width=1110,
            height=706,
            min_width=600,
            min_height=280,
        )
        if artwork is None:
            artwork = night_sky()
            artwork.register_frame(renderer, "aurora")
        self.artwork = artwork
        self.sky = Image(
            "aurora",
            pixel_width=artwork.width,
            pixel_height=artwork.height,
            bounds=EMPTY,
            fit=ImageFit.COVER,
            accessible_name="Zorza nad górami",
        )
        self.root = Panel(bounds=EMPTY, theme=PANEL, background=PANEL.surface_color("canvas"))
        self.brand = label("SwirUI    /    Aurora", 21, bold=True, white=True)
        self.card = ThemeSurface(bounds=EMPTY)
        self.heading = label("", 28, bold=True)
        self.heading.min_font_size = 16
        self.separate = Switch(
            "Edytuj osobno",
            bounds=EMPTY,
            font_size=15,
            accessible_description="Zmieniaj tylko aktualny wariant motywu.",
        )
        self.caption = label("Nazwa motywu", 15)
        self.name = Input(
            self.initial_name,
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
        self.status.min_font_size = 12
        self.card.add(self.heading, self.separate, self.caption, self.name, self.motion, self.save)
        # Przy dużym nachyleniu warstwy i poświata mogą wychodzić poza kartę.
        self.preview = Panel(bounds=EMPTY, clip_to_bounds=True)
        self.open_button = Button(
            "Otwórz…",
            bounds=EMPTY,
            variant=ButtonVariant.SECONDARY,
            font_size=15,
            text_align="center",
            padding=3,
            accessible_name="Otwórz motyw w nowym oknie",
        )
        self.past = deque(maxlen=64)
        self.future = deque(maxlen=64)
        self.drag_start = None
        self.drag_origin = None
        self.undo_button = Button(
            "Cofnij",
            bounds=EMPTY,
            variant=ButtonVariant.SECONDARY,
            font_size=14,
            text_align="center",
            padding=3,
            accessible_name="Cofnij zmianę motywu",
            accessible_description="Ctrl+Z",
        )
        self.redo_button = Button(
            "Ponów",
            bounds=EMPTY,
            variant=ButtonVariant.SECONDARY,
            font_size=14,
            text_align="center",
            padding=3,
            accessible_name="Ponów zmianę motywu",
            accessible_description="Ctrl+Y lub Ctrl+Shift+Z",
        )
        self.undo_button.on("click", lambda _: self.replay(redo=False))
        self.redo_button.on("click", lambda _: self.replay(redo=True))
        self.window.on("key_down", self.history_key)
        self.update_history_buttons()
        self.background_button = Button(
            "Tło",
            bounds=EMPTY,
            variant=ButtonVariant.SECONDARY,
            font_size=14,
            text_align="center",
            padding=3,
            accessible_name="Zmień tło podglądu",
        )
        self.backdrop = "Zorza"
        # Windows in the same app share GPU handles, not the selected background.
        self.registered = {} if backdrops is None else backdrops
        self.registered[self.backdrop] = ("aurora", self.sky.pixel_size)
        self.background_button.on("click", self.change_background)
        self.open_button.on("click", self.open_theme)
        self.preview.add(
            self.sky,
            self.card,
            self.brand,
            self.status,
            self.undo_button,
            self.redo_button,
            self.background_button,
            self.open_button,
        )
        self.root.add(self.preview)
        self.basics = Component("appearance")
        self.effects = Component("effects")
        self.lighting = Component("lighting")

        def tab(title):
            return Button(title, bounds=EMPTY, text_align="center", font_size=15, padding=3)

        self.appearance_button = tab("Wygląd")
        self.effects_button = tab("Efekty 3D")
        self.lighting_button = tab("Światło")
        self.panels = (
            (self.appearance_button, self.basics),
            (self.effects_button, self.effects),
            (self.lighting_button, self.lighting),
        )
        for button, panel in self.panels:
            button.on("click", lambda _, p=panel: self.show_panel(p))
            self.root.add(button)
        self.root.add(self.basics, self.effects, self.lighting)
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
            self.setting(self.basics, "Zaokrąglenie", 18, 0, 64, " px"),
            self.setting(self.basics, "Głębia", 3, 0, 8),
            self.setting(self.basics, "Krycie", 76, 0, 100, "%"),
        ]
        self.effect_rows = {
            "tilt_x": self.setting(self.effects, "Nachylenie X", 12, -35, 35, "°"),
            "tilt_y": self.setting(self.effects, "Nachylenie Y", -14, -35, 35, "°"),
            "depth_spacing": self.setting(self.effects, "Odstęp warstw", 9, 0, 24, " px"),
            "elevation": self.setting(self.effects, "Wysokość cienia", 12, 0, 64, " px"),
            "glow_radius": self.setting(self.effects, "Poświata", 18, 0, 64, " px"),
            "blur_radius": self.setting(self.effects, "Rozmycie tła", 26, 1, 64, " px"),
        }
        self.light_rows = {
            "glow_opacity": self.setting(self.lighting, "Siła poświaty", 10, 0, 100, "%"),
            "border_opacity": self.setting(self.lighting, "Krycie krawędzi", 70, 0, 100, "%"),
            "border_width": self.setting(
                self.lighting, "Grubość krawędzi", 1, 0, 16, " px", step=0.25
            ),
            "grain_samples": self.setting(self.lighting, "Ziarno akrylu", 64, 0, 96),
            "reflection": self.setting(self.lighting, "Refleks", 0, 0, 100, "%"),
        }
        self.preset_title = label("Styl światła", 16, bold=True)
        self.lighting.add(self.preset_title)
        self.presets = {}
        for name, values in LIGHTS.items():
            button = tab(name)
            button.on("click", lambda _, style=values: self.apply_lighting(style))
            self.presets[name] = button
            self.lighting.add(button)
        self.fields = dict(
            zip(("control_radius", "depth_layers", "tint"), self.sliders, strict=True)
        )
        self.fields.update(self.effect_rows)
        self.fields.update(self.light_rows)
        for key, (_, _, slider, _) in self.fields.items():
            slider.on("changed", lambda _, k=key, s=slider: self.edit(k, s.value))
            slider.on("pointer_capture_gained", lambda e, k=key: self.begin_drag(k, e.source.value))
            slider.on("pointer_capture_lost", self.end_drag)
        self.light = Switch("Jasny wariant", bounds=EMPTY)
        self.root.add(self.light, self.reset)
        self.light.on("changed", self.switch_variant)
        self.separate.on("changed", self.update_scope)
        self.motion.on("changed", lambda _: self.edit("motion", self.motion.checked))
        self.reset.on("click", self.restore)
        self.save.on("click", self.export)
        self.name.on("submitted", self.export)
        self.name.on("changed", self.edit_name)
        self.hex_input.on("changed", self.edit_accent)
        self._accent_bases: dict[Theme, tuple[str, Theme]] = {}
        self.tint = self.sliders[2][2]
        self.reset_design()
        # Check both variants, including inactive fields, before attaching a window.
        if package is not None and self.package() != package:
            raise ValueError("Ustawienia poza zakresem Aurory.")
        self.layout()
        self.window.on("resized", self.layout)
        preferred = None

        def prepare(_event=None):
            nonlocal preferred
            preferred = self.window.width, self.window.height
            fit_to_desktop(app, self.window)

        if app.running:
            prepare()
        else:
            detach = app.on("started", prepare)
            self.window.on("closed", lambda _: detach())

        # Windows can place a new window on a monitor other than the primary one.
        # Correct the initial size once the actual display and surface are available.
        def fit_on_first_show(_event):
            detach_fit()
            if self.window.display is not None:
                fit_to_desktop(app, self.window, preferred=preferred)

        detach_fit = self.window.on("shown", fit_on_first_show)
        self.window.on("closed", lambda _: detach_fit())
        mount(self.window, self.root)
        try:
            app.add_window(self.window)
        except (OSError, RuntimeError):
            # Adding a running window can fail after registration or GPU surface creation.
            # Roll back only this editor; the original window and draft must survive.
            if self.window in app.windows:
                app.remove_window(self.window)
            raise
        self.window.on("closed", self.detach)

    def detach(self, _event):
        if len(self.app.windows) > 1 and self.window in self.app.windows:
            self.app.remove_window(self.window)

    def animate(self):
        with ExitStack() as resources:
            clock = AnimationController(self.app, self.window)
            resources.callback(clock.dispose)
            feedback = SurfaceInteraction(clock, self.card, tilt_degrees=12)
            resources.callback(feedback.dispose)
            self.window.on("closed", lambda _: feedback.dispose())
            self.window.on("closed", lambda _: clock.dispose())
            resources.pop_all()

    def update_background_label(self, compact):
        button = self.background_button
        button.text = "Tło" if compact else f"Tło · {self.backdrop}"
        button.accessible_description = f"Bieżące tło: {self.backdrop}"

    def position_background(self):
        x = y = 0.5
        if self.backdrop == "Świt":
            # COVER crops one axis. Keep the original framing until the sun in
            # the 900 × 800 drawing approaches the toolbar or the right edge.
            width, height = self.sky.bounds.width, self.sky.bounds.height
            scale = max(width / 900, height / 800)
            crop_x, crop_y = 900 * scale - width, 800 * scale - height
            if crop_x > 0:
                sun_right = (615 + 35) * scale
                x = min(1, max(0.5, (sun_right - 0.85 * width) / crop_x))
            if crop_y > 0:
                sun_top = (155 - 35) * scale
                clearance = self.open_button.bounds.bottom + 8
                y = max(0, min(0.5, (sun_top - clearance) / crop_y))
        self.sky.image_position = Point(x, y)

    def change_background(self, _):
        names = ("Zorza", "Świt", "Pryzmat")
        target = names[(names.index(self.backdrop) + 1) % len(names)]
        if target not in self.registered:
            key = f"aurora-{target}"
            try:
                svg = sunrise() if target == "Świt" else prism()
                image = decode_image(svg, width=1350, height=1200)
                image.register_frame(self.app.renderer, key)
            except (RuntimeError, ValueError, OSError):
                self.status.text = "Nie można wczytać tła. Spróbuj ponownie."
                return
            self.registered[target] = (key, (image.width, image.height))
        with state_transaction():
            self.backdrop = target
            key, size = self.registered[target]
            self.sky.resource_id = key
            self.sky.set_pixel_size(*size)
            self.sky.accessible_name = target
            self.position_background()
            self.update_background_label(self.background_button.bounds.width < 100)
            if self.status.text.startswith("Nie można wczytać tła"):
                self.status.text = (
                    "" if self.valid_accent() else "Wpisz sześć cyfr HEX, np. #72E7CA."
                )

    def snapshot(self):
        # Only authored settings belong in history. The name, active tool and
        # preview background remain independent of undo and redo.
        return Draft(
            [design.copy() for design in self.designs],
            self.colors.copy(),
            self.light.checked,
            self.separate.checked,
        )

    def remember(self, before):
        if before == self.snapshot():
            return
        self.past.append(before)
        self.future.clear()
        self.update_history_buttons()

    @contextmanager
    def editing(self):
        with state_transaction():
            before = self.snapshot() if self.drag_start is None else None
            yield
            if before is not None:
                self.remember(before)

    def begin_drag(self, key, tick):
        self.drag_start = self.snapshot()
        self.drag_origin = (key, tick)

    def end_drag(self, _):
        before, self.drag_start = self.drag_start, None
        self.drag_origin = None
        # Switching the displayed variant alone is not an authored slider edit.
        if before is not None and (before.designs != self.designs or before.colors != self.colors):
            self.remember(before)

    def update_history_buttons(self):
        undo, redo = self.undo_button, self.redo_button
        undo.enabled, redo.enabled = bool(self.past), bool(self.future)
        if self.window.focused_component is undo and not undo.enabled:
            self.window.focus_component(redo)
        elif self.window.focused_component is redo and not redo.enabled:
            self.window.focus_component(undo)

    def replay(self, *, redo):
        source, destination = (self.future, self.past) if redo else (self.past, self.future)
        if not source or self.drag_start is not None:
            return False
        with state_transaction():
            destination.append(self.snapshot())
            draft = source.pop()
            self.designs, self.colors = draft.designs, draft.colors
            self.load_controls(reset=False, draft=draft)
            self.update_history_buttons()
        return True

    def history_key(self, event):
        key = event.data.get("event")
        routed = event.data.get("routed_event")
        target = event.data.get("component_target")
        if (
            event.default_prevented
            or (routed is not None and (routed.default_prevented or routed.propagation_stopped))
            or isinstance(target, Input)
            or target is not self.window.focused_component
            or self.window.pointer_capture_component is not None
            or key is None
            or not key.ctrl
            or key.alt
            or key.meta
        ):
            return
        code = key.editing_key_code
        shortcut = code == 0x5A or (code == 0x59 and not key.shift)
        if shortcut and self.replay(redo=key.shift or code == 0x59):
            event.prevent_default()

    def open_theme(self, _event=None):
        try:
            path = self.window.choose_open_file(extension="json", title="Otwórz motyw SwirUI")
            if not path:
                return None
            package = ThemePackage.load(path)
            editor = Aurora(
                self.app,
                self.app.renderer,
                package,
                artwork=self.artwork,
                backdrops=self.registered,
            )
        except (NotImplementedError, OSError):
            self.status.text = "Nie można otworzyć pliku motywu."
            return None
        except ValueError:
            self.status.text = "Nieobsługiwany motyw. Sprawdź JSON."
            return None
        except RuntimeError:
            self.status.text = "Nie można utworzyć okna motywu. Spróbuj ponownie."
            return None
        try:
            editor.animate()
        except (OSError, RuntimeError, ValueError):
            editor.window.close()
            self.status.text = "Nie można uruchomić efektów motywu. Spróbuj ponownie."
            return None
        # The new window opened successfully. Restore feedback for the original
        # draft rather than leaving a previous file or GPU error visible.
        self.status.text = "" if self.valid_accent() else "Wpisz sześć cyfr HEX, np. #72E7CA."
        return editor

    def show_effects(self, show):
        self.show_panel(self.effects if show else self.basics)

    def show_panel(self, active):
        active_button = next(button for button, panel in self.panels if panel is active)
        with state_transaction():
            for button, panel in self.panels:
                selected = panel is active
                if not selected and self.window.focused_component in panel.walk():
                    self.window.focus_component(active_button)
                panel.visible = selected
                button.variant = ButtonVariant.PRIMARY if selected else ButtonVariant.SECONDARY
                button.accessible_description = "Wybrano" if selected else "Nie wybrano"

    def setting(self, parent, title, initial, low, high, unit="", *, step=1):
        title_label = label(title, 16, bold=True)
        value_label = label(f"{initial}{unit}", 15, muted=True)
        value_label.text_align = "right"
        slider = Slider(
            bounds=EMPTY, minimum=low, maximum=high, step=step, value=initial, accessible_name=title
        )

        def update(_event):
            value_label.text = f"{slider.value:g}{unit}".replace(".", ",")
            slider.accessible_value_text = value_label.text

        parent.add(title_label, value_label, slider)
        slider.on("changed", update)
        return title_label, value_label, slider, initial

    def _accent_base(self, base: Theme, color: str) -> Theme:
        # One cached color for each of the two variants and the control panel.
        cached = self._accent_bases.get(base)
        if cached is None or cached[0] != color:
            cached = (color, base.with_accent(color))
            self._accent_bases[base] = cached
        return cached[1]

    def settings(self, theme):
        # Keep each variant's translucent tint while the solid finish displays 100%.
        values = {key: row[3] for key, row in self.fields.items()}
        if self.source is None:
            return dict(values, kind="glass", motion=True)
        style = theme.surface_style
        values.update({key: getattr(style, key) for key in self.effect_rows})
        values.update(control_radius=theme.control_radius, depth_layers=style.depth_layers)
        values["tint"] = style.tint_opacity * 100
        values.update(
            glow_opacity=style.glow_opacity * 100,
            border_opacity=style.border_opacity * 100,
            border_width=style.border_width,
            grain_samples=style.grain_samples,
            reflection=style.reflection * 100,
        )
        return dict(values, kind=style.kind, motion=not theme.reduced_motion)

    def theme(self, light):
        values = self.designs[light]
        effects = {key: values[key] for key in self.effect_rows}
        base = self.variants[light]
        original = base.surface_style

        def opacity(key):
            # The displayed percentage may not round-trip through binary floats.
            field = "tint_opacity" if key == "tint" else key
            if original is not None and values[key] == getattr(original, field) * 100:
                return getattr(original, field)
            return values[key] / 100

        if values["kind"] != "solid" and effects["blur_radius"] == 0:
            effects["blur_radius"] = 1
        style = replace(
            original or DEFAULT_STYLE,
            kind=values["kind"],
            tint_opacity=opacity("tint"),
            depth_layers=int(values["depth_layers"]),
            glow_opacity=opacity("glow_opacity"),
            border_opacity=opacity("border_opacity"),
            border_width=values["border_width"],
            grain_samples=int(values["grain_samples"]),
            reflection=opacity("reflection"),
            **effects,
        )
        if self.source is None or self.colors[light] != self.initial_colors[light]:
            base = self._accent_base(base, self.colors[light])
        return replace(
            base,
            surface_style=style,
            control_radius=values["control_radius"],
            reduced_motion=not values["motion"],
        )

    def edit_name(self, _event):
        if self.valid_accent():
            self.status.text = ""

    @property
    def linked(self):
        # Trying a matching swatch must not relink independently authored accents.
        return (
            not self.separate.checked
            and self.initial_colors[0] == self.initial_colors[1]
            and self.colors[0] == self.colors[1]
        )

    def update_scope(self, _event=None):
        # Don't replace a partial HEX value when switching independent accents.
        self.light.enabled = self.linked or self.valid_accent()

    def edit_accent(self, _event):
        if self._loading:
            return
        self.update_scope()
        if not self.valid_accent():
            self.status.text = "Wpisz sześć cyfr HEX, np. #72E7CA."
            return
        color = "#" + self.hex_input.value.strip().lstrip("#").upper()
        self.status.text = ""
        if color != self.accent:
            self.change(accent=color, sync_field=False)

    def valid_accent(self):
        return re.fullmatch(r"#?[0-9a-fA-F]{6}", self.hex_input.value.strip()) is not None

    @property
    def material(self):
        return self.designs[self.light.checked]["kind"]

    def switch_variant(self, _event=None):
        if not self._loading:
            with state_transaction():
                # A captured slider still has the old variant's drag anchor.
                if self.drag_start is not None:
                    self.window.release_pointer_capture()
                self.load_controls(reset=False)

    @contextmanager
    def syncing_controls(self):
        # Displaying saved values must never be interpreted as a series of user edits.
        with state_transaction():
            self._loading = True
            try:
                yield
            finally:
                self._loading = False

    def load_controls(self, *, reset, draft=None):
        with self.syncing_controls():
            if draft is not None:
                self.separate.checked = draft.separate
                self.light.checked = draft.light
            elif reset:
                self.light.checked = bool(self.source and self.source.default_theme == "light")
                self.separate.checked = self.designs[0] != self.designs[1]
            values = self.designs[self.light.checked]
            self.motion.checked = values["motion"]
            self.sync_sliders(self.fields)
            if draft is not None or reset or not self.linked:
                # A partial HEX entry is a text draft, not an applied color.
                self.set_accent(self.colors[self.light.checked], sync_field=self.valid_accent())
            self.update_heading()
            self.refresh()

    def sync_sliders(self, keys):
        values = self.designs[self.light.checked]
        for key in keys:
            _, label, slider, _ = self.fields[key]
            value = 100 if key == "tint" and self.material == "solid" else values[key]
            slider.value = value
            # Even when both designs land on the same tick, only one may be approximate.
            if key == "blur_radius" and value == 0:
                # A solid can store zero. Glass and acrylic require a positive blur.
                label.text = "0 px" if self.material == "solid" else "1 px"
            else:
                mark = "≈" if abs(slider.value - value) > 1e-9 else ""
                label.text = (
                    mark + f"{slider.value:g} px"
                    if key == "blur_radius"
                    else mark + label.text.lstrip("≈")
                )
            slider.accessible_value_text = label.text

    def light_matches(self, values):
        design = self.designs[self.light.checked]
        return all(abs(design[key] - value) <= 1e-9 for key, value in values.items())

    def apply_lighting(self, values):
        if self.light_matches(values):
            return
        with self.editing(), self.syncing_controls():
            self.update_designs(values)
            self.sync_sliders(values)
            self.refresh()

    def update_designs(self, values):
        # Share only the fields being edited, never replace the other design.
        self.designs[self.light.checked].update(values)
        if not self.separate.checked:
            self.designs[not self.light.checked].update(values)

    def edit(self, key, value):
        if self._loading:
            return
        with self.editing():
            if self.drag_start is not None and self.drag_origin == (key, value):
                # The starting tick may represent a fractional setting, and
                # the other appearance may have started at a different value.
                for design, original in zip(self.designs, self.drag_start.designs, strict=True):
                    design[key] = original[key]
                self.sync_sliders((key,))
            else:
                self.update_designs({key: value})
            self.refresh()

    def enable_slider(self, slider, enabled):
        if not enabled and self.window.focused_component is slider:
            tab = next(button for button, panel in self.panels if panel.visible)
            self.window.focus_component(tab)
        slider.enabled = enabled

    def set_accent(self, accent, *, sync_field):
        self.accent = accent
        self.root.theme = self._accent_base(PANEL, accent)
        for color, button in self.swatches.items():
            selected = color == accent
            button.text = "✓" if selected else ""
            button.accessible_description = "Wybrano" if selected else "Nie wybrano"
        if sync_field:
            self.hex_input.value = accent
        self.update_scope()

    def change(self, *, accent=None, kind=None, sync_field=True):
        with self.editing():
            if accent is not None:
                if self.linked:
                    self.colors[not self.light.checked] = accent
                self.colors[self.light.checked] = accent
                self.set_accent(accent, sync_field=sync_field)
            if kind is not None and kind != self.material:
                self.update_designs({"kind": kind})
                with self.syncing_controls():
                    self.sync_sliders(("tint", "blur_radius"))
            self.refresh()

    def refresh(self):
        with state_transaction():
            if self.valid_accent():
                self.status.text = ""
            self.enable_slider(self.tint, self.material != "solid")
            self.enable_slider(self.effect_rows["blur_radius"][2], self.material != "solid")
            design = self.designs[self.light.checked]
            self.enable_slider(self.light_rows["glow_opacity"][2], design["glow_radius"] > 0)
            self.enable_slider(self.light_rows["border_opacity"][2], design["border_width"] > 0)
            self.enable_slider(self.light_rows["grain_samples"][2], self.material == "acrylic")
            self.enable_slider(self.light_rows["reflection"][2], self.material != "solid")
            self.light_rows["glow_opacity"][0].text = (
                "Siła poświaty" if design["glow_radius"] else "Poświata · promień 0"
            )
            self.light_rows["grain_samples"][0].text = (
                "Ziarno akrylu" if self.material == "acrylic" else "Ziarno · tylko akryl"
            )
            self.light_rows["reflection"][0].text = (
                "Refleks" if self.material != "solid" else "Refleks · szkło i akryl"
            )
            for name, button in self.presets.items():
                selected = self.light_matches(LIGHTS[name])
                button.variant = ButtonVariant.PRIMARY if selected else ButtonVariant.SECONDARY
                button.accessible_description = "Wybrano" if selected else "Nie wybrano"
            has_depth = design["depth_layers"] > 0
            reflected = self.material != "solid" and design["reflection"] > 0
            for key in ("tilt_x", "tilt_y"):
                self.enable_slider(self.effect_rows[key][2], has_depth or reflected)
            self.enable_slider(self.effect_rows["depth_spacing"][2], has_depth)
            self.card.theme = self.theme(self.light.checked)
            for material, button in self.kinds.items():
                selected = material == self.material
                button.variant = ButtonVariant.PRIMARY if selected else ButtonVariant.SECONDARY
                button.accessible_description = "Wybrano" if selected else "Nie wybrano"

    def restore(self, _event=None):
        with state_transaction():
            # Finish the old gesture before recording the reset as a separate edit.
            if self.drag_start is not None:
                self.window.release_pointer_capture()
            with self.editing():
                self.reset_design()

    def reset_design(self):
        self.colors = list(self.initial_colors)
        self.designs = [self.settings(theme) for theme in self.variants]
        self.load_controls(reset=True)

    def package(self):
        name = self.name.value.strip()
        if self.source is not None and self.name.value == self.initial_name:
            name = self.source.name
        variants = {"dark": self.theme(False), "light": self.theme(True)}
        default = "light" if self.light.checked else "dark"
        if self.source is not None:
            return replace(
                self.source,
                name=name,
                themes={**self.source.themes, **variants},
                default_theme=default,
            )
        return ThemePackage(name, variants, default)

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
        except ValueError:
            self.status.text = "Motyw przekracza limit pliku JSON."

    def update_heading(self):
        name = "Jasny" if self.light.checked else "Ciemny"
        self.heading.text = name + " motyw" if self.heading.bounds.width >= 193 else name

    def layout(self, _event=None):
        w, h = self.window.width, self.window.height
        side = min(390, max(298, min(338, w * 0.43), w * 0.342))
        left = w - side
        pad = min(32, (side - 264) / 2)
        x, width = left + pad, side - 2 * pad
        # Skróć odstępy na ekranach o dużej skali, zachowując rozmiar uchwytów.
        room = min(1, max(0, (h - 380) / 230))
        narrow, short = w < 650, h < 380
        inset = 12 if narrow else min(32, max(18, (left - 278) * 0.2))
        card_width = min(440, left - 3 * inset)
        card_height = min(h - 88, 240 + 78 * room)
        cx = (left - card_width) / 2 - 5
        cy = (h - card_height) / 2 - (0 if short else 3)
        inner = card_width - 2 * inset
        top = max(0, (h - 706) / 2)
        start = 38 if short else top + 59 + 44 * room
        bottom = h - 34 if short else min(h - 44 - 24 * room, top + 630)
        row_height = 16 if short else 21 + 6 * room
        track_height = min(22, (bottom - start) / 6 - 16.5) if short else 22 + 14 * room
        with state_transaction():
            self.root.bounds = Rect(0, 0, w, h)
            self.preview.bounds = self.sky.bounds = Rect(0, 0, left, h)
            header_y = 6 if short else 12 + 15 * room
            button_height = 30 if short else 34
            compact = left - 2 * inset < 560
            self.brand.text = "Aurora" if compact else "SwirUI    /    Aurora"
            self.update_background_label(compact)
            right = left - inset
            toolbar = self.open_button, self.background_button, self.redo_button, self.undo_button
            if narrow:
                widths, spacing, size = (66, 36, 49, 49), 4, 17
            elif compact:
                widths, spacing, size = (74, 41, 55, 55), 5, 19
            else:
                widths, spacing, size = (100, 112, 68, 68), 8, 21
            self.brand.font_size = size
            for button, space in zip(toolbar, widths, strict=True):
                right -= space
                button.bounds = Rect(right, header_y, space, button_height)
                right -= spacing
            self.brand.bounds = Rect(inset, header_y, right - inset, button_height)
            self.position_background()
            self.card.bounds = Rect(cx, cy, card_width, card_height)
            self.heading.font_size = 24 + 4 * room
            # The short card keeps every action visible without shrinking text inputs.
            tight = max(0, (240 - card_height) / 48)
            header_y = cy + 15 + 12 * room - 9 * tight
            self.heading.bounds = Rect(cx + inset, header_y, inner - 164, 36 + 12 * room)
            self.update_heading()
            self.separate.bounds = Rect(cx + inset + inner - 155, header_y + 6 * room, 155, 36)
            self.caption.bounds = Rect(cx + inset, cy + 57 + 35 * room - 14 * tight, inner, 25)
            self.name.bounds = Rect(
                cx + inset, cy + 86 + 38 * room - 18 * tight, inner, 38 + 10 * room
            )
            self.motion.bounds = Rect(cx + inset, cy + 134 + 53 * room - 27 * tight, inner, 36)
            self.save.bounds = Rect(
                cx + inset, cy + 181 + 59 * room - 37 * tight, inner, 39 + 9 * room
            )
            self.status.bounds = Rect(inset, h - 37 - 19 * room, left - 2 * inset, 30)
            tab_width = (width - 12) / 3
            tab_y = 4 if short else top + 10 + 20 * room
            for i, (button, _) in enumerate(self.panels):
                button.bounds = Rect(
                    x + i * (tab_width + 6), tab_y, tab_width, button_height + 10 * room
                )
            y = start
            gap = (bottom - start) / 5
            # At high DPI, put swatches and HEX on a single line. Keep the sliders
            # full-width so all percentage steps can still be reached with a pointer.
            for caption in (self.accent_title, self.material_title, self.preset_title):
                caption.visible = not short
            small_font = 13 if h < 300 else 14
            for title, value, _, _ in self.fields.values():
                title.font_size = small_font if short else 16
                value.font_size = small_font if short else 15
            self.accent_title.bounds = Rect(x, y, width - 100, row_height)
            self.hex_input.bounds = Rect(
                x + width - 98, y + (4 if short else -5), 98, 26 + 6 * room
            )
            diameter = 23 if short else 26 + 10 * room
            span = width - 106 if short else width
            swatch_y = y + 6 if short else y + diameter
            for i, button in enumerate(self.swatches.values()):
                button.bounds = Rect(x + (span - diameter) * i / 5, swatch_y, diameter, diameter)
            y += gap
            self.material_title.bounds = Rect(x, y, width, row_height)
            offset = 3 if short else 23 + 11 * room
            for i, button in enumerate(self.kinds.values()):
                button.bounds = Rect(
                    x + (width + 8) * i / 3, y + offset, (width - 16) / 3, 28 + 12 * room
                )
            for title, value, slider, _ in self.sliders:
                y += gap
                title.bounds = Rect(x, y, width - 75, row_height)
                value.bounds = Rect(x + width - 56, y, 56, row_height)
                slider.bounds = Rect(x, y + row_height + 2, width, track_height)
            # Reserve a full row for presets even when their caption is taller
            # than the gap between slider tracks.
            preset_height = 28 + 12 * room
            preset_y = bottom - max((bottom - start) / 6, offset + preset_height + 3)
            for rows, end in ((self.effect_rows, bottom), (self.light_rows, preset_y)):
                for i, (title, value, slider, _) in enumerate(rows.values()):
                    row_y = start + i * (end - start) / len(rows)
                    title.bounds = Rect(x, row_y, width - 76, row_height)
                    value.bounds = Rect(x + width - 66, row_y, 66, row_height)
                    slider.bounds = Rect(
                        x, row_y + row_height + (0 if short else 1), width, track_height
                    )
            self.preset_title.bounds = Rect(x, preset_y, width, row_height)
            for i, button in enumerate(self.presets.values()):
                button.bounds = Rect(
                    x + i * (tab_width + 6),
                    preset_y + offset,
                    tab_width,
                    preset_height,
                )
            self.light.bounds = Rect(x, bottom, width - 106, button_height + 4 * room)
            self.reset.bounds = Rect(x + width - 100, bottom, 100, button_height + 4 * room)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Aurora · edytor motywów SwirUI")
    parser.add_argument("theme", nargs="?", type=Path, help="Plik JSON z motywem Aurory")
    args = parser.parse_args(argv)
    renderer = WgpuRenderer()
    app = App("Aurora", renderer=renderer)
    with ExitStack() as resources:
        resources.callback(app.stop)
        try:
            package = ThemePackage.load(args.theme) if args.theme else None
            editor = Aurora(app, renderer, package)
        except (OSError, ValueError) as error:
            parser.error(f"Nie można otworzyć motywu. {error}")
        editor.animate()
        return app.run()


if __name__ == "__main__":
    raise SystemExit(main())
