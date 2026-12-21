"""Minutnik z podglądem motywów. Uruchom przez python examples/aurora_focus.py [motyw.json]."""

import argparse
from contextlib import ExitStack
from math import ceil
from pathlib import Path
from time import monotonic

from aurora_light_studio import edge_shade
from aurora_theme_editor import fit_to_desktop, prism

import swirui as ui
from swirui.media import decode_image
from swirui.rendering import Color, GradientStop, Rect, WgpuRenderer
from swirui.widgets import Image, ImageFit

LAGUNA = Path(__file__).with_name("themes") / "laguna.swirui-theme.json"
BOX = Rect(0, 0, 1, 1)
SECONDARY = ui.ButtonVariant.SECONDARY


def button(text, variant=SECONDARY):
    return ui.Button(text, bounds=BOX, variant=variant, text_align="center", padding=5)


def has_pair(package):
    return (package.default_theme in ("dark", "light")
            and {"dark", "light"} <= package.themes.keys())


class FocusApp(ui.App):
    """The countdown and the selected material have independent lifetimes."""

    def __init__(self, path=LAGUNA, *, platform_backend=None, renderer=None):
        self.path = Path(path)
        self.package = ui.ThemePackage.load(self.path)
        super().__init__(
            "Skupienie", platform_backend=platform_backend, renderer=renderer or WgpuRenderer()
        )
        self.window = self.add_window(
            ui.Window(title="SwirUI · Skupienie", width=840, height=520,
                      min_width=600, min_height=300)
        )
        self.root = ui.Panel(bounds=BOX, theme=self.package.default)
        sky = decode_image(prism(), width=1350, height=1200)
        sky.register_frame(self.renderer, "prism")
        self.image = Image(
            "prism", pixel_width=sky.width, pixel_height=sky.height, bounds=BOX, fit=ImageFit.COVER
        )
        self.title = ui.Label(
            "SwirUI    /    Skupienie", bounds=BOX, font_size=21, color=Color(1, 1, 1)
        )
        self.note = ui.Label("", bounds=BOX, font_size=16, color=Color(1, 1, 1),
                             clip_to_bounds=True, min_font_size=13)
        self.open_button = button("Otwórz motyw…")
        self.refresh = button("Odśwież")
        self.open_button.on("click", self.open_theme)
        self.refresh.on("click", lambda _: self.load_theme(self.path, refresh=True))
        self.card = ui.ThemeSurface(bounds=BOX)
        self.top = edge_shade(self, top=True)
        self.bottom = edge_shade(self, top=False)
        self.root.add(self.image, self.card, self.top, self.bottom, self.title,
                      self.note, self.open_button, self.refresh)

        self.ring = ui.ProgressRing(
            bounds=BOX, value=100, thickness=10, segments=128, accessible_name="Pozostały czas"
        )
        self.time_label = ui.Label(
            "25:00", bounds=BOX, font_family="Consolas", font_size=50, text_align="center"
        )
        self.state = ui.Label("Czas na skupienie", bounds=BOX, font_size=28,
                              font_family="Segoe UI Semibold", min_font_size=18)
        self.card.add(self.ring, self.time_label, self.state)
        self.presets = {}
        for minutes in (5, 25, 50):
            preset = button(f"{minutes} min")
            preset.on("click", lambda _, m=minutes: self.reset(m))
            self.presets[minutes] = preset
            self.card.add(preset)
        self.play = button("Start", ui.ButtonVariant.PRIMARY)
        self.play.on("click", self.toggle)
        self.clear = button("Od nowa")
        self.clear.on("click", lambda _: self.reset(self.minutes))
        self.light = ui.Switch("Jasny wariant", checked=self.package.default_theme == "light",
                               bounds=BOX, font_size=15)
        self.light.on("changed", self.appearance)
        self.gradient = ui.Switch("Gradient", bounds=BOX, font_size=15,
                                  accessible_description="Wielokolorowy pierścień czasu")
        self.gradient.on("changed", self.recolor_ring)
        self.card.add(self.play, self.clear, self.light, self.gradient)
        self.appearance()
        self.note.text = f"Motyw    /    {self.package.name}"
        self.reset(25)
        self.layout()
        self.window.on("resized", self.layout)
        self.preferred_size = None
        self.detach_prepare = self.on("started", self.prepare)
        self.detach_fit = self.window.on("shown", self.first_show)
        self.window.on("closed", lambda _: self.detach_prepare())
        self.window.on("closed", lambda _: self.detach_fit())
        ui.mount(self.window, self.root)

    def prepare(self, _event):
        self.detach_prepare()
        # Fit the primary display before creating the GPU surface, but retain the
        # requested size until native placement reveals the actual display.
        self.preferred_size = self.window.width, self.window.height
        fit_to_desktop(self, self.window)

    def first_show(self, _event):
        self.detach_fit()
        fit_to_desktop(self, self.window, preferred=self.preferred_size)

    def appearance(self, _event=None):
        key = "light" if self.light.checked else "dark"
        paired = has_pair(self.package)
        if not paired and self.window.focused_component is self.light:
            self.window.focus_component(self.refresh)
        self.light.enabled = paired
        self.root.theme = self.package.themes[key] if paired else self.package.default
        self.recolor_ring()

    def recolor_ring(self, _event=None):
        if not self.gradient.checked:
            self.ring.sweep_stops = None
            return
        theme = self.root.theme
        accent = theme.surface_color("accent")
        # Match both ends at twelve o'clock. The clock reveals a fixed palette.
        self.ring.sweep_stops = (
            GradientStop(0, accent),
            GradientStop(.28, Color(.40, .15, 1.0)),
            GradientStop(.52, theme.surface_color("error")),
            GradientStop(.74, theme.surface_color("warning")),
            GradientStop(1, accent),
        )

    def open_theme(self, _event):
        try:
            path = self.window.choose_open_file(extension="json", title="Otwórz motyw SwirUI")
        except (OSError, NotImplementedError):
            self.note.text = "Nie można otworzyć okna wyboru pliku."
            return
        if path:
            self.load_theme(Path(path))

    def load_theme(self, path, *, refresh=False):
        # Keep the previous file and appearance if an editor is still writing the new JSON.
        try:
            package = ui.ThemePackage.load(path)
        except (OSError, ValueError):
            self.note.text = "Nie można wczytać motywu. Sprawdź plik JSON."
            return
        with ui.state_transaction():
            self.path, self.package = path, package
            preserve = refresh and self.light.enabled and has_pair(package)
            light = self.light.checked if preserve else package.default_theme == "light"
            if light != self.light.checked:
                # The changed listener already applies the new package and gradient.
                self.light.checked = light
            else:
                self.appearance()
            self.note.text = f"Motyw    /    {package.name}"

    def reset(self, minutes):
        with ui.state_transaction():
            self.minutes = minutes
            self.left = minutes * 60
            self.deadline = self.previous = None
            for length, preset in self.presets.items():
                selected = length == minutes
                preset.variant = ui.ButtonVariant.PRIMARY if selected else SECONDARY
                preset.accessible_description = "Wybrano" if selected else "Nie wybrano"
            self.state.text = "Czas na skupienie"
            self.play.text = "Start"
            self.update_time()

    def toggle(self, _event):
        with ui.state_transaction():
            if self.deadline is None:
                if self.left <= 0:
                    self.reset(self.minutes)
                self.deadline = monotonic() + self.left
                self.play.text = "Pauza"
                self.state.text = "Sesja trwa"
            else:
                self.update_time()
                if self.left > 0:
                    self.deadline = None
                    self.play.text = "Wznów"
                    self.state.text = "Pauza"

    def update_time(self):
        if self.deadline is not None:
            self.left = max(0.0, self.deadline - monotonic())
        seconds = ceil(self.left)
        if seconds == self.previous:
            return
        self.previous = seconds
        with ui.state_transaction():
            self.time_label.text = f"{seconds // 60:02}:{seconds % 60:02}"
            self.ring.value = seconds * 100 / (self.minutes * 60)
            if seconds == 0:
                self.deadline = None
                self.play.text = "Jeszcze raz"
                self.state.text = "Koniec sesji"

    def process_events(self):
        # Recompute from a monotonic deadline, including after a modal file dialog.
        if self.deadline is not None:
            self.update_time()
        return super().process_events()

    def layout(self, _event=None):
        w, h = self.window.width, self.window.height
        room = min(1, max(0, (h - 300) / 190))
        margin = round(18 + 14 * room)
        width = min(676, w - 2 * margin)
        height = round(214 + 104 * room)
        x, y = (w - width) / 2, (h - height) / 2 + 3
        right = x + width - 312
        cx, cy = (x + right) / 2, y + height / 2
        diameter = min(240, height - 32, right - x - 54)
        size = min(52, int(diameter / 4.6))
        control_height = round(34 + 10 * room)
        with ui.state_transaction():
            self.root.bounds = self.image.bounds = Rect(0, 0, w, h)
            self.top.bounds = Rect(0, 0, w, y)
            self.bottom.bounds = Rect(0, y + height, w, h - y - height)
            self.top.opacity = self.bottom.opacity = 1.0 - .34 * room
            self.title.bounds = Rect(margin, margin - 14, w - 330, 34)
            self.open_button.bounds = Rect(w - margin - 254, margin - 14, 144, 34)
            self.refresh.bounds = Rect(w - margin - 100, margin - 14, 100, 34)
            self.note.bounds = Rect(margin, h - margin - 18, w - 2 * margin, 32)
            self.card.bounds = Rect(x, y, width, height)
            self.ring.bounds = Rect(cx - diameter / 2, cy - diameter / 2, diameter, diameter)
            self.time_label.font_size = size
            # Keep the optical baseline of the Consolas digits on the dial.
            self.time_label.bounds = Rect(self.ring.bounds.x, cy - .56 * size, diameter, 72)
            self.state.font_size = round(23 + 5 * room)
            self.state.bounds = Rect(right, y + 9 + 22 * room, 280, 42)
            for i, preset in enumerate(self.presets.values()):
                preset.bounds = Rect(right + 94 * i, y + 57 + 36 * room, 86, control_height)
            actions = y + 106 + 51 * room
            self.play.bounds = Rect(right, actions, 148, control_height + 4)
            self.clear.bounds = Rect(right + 158, actions, 116, control_height + 4)
            switches = y + 159 + 70 * room
            self.light.bounds = Rect(right, switches, 148, 36)
            self.gradient.bounds = Rect(right + 158, switches, 116, 36)

    def show(self):
        with ExitStack() as cleanup:
            cleanup.callback(self.stop)
            clock = ui.AnimationController(self, self.window)
            cleanup.callback(clock.dispose)
            feedback = ui.SurfaceInteraction(clock, self.card, tilt_degrees=10)
            cleanup.callback(feedback.dispose)
            return self.run()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("theme", nargs="?", type=Path, default=LAGUNA)
    args = parser.parse_args()
    try:
        app = FocusApp(args.theme)
    except (OSError, ValueError) as error:
        parser.error(f"Nie można otworzyć motywu. {error}")
    return app.show()


if __name__ == "__main__":
    raise SystemExit(main())
