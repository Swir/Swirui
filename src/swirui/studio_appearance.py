"""Live appearance shortcuts and material lighting on the Studio overview."""

from __future__ import annotations

from . import Button, ButtonVariant, Label, SurfaceStyle, ThemeSurface
from .core import Event
from .rendering import Color, CornerRadius, Glow, LinearGradient, Rect, SceneNode, SceneNodeKind
from .theme import FUTURE_DARK, Theme
from .widgets.base import _gradient_track_fill
from .widgets.surfaces import Panel

SWATCHES = (("Ice", "#62DEFF"), ("Mint", "#7FE0BF"), ("Violet", "#B6A0FF"),
            ("Rose", "#FF7ADE"), ("Amber", "#F3D083"), ("Coral", "#FF9DAF"))

EMPTY = Rect(0, 0, 0, 0)
BOLD = "Segoe UI Semibold"


class StudioHero(Panel):
    """A low-contrast background with two lights reflected by the fold."""

    def build_scene_node(self) -> SceneNode:
        theme = self.effective_theme or FUTURE_DARK
        b = self.bounds
        root = SceneNode(self.key, SceneNodeKind.GROUP, b, clip_to_bounds=True,
                         hit_testable=False, opacity=self.opacity, z_index=self.z_index)
        if not b.width or not b.height:
            return root
        surface = theme.surface_color("surface")
        accent = theme.decorative_color("accent")
        light = surface.r > .5
        reverse = Color.from_srgb_hex("#805BFA")
        gradient = (LinearGradient.from_srgb_hex("#F6FAFF", "#EBE8FF", "#C6DEFF", angle=22)
                    if light else LinearGradient.from_srgb_hex(
                        "#101F38", "#19234A", "#332D69", "#182B55", angle=15,
                    ))
        face = _gradient_track_fill(gradient, self.key + ":face", b, b, CornerRadius.uniform(22))
        face.z_index = 0
        root.children.append(face)
        if b.width > 500:
            for index, (x, y, color) in enumerate(((.68, .13, reverse), (.83, .86, accent))):
                spot = Rect(b.x + b.width * x - 2, b.y + b.height * y - 2, 4, 4)
                glow = Glow(color.with_alpha(.20 if not light else .12),
                            blur_radius=min(.27 * b.width, 1.21 * b.height))
                root.add(glow.to_scene_node(f"{self.key}:light:{index}", spot,
                                            corner_radius=CornerRadius.uniform(2)))
        return root


class AccentPanel(ThemeSurface):
    """Change the Studio accent using the same settings as the full editor."""

    def __init__(self) -> None:
        super().__init__(bounds=EMPTY, style=SurfaceStyle(elevation=2, border_opacity=.42))
        self.heading = Label("Theme accent", bounds=EMPTY, font_size=19,
                             font_family=BOLD, vertical_align="center")
        self.current = Label("", bounds=EMPTY, font_size=15, font_family="Consolas",
                             text_align="right", vertical_align="center")
        self.swatches = tuple(
            Button("", bounds=EMPTY, theme=FUTURE_DARK.with_accent(color), padding=0,
                   corner_radius=24, font_size=15, font_family="Segoe UI Symbol",
                   text_align="center", accessible_name=f"Apply {name} accent {color}")
            for name, color in SWATCHES
        )
        for swatch in self.swatches:
            swatch.on("click", self._choose)
        self.edit = Button("Edit theme", bounds=EMPTY, variant=ButtonVariant.SECONDARY,
                           font_family=BOLD, text_align="center", font_size=15)
        self.add(self.heading, self.current, *self.swatches, self.edit)
        self._sync(self.effective_theme or FUTURE_DARK)

    def _choose(self, event: Event) -> None:
        button = event.source
        if isinstance(button, Button) and button.theme:
            self.emit("choose_accent", color=button.theme.palette.accent)

    def _sync(self, theme: Theme) -> None:
        code = theme.palette.accent
        self.current.text = code
        for swatch, (name, color) in zip(self.swatches, SWATCHES, strict=True):
            selected = code == color
            swatch.text = "✓" if selected else ""
            swatch.accessible_name = (f"Current accent, {name} {color}" if selected
                                      else f"Apply {name} accent {color}")

    def on_theme_changed(self, previous: Theme | None, current: Theme | None) -> None:
        super().on_theme_changed(previous, current)
        if hasattr(self, "edit"):
            self._sync(current or FUTURE_DARK)

    def prepare_layout(self, viewport: Rect) -> None:
        b = self.bounds
        pad = 22 if b.width >= 340 else 16
        x, width = b.x + pad, max(0, b.width - 2 * pad)
        size = min(44, max(0, (width - 5 * 8) / 6))
        spacing = (width - size) / 5
        self.heading._set_layout_bounds(Rect(x, b.y + pad, max(0, width - 76), 28))
        self.current._set_layout_bounds(Rect(x + width - 71, b.y + pad + 2, 71, 24))
        for index, swatch in enumerate(self.swatches):
            swatch._set_layout_bounds(Rect(x + index * spacing, b.y + (b.height - size) / 2 - 5,
                                            size, size))
        self.edit._set_layout_bounds(Rect(x, b.bottom - pad - 42, width, 42))
