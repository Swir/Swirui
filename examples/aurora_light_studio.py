"""Studio światła. Porównaj trzy ustawienia i otwórz własny wariant w Aurorze."""

from colorsys import hsv_to_rgb, rgb_to_hsv
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from functools import lru_cache
from math import cos, sin, tau
from random import Random

from aurora_theme_editor import LIGHTS, PANEL, Aurora, editable_themes, fit_to_desktop, night_sky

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


def rzezba(n, accent=None):
    """Rysuj kolejne przekroje wstęgi w układzie biegunowym."""
    if accent is None:
        light, _, _, deep = PALETY[n]
    else:
        color = Color.from_hex(accent)
        hue, sat, value = rgb_to_hsv(color.r, color.g, color.b)
        light = accent[:7]
        shadow = hsv_to_rgb((hue + 0.12) % 1, min(1, sat * 1.7), value * 0.72)
        deep = "#" + "".join(f"{round(channel * 255):02X}" for channel in shadow)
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


def edge_shade(app, *, top):
    """Fade the glow under the toolbar without darkening the cards themselves."""
    edge, clear = (0, 1) if top else (1, 0)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="2" height="128">
    <defs><linearGradient id="fade" x1="0" x2="0" y1="{edge}" y2="{clear}">
    <stop stop-color="#0C1328" stop-opacity=".92"/>
    <stop offset=".64" stop-color="#0C1328" stop-opacity=".85"/>
    <stop offset="1" stop-color="#0C1328" stop-opacity="0"/>
    </linearGradient></defs><rect width="2" height="128" fill="url(#fade)"/></svg>"""
    shade = image(app, f"studio-edge-{edge}", decode_image(svg.encode(), width=2, height=128))
    shade.fit = ImageFit.FILL
    return shade


@lru_cache(maxsize=6)
def gallery_theme(number, light):
    """Prepare the six immutable palettes once, outside the slider's hot path."""
    night, face, day, _ = PALETY[number]
    source = ui.FUTURE_LIGHT if light else ui.FUTURE_DARK
    palette = replace(
        source.palette,
        surface="#F8F7FF" if light else face,
        border="#B4B5D8" if light else ("#9F7465", "#3E8C94", "#856AAF")[number],
    )
    style = ui.SurfaceStyle(
        kind="acrylic" if light else "glass",
        blur_radius=24 if light else 32,
        grain_samples=88 if light else 64,
        elevation=14 if light else 18,
        tilt_x=10,
        tilt_y=-10,
        depth_layers=3,
        depth_spacing=5,
        tint_opacity=0.95 if light else 0.89,
    )
    return replace(source, palette=palette, control_radius=22, surface_style=style).with_accent(
        day if light else night
    )


class Karta:
    def __init__(self, app, number, name):
        self.app, self.number, self.name = app, number, name
        self.values = LIGHTS[name]
        self.surface = ui.ThemeSurface(bounds=BOX)
        self.gallery_level = self.values["glow_opacity"]
        self.syncing = False
        self.index = ui.Label("", bounds=BOX, font_size=14, min_font_size=12)
        self.art = image(app, name, rzezba(number))
        self.name_label = ui.Label(
            name, bounds=BOX, font_size=33, min_font_size=20, font_family="Segoe UI Semibold"
        )
        self.caption = ui.Label("Poświata", bounds=BOX, font_size=15)
        self.level = ui.Label("", bounds=BOX, font_size=15, min_font_size=12, text_align="right")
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
        self.slider.on("changed", self.change_glow)

    def change_glow(self, _):
        if self.syncing:
            return
        if self.app.source is None:
            self.gallery_level = self.slider.value
        elif not self.app.original.checked:
            self.levels[self.app.light.checked] = self.slider.value
        self.refresh()

    def preview(self, light):
        if self.app.source is None:
            base = gallery_theme(1 if self.app.same.checked else self.number, light)
            level = self.gallery_level
        else:
            base = self.app.source.themes["light" if light else "dark"]
            if self.app.original.checked:
                return base
            level = self.levels[light]
        style = replace(
            base.surface_style,
            glow_radius=self.values["glow_radius"],
            glow_opacity=level / 100,
            border_width=self.values["border_width"],
            border_opacity=self.values["border_opacity"] / 100,
        )
        return replace(base, surface_style=style)

    def package(self):
        light = self.app.light.checked
        key = "light" if light else "dark"
        source = self.app.source
        if source is not None:
            return replace(
                source, themes={**source.themes, key: self.preview(light)}, default_theme=key
            )
        return ui.ThemePackage(
            self.name, {"dark": self.preview(False), "light": self.preview(True)}, key
        )

    def refresh(self):
        light = self.app.light.checked
        custom = self.app.source is not None
        original = custom and self.app.original.checked
        theme = self.preview(light)
        style = theme.surface_style
        percent = style.glow_opacity * 100
        with ui.state_transaction():
            self.surface.theme = theme
            if self.slider.value != round(percent):
                self.syncing = True
                try:
                    self.slider.value = percent
                finally:
                    self.syncing = False
            if original and self.app.window.focused_component is self.slider:
                self.app.window.focus_component(self.app.original)
            self.slider.enabled = not original
            mark = "≈" if abs(self.slider.value - percent) > 1e-9 else ""
            self.level.text = f"{mark}{self.slider.value:g}%"
            self.slider.accessible_value_text = self.level.text
            self.index.text = f"0{self.number + 1}    /    {style.glow_radius:g} px".replace(
                ".", ","
            )
            self.name_label.text = "Oryginał" if original else self.name
            self.edit.accessible_name = f"Edytuj w Aurorze motyw {self.name_label.text}"
            if custom:
                self.art.resource_id = self.app.art_keys[light]
            else:
                self.art.resource_id = "Łuna" if self.app.same.checked else self.name

    def layout(self, x, y, width, h, room):
        # A tall, narrow window still needs a full line for the edit action.
        pad = min(14 + 12 * room, (width - 150) / 2)
        self.surface.bounds = Rect(x, y, width, h)
        if h < 276:
            self.art.bounds = Rect(x + 7, y + 27, width - 14, h - 147)
            x += pad
            width -= 2 * pad
            self.index.bounds = Rect(x, y + 6, width, 20)
            self.name_label.font_size = 21
            self.name_label.bounds = Rect(x, y + h - 120, width, 28)
            self.caption.bounds = Rect(x, y + h - 91, width - 48, 20)
            self.level.bounds = Rect(x + width - 44, y + h - 91, 44, 20)
            self.slider.bounds = Rect(x, y + h - 70, width, 22)
            self.edit.bounds = Rect(x, y + h - 42, width, 32)
            return
        self.art.bounds = Rect(x + 7, y + 33 + 10 * room, width - 14, h - 208 - 78 * room)
        x += pad
        width -= 2 * pad
        self.index.bounds = Rect(x, y + pad - 2, width, 20)
        self.name_label.font_size = 24 + 10 * room
        self.name_label.bounds = Rect(x, y + h - 175 - 78 * room, width, 42 + 14 * room)
        top = y + h - 123 - 54 * room
        self.caption.bounds = Rect(x, top, width - 48, 22)
        self.level.bounds = Rect(x + width - 44, top, 44, 22)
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
                min_width=600,
                min_height=280,
            )
        )
        self.artwork = None
        self.backdrops = {}
        self.root = ui.Panel(bounds=BOX, theme=PANEL)
        self.back = image(self, "noc", tlo())
        self.back.fit = ImageFit.COVER
        self.back.z_index = -2
        self.title = ui.Label(
            "SwirUI    /    Studio światła",
            bounds=BOX,
            font_size=23,
            min_font_size=16,
            font_family="Segoe UI Semibold",
        )
        self.source = None
        self.art_slot = 0
        self.gallery_light = False
        self.updating_controls = False
        self.note = ui.Label(
            self.tip,
            bounds=BOX,
            font_size=14,
            color=Color.from_hex("#BDCCE7"),
            min_font_size=12,
            clip_to_bounds=True,
        )
        self.same = ui.Switch("Wspólny kolor", bounds=BOX, font_size=15)
        self.original = ui.Switch("Pokaż oryginał", bounds=BOX, font_size=15)
        self.open_button = ui.Button(
            "Otwórz motyw…", bounds=BOX, text_align="center", font_size=15, padding=4
        )
        self.gallery_button = ui.Button(
            "Galeria",
            bounds=BOX,
            text_align="center",
            font_size=15,
            padding=4,
            variant=ui.ButtonVariant.SECONDARY,
        )
        self.original.visible = self.gallery_button.visible = False
        self.light = ui.Switch("Jasny wariant", bounds=BOX, font_size=15)
        # Keep the toolbar above the glow without changing keyboard traversal order.
        self.preview = ui.Panel(bounds=BOX, background=Color(0, 0, 0, 0), z_index=-1)
        self.cards = [Karta(self, i, name) for i, name in enumerate(LIGHTS)]
        self.preview.add(*(c.surface for c in self.cards))
        self.top_shade = edge_shade(self, top=True)
        self.bottom_shade = edge_shade(self, top=False)
        self.preview.add(self.top_shade, self.bottom_shade)
        self.root.add(
            self.back,
            self.title,
            self.same,
            self.original,
            self.light,
            self.preview,
            self.note,
            self.gallery_button,
            self.open_button,
        )
        self.open_button.on("click", self.open_theme)
        self.gallery_button.on("click", self.show_gallery)
        self.original.on("changed", self.refresh)
        self.light.on("changed", self.refresh)
        self.same.on("changed", self.refresh)
        self.refresh()
        self.layout()
        self.window.on("resized", self.layout)
        self.preferred_size = None
        self.detach_prepare = self.on("started", self.prepare)
        self.detach_fit = self.window.on("shown", self.first_show)
        self.window.on("closed", lambda _: self.detach_prepare())
        self.window.on("closed", lambda _: self.detach_fit())
        ui.mount(self.window, self.root)

    @property
    def tip(self):
        if self.source is None:
            return "Porównaj światło lub wczytaj własny motyw."
        name = " ".join(self.source.name.split())
        compact = self.note.bounds.width < 465
        limit = 12 if compact else 21
        if len(name) > limit:
            name = name[: limit - 1] + "…"
        if self.original.checked:
            return f"{name}    /    Oryginał"
        variant = "jasny" if self.light.checked else "ciemny"
        if compact:
            return f"{name}  /  Wariant {variant}"
        return f"{name}    /    Edytujesz tylko wariant {variant}"

    def open_theme(self, _):
        try:
            path = self.window.choose_open_file(extension="json", title="Otwórz motyw SwirUI")
            if not path:
                return
            package = ui.ThemePackage.load(path)
            variants = editable_themes(package)
            # Upload both accents before changing the draft. Alternate two sets of keys
            # so a failed second upload cannot change the picture on the active cards.
            slot = 1 - self.art_slot
            keys = (f"studio-{slot}-dark", f"studio-{slot}-light")
            for key, theme in zip(keys, variants, strict=True):
                rzezba(3, theme.palette.accent).register_frame(self.renderer, key)
        except (OSError, NotImplementedError):
            self.note.text = "Nie można otworzyć pliku motywu."
            return
        except ValueError:
            self.note.text = "Nieobsługiwany motyw. Sprawdź JSON."
            return
        except RuntimeError:
            self.note.text = "Błąd ilustracji. Spróbuj ponownie."
            return

        with self.update_controls():
            if self.source is None:
                self.gallery_light = self.light.checked
            self.source = package
            self.art_slot, self.art_keys = slot, keys
            for card in self.cards:
                card.levels = [card.values["glow_opacity"]] * 2
            self.original.visible = self.gallery_button.visible = True
            if self.window.focused_component is self.same:
                self.window.focus_component(self.original)
            self.same.visible = False
            self.original.checked = False
            self.light.checked = package.default_theme == "light"

    def show_gallery(self, _):
        if self.source is None:
            return
        with self.update_controls():
            self.source = None
            if self.window.focused_component in (self.original, self.gallery_button):
                self.window.focus_component(self.open_button)
            self.original.visible = self.gallery_button.visible = False
            self.same.visible = True
            self.light.checked = self.gallery_light

    @contextmanager
    def update_controls(self):
        # Switch listeners run synchronously. Publish only the completed mode.
        with ui.state_transaction():
            self.updating_controls = True
            try:
                yield
            finally:
                self.updating_controls = False
            self.refresh()

    def refresh(self, _=None):
        if self.updating_controls:
            return
        with ui.state_transaction():
            # A toolbar mode change can happen during a drag. Its old anchor
            # belongs to the previous design, not the newly displayed one.
            captured = self.window.pointer_capture_component
            if captured is not None and any(captured is card.slider for card in self.cards):
                self.window.release_pointer_capture(captured)
            for card in self.cards:
                card.refresh()
            self.note.text = self.tip

    def prepare(self, _):
        self.detach_prepare()
        # Fit the primary work area before creating the client and GPU surface.
        # Remember the requested size in case placement uses a larger display.
        self.preferred_size = self.window.width, self.window.height
        fit_to_desktop(self, self.window)

    def first_show(self, _):
        self.detach_fit()
        fit_to_desktop(self, self.window, preferred=self.preferred_size)

    def open_editor(self, package):
        editor = None
        try:
            if self.artwork is None:
                artwork = night_sky()
                artwork.register_frame(self.renderer, "aurora")
                self.artwork = artwork
            editor = Aurora(
                self, self.renderer, package, artwork=self.artwork, backdrops=self.backdrops
            )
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
        room = min(1, max(0, (h - 380) / 300))
        short = h < 380
        width = min(340, w * 0.275)
        pad = min(64, w * 0.044)
        # Leave space for the 64 px halo above and below full-size cards.
        height = min(h - 86, 276 + 166 * room)
        y = (h - height) / 2 + (0 if short else 3 * (1 - room))
        spacing = min(440, (w - 2 * pad - width) / 2)
        with ui.state_transaction():
            self.root.bounds = self.back.bounds = Rect(0, 0, w, h)
            top = 37 if short else 43 + 18 * room
            footer = h - 37 if short else h - 41 - 20 * room
            self.preview.bounds = Rect(0, top, w, footer - top)
            self.top_shade.bounds = Rect(0, 0, w, y)
            self.bottom_shade.bounds = Rect(0, y + height, w, h - y - height)
            for shade in (self.top_shade, self.bottom_shade):
                shade.opacity = min(1, max(0, (120 - shade.bounds.height) / 42))
                shade.visible = shade.opacity > 0
            self.title.text = "Studio światła" if w < 650 else "SwirUI    /    Studio światła"
            self.title.font_size = 19 + 4 * room
            header = 3 if short else 6 + 18 * room
            line = 32 if short else 36
            self.title.bounds = Rect(pad, header, w - 2 * pad - 348, line)
            self.same.bounds = self.original.bounds = Rect(w - pad - 334, header, 164, line)
            self.light.bounds = Rect(w - pad - 154, header, 156, line)
            showing_tip = self.note.text == self.tip
            self.note.bounds = Rect(pad, footer + 6, w - 2 * pad - 270, 25)
            if showing_tip:
                self.note.text = self.tip
            self.open_button.bounds = Rect(w - pad - 146, footer, 146, line)
            self.gallery_button.bounds = Rect(w - pad - 250, footer, 94, line)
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
