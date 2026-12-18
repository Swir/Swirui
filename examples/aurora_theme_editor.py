"""Aurora. Edytor motywów zbudowany w SwirUI dla Windows x64."""

import argparse
import re
from contextlib import ExitStack, contextmanager
from dataclasses import replace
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


class Aurora:
    def __init__(self, app, renderer, package=None, *, artwork=None):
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
            min_width=650,
            min_height=380,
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
        self.card.add(self.heading, self.separate, self.caption, self.name, self.motion, self.save)
        # Przy dużym nachyleniu warstwy i poświata mogą wychodzić poza kartę.
        self.preview = Panel(bounds=EMPTY, clip_to_bounds=True)
        self.open_button = Button(
            "Otwórz…",
            bounds=EMPTY,
            variant=ButtonVariant.SECONDARY,
            font_size=15,
            text_align="center",
            accessible_name="Otwórz motyw w nowym oknie",
        )
        self.open_button.on("click", self.open_theme)
        self.preview.add(self.sky, self.card, self.brand, self.status, self.open_button)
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
        self.restore()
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

    def open_theme(self, _event=None):
        try:
            path = self.window.choose_open_file(extension="json", title="Otwórz motyw SwirUI")
            if not path:
                return None
            package = ThemePackage.load(path)
            editor = Aurora(self.app, self.app.renderer, package, artwork=self.artwork)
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
        slider = Slider(
            bounds=EMPTY, minimum=low, maximum=high, step=step, value=initial, accessible_name=title
        )

        def update(_event):
            value_label.text = f"{slider.value:g}{unit}".replace(".", ",")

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

    def load_controls(self, *, reset):
        with self.syncing_controls():
            if reset:
                self.light.checked = bool(self.source and self.source.default_theme == "light")
                self.separate.checked = self.designs[0] != self.designs[1]
            values = self.designs[self.light.checked]
            self.motion.checked = values["motion"]
            self.sync_sliders(self.fields)
            if reset or not self.linked:
                self.set_accent(self.colors[self.light.checked], sync_field=True)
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

    def apply_lighting(self, values):
        with self.syncing_controls():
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
        self.update_designs({key: value})
        if key == "kind":
            with self.syncing_controls():
                self.sync_sliders(("tint", "blur_radius"))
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
        with state_transaction():
            if accent is not None:
                if self.linked:
                    self.colors[not self.light.checked] = accent
                self.colors[self.light.checked] = accent
                self.set_accent(accent, sync_field=sync_field)
            if kind is not None and kind != self.material:
                self.edit("kind", kind)
            else:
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
            self.light_rows["glow_opacity"][0].text = (
                "Siła poświaty" if design["glow_radius"] else "Poświata · promień 0"
            )
            self.light_rows["grain_samples"][0].text = (
                "Ziarno akrylu" if self.material == "acrylic" else "Ziarno · tylko akryl"
            )
            for name, button in self.presets.items():
                selected = all(design[k] == v for k, v in LIGHTS[name].items())
                button.variant = ButtonVariant.PRIMARY if selected else ButtonVariant.SECONDARY
                button.accessible_description = "Wybrano" if selected else "Nie wybrano"
            for key in ("tilt_x", "tilt_y", "depth_spacing"):
                self.enable_slider(self.effect_rows[key][2], self.sliders[1][2].value > 0)
            self.card.theme = self.theme(self.light.checked)
            for material, button in self.kinds.items():
                selected = material == self.material
                button.variant = ButtonVariant.PRIMARY if selected else ButtonVariant.SECONDARY
                button.accessible_description = "Wybrano" if selected else "Nie wybrano"

    def restore(self, _event=None):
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
            self.brand.bounds = Rect(inset, 12 + 15 * room, left - 2 * inset - 110, 34)
            self.open_button.bounds = Rect(left - inset - 100, 12 + 15 * room, 100, 34)
            self.card.bounds = Rect(cx, cy, card_width, card_height)
            self.heading.font_size = 24 + 4 * room
            header_y = cy + 15 + 12 * room
            self.heading.bounds = Rect(cx + inset, header_y, inner - 164, 36 + 12 * room)
            self.update_heading()
            self.separate.bounds = Rect(cx + inset + inner - 155, header_y + 6 * room, 155, 36)
            self.caption.bounds = Rect(cx + inset, cy + 57 + 35 * room, inner, 25)
            self.name.bounds = Rect(cx + inset, cy + 86 + 38 * room, inner, 38 + 10 * room)
            self.motion.bounds = Rect(cx + inset, cy + 134 + 53 * room, inner, 36)
            self.save.bounds = Rect(cx + inset, cy + 181 + 59 * room, inner, 39 + 9 * room)
            self.status.bounds = Rect(inset, h - 37 - 19 * room, left - 2 * inset, 30)
            tab_width = (width - 12) / 3
            tab_y = top + 10 + 20 * room
            for i, (button, _) in enumerate(self.panels):
                button.bounds = Rect(x + i * (tab_width + 6), tab_y, tab_width, 34 + 10 * room)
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
            for rows, count in ((self.effect_rows, 6), (self.light_rows, 5)):
                for i, (title, value, slider, _) in enumerate(rows.values()):
                    row_y = start + i * (bottom - start) / count
                    title.bounds = Rect(x, row_y, width - 76, row_height)
                    value.bounds = Rect(x + width - 66, row_y, 66, row_height)
                    slider.bounds = Rect(x, row_y + row_height + 1, width, track_height)
            self.preset_title.bounds = Rect(x, bottom - gap, width, row_height)
            for i, button in enumerate(self.presets.values()):
                button.bounds = Rect(
                    x + i * (tab_width + 6),
                    bottom - gap + 23 + 11 * room,
                    tab_width,
                    28 + 12 * room,
                )
            self.light.bounds = Rect(x, bottom, width - 106, 34 + 4 * room)
            self.reset.bounds = Rect(x + width - 100, bottom, 100, 34 + 4 * room)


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
