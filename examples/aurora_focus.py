"""A focus timer with live language switching and theme previews."""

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
MESSAGES = {
    "en": {
        "focus": "Focus",
        "language": "Language",
        "open": "Open theme…",
        "refresh": "Refresh",
        "dialog": "Open SwirUI theme",
        "dialog_error": "Could not open the file picker.",
        "load_error": "Could not load the theme. Check the JSON file.",
        "startup_error": "Could not open the theme. {error}",
        "theme": "Theme    /    {name}",
        "light": "Light theme",
        "variant": "Theme variant",
        "variant_help": "Left and Right change variants. Home and End select the first or last.",
        "gradient": "Gradient",
        "ring_description": "Multicolored timer ring",
        "remaining": "Time remaining",
        "selected": "Selected",
        "unselected": "Not selected",
        "reset": "Reset",
        "ready": "Time to focus",
        "ready_action": "Start",
        "running": "In progress",
        "running_action": "Pause",
        "paused": "Paused",
        "paused_action": "Resume",
        "finished": "Session complete",
        "finished_action": "Start again",
    },
    "pl": {
        "focus": "Skupienie",
        "language": "Język",
        "open": "Otwórz motyw…",
        "refresh": "Odśwież",
        "dialog": "Otwórz motyw SwirUI",
        "dialog_error": "Nie można otworzyć okna wyboru pliku.",
        "load_error": "Nie można wczytać motywu. Sprawdź plik JSON.",
        "startup_error": "Nie można otworzyć motywu. {error}",
        "theme": "Motyw    /    {name}",
        "light": "Jasny wariant",
        "variant": "Wariant motywu",
        "variant_help": "Lewo i prawo zmieniają wariant. Home i End wybierają pierwszy i ostatni.",
        "gradient": "Gradient",
        "ring_description": "Wielokolorowy pierścień czasu",
        "remaining": "Pozostały czas",
        "selected": "Wybrano",
        "unselected": "Nie wybrano",
        "reset": "Od nowa",
        "ready": "Czas na skupienie",
        "ready_action": "Start",
        "running": "Sesja trwa",
        "running_action": "Pauza",
        "paused": "Pauza",
        "paused_action": "Wznów",
        "finished": "Koniec sesji",
        "finished_action": "Jeszcze raz",
    },
}


def button(text, variant=SECONDARY):
    return ui.Button(text, bounds=BOX, variant=variant, text_align="center", padding=5)


def has_pair(package):
    return package.themes.keys() == {"dark", "light"}


class FocusApp(ui.App):
    """The countdown and the selected material have independent lifetimes."""

    def __init__(self, path=LAGUNA, *, language="en", platform_backend=None, renderer=None):
        self.path = Path(path)
        self.package = ui.ThemePackage.load(self.path)
        self.strings = ui.Translations(MESSAGES, language=language, fallback="en")
        super().__init__(
            self.strings.text("focus"), platform_backend=platform_backend,
            renderer=renderer or WgpuRenderer()
        )
        self.window = self.add_window(
            ui.Window(title=f"SwirUI · {self.name}", width=840, height=520,
                      min_width=600, min_height=300)
        )
        self.root = ui.Panel(bounds=BOX, theme=self.package.default)
        sky = decode_image(prism(), width=1350, height=1200)
        sky.register_frame(self.renderer, "prism")
        self.image = Image(
            "prism", pixel_width=sky.width, pixel_height=sky.height, bounds=BOX, fit=ImageFit.COVER
        )
        self.title = ui.Label("", bounds=BOX, font_size=21, color=Color(1, 1, 1))
        self.note = ui.Label("", bounds=BOX, font_size=16, color=Color(1, 1, 1),
                             clip_to_bounds=True, min_font_size=13, vertical_align="center")
        self.animations = ui.AnimationController(self, self.window)
        self.theme_controller = None
        self.language_switch = ui.SegmentedControl(
            tuple(code.upper() for code in self.strings.languages), bounds=BOX,
            selected_index=self.strings.languages.index(language), animations=self.animations,
            accessible_name=self.strings.text("language"),
        )
        self.language_switch.on("changed", self.change_language)
        self.open_button = button("")
        self.refresh = button("")
        self.open_button.on("click", self.open_theme)
        self.refresh.on("click", lambda _: self.load_theme(self.path, refresh=True))
        self.card = ui.ThemeSurface(bounds=BOX)
        self.top = edge_shade(self, top=True)
        self.bottom = edge_shade(self, top=False)
        self.root.add(self.image, self.card, self.top, self.bottom, self.title,
                      self.note, self.open_button, self.refresh, self.language_switch)

        self.ring = ui.ProgressRing(
            bounds=BOX, value=100, thickness=10, segments=128,
            smooth_sweep=True, track_opacity=.12,
        )
        self.time_label = ui.Label(
            "25:00", bounds=BOX, font_family="Consolas", font_size=50, text_align="center"
        )
        self.state = ui.Label("", bounds=BOX, font_size=28,
                              font_family="Segoe UI Semibold", min_font_size=18)
        self.card.add(self.ring, self.time_label, self.state)
        self.presets = {}
        for minutes in (5, 25, 50):
            preset = button(f"{minutes} min")
            preset.on("click", lambda _, m=minutes: self.reset(m))
            self.presets[minutes] = preset
            self.card.add(preset)
        self.play = button("", ui.ButtonVariant.PRIMARY)
        self.play.on("click", self.toggle)
        self.clear = button("")
        self.clear.on("click", lambda _: self.reset(self.minutes))
        self.light = ui.Switch("", bounds=BOX, font_size=15)
        self.light.on("changed", self.appearance)
        self.variant_picker = ui.ThemePicker(self.package, bounds=BOX)
        self.variant_picker.on("changed", self.appearance)
        self.gradient = ui.Switch("", bounds=BOX, font_size=15)
        self.gradient.on("changed", self.recolor_ring)
        self.card.add(self.play, self.clear, self.light, self.variant_picker, self.gradient)
        self.configure_variants(self.package.default_theme)
        self.note_key = "theme"
        self.reset(25)
        detach_language = self.strings.subscribe(self.translate, immediate=True)
        self.layout()
        self.window.on("resized", self.layout)
        self.preferred_size = None
        self.detach_prepare = self.on("started", self.prepare)
        self.detach_fit = self.window.on("shown", self.first_show)
        self.window.on("closed", lambda _: self.detach_prepare())
        self.window.on("closed", lambda _: self.detach_fit())
        self.window.on("closed", lambda _: detach_language())
        self.window.on("closed", lambda _: self.animations.dispose())
        ui.mount(self.window, self.root)

    def change_language(self, _event):
        self.strings.language = self.strings.languages[self.language_switch.selected_index]

    def translate(self, language):
        text = self.strings.text
        with ui.state_transaction():
            self.name = text("focus")
            self.window.set_title(f"SwirUI · {self.name}")
            self.title.text = f"SwirUI    /    {self.name}"
            self.language_switch.selected_index = self.strings.languages.index(language)
            self.language_switch.accessible_name = text("language")
            self.open_button.text = text("open")
            self.refresh.text = text("refresh")
            self.clear.text = text("reset")
            self.light.text = text("light")
            self.variant_picker.accessible_name = text("variant")
            self.variant_picker.accessible_description = text("variant_help")
            self.gradient.text = text("gradient")
            self.gradient.accessible_description = text("ring_description")
            self.ring.accessible_name = text("remaining")
            self.show_note(self.note_key)
            self.update_presets()
            self.set_phase(self.phase)

    def show_note(self, key):
        self.note_key = key
        values = {"name": self.package.name} if key == "theme" else {}
        self.note.text = self.strings.text(key, **values)

    def set_phase(self, phase):
        # A pause can occur before the first tick. Keep its meaning independent of the clock.
        self.phase = phase
        self.state.text = self.strings.text(phase)
        self.play.text = self.strings.text(f"{phase}_action")

    def update_presets(self):
        for length, preset in self.presets.items():
            selected = length == self.minutes
            preset.variant = ui.ButtonVariant.PRIMARY if selected else SECONDARY
            preset.accessible_description = self.strings.text(
                "selected" if selected else "unselected"
            )

    def prepare(self, _event):
        self.detach_prepare()
        # Fit the primary display before creating the GPU surface, but retain the
        # requested size until native placement reveals the actual display.
        self.preferred_size = self.window.width, self.window.height
        fit_to_desktop(self, self.window)

    def first_show(self, _event):
        self.detach_fit()
        fit_to_desktop(self, self.window, preferred=self.preferred_size)

    def variant_key(self):
        if has_pair(self.package):
            return "light" if self.light.checked else "dark"
        return self.variant_picker.selected_key

    def configure_variants(self, key):
        paired = has_pair(self.package)
        custom = not paired and len(self.package.themes) > 1
        focused = self.window.focused_component
        self.variant_picker.visible = custom
        self.light.visible = not custom
        self.light.enabled = paired
        # Both setters can emit changed. Apply the new palette and ring together once.
        self.syncing_variants = True
        try:
            self.variant_picker.set_package(self.package, selected_key=key)
            self.light.checked = key == "light"
        finally:
            self.syncing_variants = False
        self.appearance()
        if focused in (self.light, self.variant_picker) and not self.window.can_focus(focused):
            active = self.variant_picker if custom else self.light
            self.window.focus_component(active if self.window.can_focus(active) else self.refresh)

    def enable_theme_motion(self):
        """Share the controls' animation clock with live palette changes."""
        if self.theme_controller is None:
            self.theme_controller = ui.ThemeController(
                self.window, animations=self.animations, override_theme=self.root.theme,
            )
            self.root.on("theme_changed", self._follow_theme)
            self.window.on("closed", self._close_theme_motion)
        return self.theme_controller

    def _follow_theme(self, _event):
        # Sample the displayed palette once, within the root's theme transaction.
        if self.gradient.checked:
            self.recolor_ring()

    def _close_theme_motion(self, _event=None):
        controller = self.theme_controller
        if controller is not None:
            self.theme_controller = None
            self.root.off("theme_changed", self._follow_theme)
            self.window.off("closed", self._close_theme_motion)
            controller.close()

    def appearance(self, _event=None):
        if self.syncing_variants:
            return
        target = self.package.themes[self.variant_key()]
        if self.theme_controller is not None:
            self.theme_controller.override_theme = target
        else:
            self.root.theme = target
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
            GradientStop(.52, theme.decorative_color("error")),
            GradientStop(.74, theme.decorative_color("warning")),
            GradientStop(1, accent),
        )

    def open_theme(self, _event):
        try:
            path = self.window.choose_open_file(extension="json", title=self.strings.text("dialog"))
        except (OSError, NotImplementedError):
            self.show_note("dialog_error")
            return
        if path:
            self.load_theme(Path(path))

    def load_theme(self, path, *, refresh=False):
        # Keep the previous file and appearance if an editor is still writing the new JSON.
        try:
            package = ui.ThemePackage.load(path)
        except (OSError, ValueError):
            self.show_note("load_error")
            return
        with ui.state_transaction():
            key = self.variant_key()
            # Enter a newly authored collection at its default. On later refreshes,
            # keep the chosen key even if the variants have been reordered.
            if (not refresh or key not in package.themes
                    or (has_pair(self.package) and not has_pair(package))):
                key = package.default_theme
            self.path, self.package = path, package
            self.configure_variants(key)
            self.show_note("theme")

    def reset(self, minutes):
        with ui.state_transaction():
            self.minutes = minutes
            self.left = minutes * 60
            self.deadline = self.previous = None
            self.update_presets()
            self.set_phase("ready")
            self.update_time()

    def toggle(self, _event):
        with ui.state_transaction():
            if self.deadline is None:
                if self.left <= 0:
                    self.reset(self.minutes)
                self.deadline = monotonic() + self.left
                self.set_phase("running")
            else:
                self.update_time()
                if self.left > 0:
                    self.deadline = None
                    self.set_phase("paused")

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
                self.set_phase("finished")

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
            footer = h - margin - 18
            self.note.bounds = Rect(margin, footer, w - 2 * margin - 124, 32)
            self.language_switch.bounds = Rect(w - margin - 112, footer, 112, 32)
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
            self.light.bounds = self.variant_picker.bounds = Rect(right, switches, 148, 36)
            self.gradient.bounds = Rect(right + 158, switches, 116, 36)

    def show(self):
        with ExitStack() as cleanup:
            cleanup.callback(self.stop)
            cleanup.callback(self.animations.dispose)
            self.enable_theme_motion()
            cleanup.callback(self._close_theme_motion)
            feedback = ui.SurfaceInteraction(self.animations, self.card, tilt_degrees=10)
            cleanup.callback(feedback.dispose)
            return self.run()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("theme", nargs="?", type=Path, default=LAGUNA)
    parser.add_argument("--lang", choices=tuple(MESSAGES), default="en", help="Initial language")
    args = parser.parse_args()
    try:
        app = FocusApp(args.theme, language=args.lang)
    except (OSError, ValueError) as error:
        strings = ui.Translations(MESSAGES, language=args.lang, fallback="en")
        parser.error(strings.text("startup_error", error=str(error)))
    return app.show()


if __name__ == "__main__":
    raise SystemExit(main())
