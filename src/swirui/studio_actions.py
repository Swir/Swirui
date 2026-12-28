"""Lightweight navigation controls for the Windows Studio shell."""

from __future__ import annotations

from . import Button, ButtonVariant
from .rendering import Color, Rect, SceneNode, SceneNodeKind
from .theme import FUTURE_DARK


class StudioAction(Button):
    """Put a Windows system glyph and a caption in the same button hit target."""

    def __init__(
        self, text: str, glyph: str, *, quiet: bool = False, hint: str | None = None,
    ) -> None:
        self.glyph = glyph
        self.quiet = quiet
        super().__init__(
            text, bounds=Rect(0, 0, 0, 0), variant=ButtonVariant.SECONDARY,
            font_size=15, font_family="Segoe UI Semibold", padding=0, corner_radius=10,
            accessible_description=hint,
        )

    def _current_background(self) -> Color:
        if self.quiet and self.enabled and not (self.pressed or self.hovered or self.focused):
            theme = self.effective_theme or FUTURE_DARK
            if self.variant == ButtonVariant.PRIMARY:
                return theme.surface_color("selection")
            return Color(0, 0, 0, 0)
        return super()._current_background()

    def _content_bounds(self) -> Rect:
        box = super()._content_bounds()
        icon = self._icon_width()
        width = min(max(0, box.width - icon), self._natural_label_width())
        x = box.x + max(0, (box.width - width - icon) / 2) + icon
        return Rect(x, box.y, width, box.height)

    def _icon_width(self) -> float:
        return 25.0 if self.bounds.width >= self._natural_label_width() + 38 else 0.0

    def build_scene_node(self) -> SceneNode:
        node = super().build_scene_node()
        theme = self.effective_theme or FUTURE_DARK
        label = next((child for child in node.children if child.kind == SceneNodeKind.TEXT), None)
        if label is None:
            return node
        if self.quiet and self.enabled and not (self.pressed or self.hovered or self.focused):
            active = self.variant == ButtonVariant.PRIMARY
            label.fill = theme.text_color("text" if active else "muted")
        if self._icon_width():
            node.add(SceneNode(
                f"{self.key}:icon", SceneNodeKind.TEXT,
                Rect(label.bounds.x - 25, self.bounds.y + (self.bounds.height - 18) / 2, 20, 19),
                font_family="Segoe MDL2 Assets", text=self.glyph,
                font_size=16, fill=label.fill, hit_testable=False,
            ))
        return node
