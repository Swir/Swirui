"""Retained button widgets with routed pointer and keyboard interaction."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from swirui.animation import AnimationController, _SettlingTween, ease_out_cubic
from swirui.core import AccessibilityRole, Event, state_transaction
from swirui.rendering.geometry import (
    Color,
    CornerRadius,
    Rect,
    Size,
    linear_contrast_ratio,
    mix_linear_colors,
)
from swirui.rendering.gradients import GradientStop, LinearGradient, _GradientFace
from swirui.rendering.scene import SceneNode, SceneNodeKind
from swirui.theme import DEFAULT_THEME, ButtonVariant, Theme

from .base import ThemeStyle, _gradient_track_fill
from .measurement import TextAlign, measure_text_block, validate_text_align
from .pressable import _PressableWidget

if TYPE_CHECKING:
    from swirui.window import Window

ButtonTextAlign = TextAlign

_DEFAULT_BACKGROUND = Color.from_hex("#087FCE")
_DEFAULT_HOVER_BACKGROUND = Color.from_hex("#0A98F0")
_DEFAULT_PRESSED_BACKGROUND = Color.from_hex("#0567A8")
_DEFAULT_FOCUSED_BACKGROUND = Color.from_hex("#149FEF")
_DEFAULT_DISABLED_BACKGROUND = Color.from_hex("#33424C")
_DEFAULT_FOREGROUND = Color.from_hex("#F4FAFF")
_BLACK = Color(0, 0, 0)
_WHITE = Color(1, 1, 1)


def _label_interval(
    gradient: LinearGradient, bounds: Rect, label: Rect, scale: float,
) -> tuple[float, float]:
    """Project the text box onto the gradient in normalized face coordinates."""
    start, end = gradient.start, gradient.end
    dx, dy = end.x - start.x, end.y - start.y
    length_sq = dx * dx + dy * dy
    if not math.isfinite(length_sq) or length_sq == 0:
        return 0., 1.
    # Include both faces so a keyboard focus ring cannot switch the label color.
    # The text clip rounds to a physical pixel. The portable path samples the
    # midpoint of each of 64 bands, which can extend just beyond that clip.
    size = min(bounds.width, bounds.height)
    insets = (0., 3 * min(1., size / 8)) if size > 4 else (0.,)
    pad = .5 / scale
    half_band = (abs(dx) + abs(dy)) / (128 * length_sq)
    low, high = 1., 0.
    for inset in insets:
        width, height = bounds.width - 2 * inset, bounds.height - 2 * inset
        u = (label.x - bounds.x - inset + label.width / 2) / width
        v = (label.y - bounds.y - inset + label.height / 2) / height
        center = ((u - start.x) * dx + (v - start.y) * dy) / length_sq
        extent = (abs(dx) * (label.width / 2 + pad) / width
                  + abs(dy) * (label.height / 2 + pad) / height) / length_sq + half_band
        if not math.isfinite(center) or not math.isfinite(extent):
            return 0., 1.
        low, high = min(low, center - extent), max(high, center + extent)
    return max(0., low), min(1., high)


def _gradient_ink(
    gradient: LinearGradient, bounds: Rect, label: Rect, scale: float,
) -> tuple[Color, float] | None:
    """Estimate the weakest contrast under the label before hover and gloss."""
    if any(stop.color.a < 1 for stop in gradient.stops):
        return None  # The backdrop is unknown.
    low, high = _label_interval(gradient, bounds, label, scale)
    # Luminance is linear between stops. Include even a very narrow stop that
    # a fixed sampling grid would miss.
    colors = [gradient.color_at(low), gradient.color_at(high)]
    colors.extend(s.color for s in gradient.stops if low < s.offset < high)
    black = min(linear_contrast_ratio(_BLACK, c) for c in colors)
    white = min(linear_contrast_ratio(_WHITE, c) for c in colors)
    return (_BLACK, black) if black >= white else (_WHITE, white)


def _lit_gradient(
    gradient: LinearGradient, light: float, label: tuple[Color, float] | None,
) -> LinearGradient:
    if light == 0:
        return gradient
    # Keep the same ink throughout a gesture. Limit how far a legible ramp
    # can move towards its ink before the weakest part of the label reaches 4.5:1.
    tint = _WHITE if light > 0 else _BLACK
    amount = abs(light) * (0.16 if light > 0 else 0.24)
    if label and tint == label[0]:
        contrast = label[1]
        if contrast >= 4.5:
            limit = (contrast - 4.5) / (contrast - 1)
            amount = min(amount, limit / 4.5 if light > 0 else limit)
    return LinearGradient(gradient.start, gradient.end, tuple(
        GradientStop(s.offset, mix_linear_colors(s.color, tint.with_alpha(s.color.a), amount))
        for s in gradient.stops
    ))


class Button(_PressableWidget):
    """Focusable button built on retained rectangles and native shaped text."""

    _uses_button_style = True

    def __init__(
        self,
        text: str,
        *,
        bounds: Rect,
        key: str | None = None,
        theme: Theme | None = None,
        variant: ButtonVariant | None = None,
        background: Color | None = None,
        fill_gradient: LinearGradient | None = None,
        gloss: float | None = None,
        animations: AnimationController | None = None,
        hover_background: Color | None = None,
        pressed_background: Color | None = None,
        focused_background: Color | None = None,
        disabled_background: Color | None = None,
        foreground: Color | None = None,
        corner_radius: float | None = None,
        font_size: float = 16.0,
        font_family: str | None = None,
        padding: float = 12.0,
        text_align: ButtonTextAlign = "auto",
        opacity: float = 1.0,
        z_index: int = 0,
        accessible_name: str | None = None,
        accessible_description: str | None = None,
    ) -> None:
        self._fill_gradient: LinearGradient | None = None
        self._local_gradient: LinearGradient | None = None
        self._local_gloss: float | None = None
        self._gloss = 0.0
        self._ink_key: tuple[Rect, Rect, float] | None = None
        self._ink: tuple[Color, float] | None = None
        self._animations = animations
        self._lighting: _SettlingTween | None = None
        self._light = 0.0
        overrides = {
            "_background": background,
            "_hover_background": hover_background,
            "_pressed_background": pressed_background,
            "_focused_background": focused_background,
            "_disabled_background": disabled_background,
            "_foreground": foreground,
            "_corner_radius": corner_radius,
            "_font_family": font_family,
        }
        resolved_variant = ButtonVariant(variant or ButtonVariant.PRIMARY)
        self._variant = resolved_variant
        if theme is not None:
            primary = resolved_variant is ButtonVariant.PRIMARY
            background = background or (
                Color(0, 0, 0, 0)
                if resolved_variant is ButtonVariant.GHOST
                else theme.surface_color("accent" if primary else "raised")
            )
            hover_background = hover_background or theme.surface_color(
                "accent_hover" if primary else "hover"
            )
            pressed_background = pressed_background or theme.surface_color(
                "accent_pressed" if primary else "pressed"
            )
            focused_background = focused_background or theme.surface_color(
                "accent_hover" if primary else "hover"
            )
            disabled_background = disabled_background or theme.surface_color("disabled")
            foreground = foreground or theme.text_color("on_accent" if primary else "text")
        self._theme = theme
        self._text = str(text)
        self._text_align = validate_text_align(text_align)
        self._label_width_key: tuple[object, ...] | None = None
        self._label_width = 0.0
        self._background = background or _DEFAULT_BACKGROUND
        self._hover_background = hover_background or _DEFAULT_HOVER_BACKGROUND
        self._pressed_background = pressed_background or _DEFAULT_PRESSED_BACKGROUND
        self._focused_background = focused_background or _DEFAULT_FOCUSED_BACKGROUND
        self._disabled_background = disabled_background or _DEFAULT_DISABLED_BACKGROUND
        self._foreground = foreground or _DEFAULT_FOREGROUND
        radius = (
            corner_radius if corner_radius is not None else (theme.control_radius if theme else 8.0)
        )
        self._corner_radius = self._validate_non_negative(radius, "corner_radius")
        self._font_size = self._validate_positive(font_size, "font_size")
        self._font_family = self._validate_font_family(
            font_family if font_family is not None else (theme.font_family if theme else "Segoe UI")
        )
        self._padding = self._validate_non_negative(padding, "padding")
        self._auto_accessible_name = accessible_name is None
        self._hovered = False
        self._pressed = False
        self._focused = False
        super().__init__(
            bounds=bounds,
            key=key,
            opacity=opacity,
            z_index=z_index,
            focusable=True,
            accessibility_role=AccessibilityRole.BUTTON,
            accessible_name=self._text if accessible_name is None else accessible_name,
            accessible_description=accessible_description,
        )
        self.on("pointer_enter", self._on_pointer_enter)
        self.on("pointer_leave", self._on_pointer_leave)
        self.on("pointer_down", self._on_pointer_down)
        self.on("pointer_up", self._on_pointer_up)
        self.on("key_down", self._on_key_down)
        self.on("key_up", self._on_key_up)
        self.on("focus_gained", self._on_focus_gained)
        self.on("focus_lost", self._on_focus_lost)
        self.on("invalidated", self._on_invalidated)
        if font_family is not None:
            overrides["_font_family"] = self._font_family
        self._bind_theme(
            theme,
            self._button_theme_styles(),
            overrides,
            fallback=DEFAULT_THEME if variant is not None else None,
        )
        if fill_gradient is not None:
            self.fill_gradient = fill_gradient
        if gloss is not None:
            self.gloss = gloss

    def _apply_theme_values(self, theme: Theme | None) -> None:
        super()._apply_theme_values(theme)
        self._resolve_face()

    def _resolve_face(self) -> bool:
        """Resolve the two independent overrides without publishing a partial theme."""
        style = (
            self._theme.button_style
            if self._theme and self._uses_button_style
            and self._variant is ButtonVariant.PRIMARY
            and "_background" not in self._theme_overrides
            else None
        )
        gradient = self._local_gradient
        if gradient is None and style:
            gradient = style.gradient
        gloss = self._local_gloss
        if gloss is None:
            gloss = style.gloss if style else 0.0
        if gradient == self._fill_gradient and gloss == self._gloss:
            return False
        was_lit = self._fill_gradient is not None or self._gloss > 0
        if gradient != self._fill_gradient:
            self._fill_gradient = gradient
            self._ink_key = None
        self._gloss = gloss
        if was_lit != (gradient is not None or gloss > 0):
            self._settle_light()
        return True

    @property
    def gloss(self) -> float:
        """Effective bevel strength. Set 0 for flat or None to inherit the theme."""
        return self._gloss

    @gloss.setter
    def gloss(self, value: float | None) -> None:
        strength = float(value) if value is not None else None
        if strength is not None and not 0.0 <= strength <= 1.0:
            raise ValueError("gloss must be between 0 and 1.")
        self._local_gloss = strength
        if self._resolve_face():
            self.invalidate(reason="effect")

    @property
    def fill_gradient(self) -> LinearGradient | None:
        """Effective gradient. Assign None to restore the theme or solid default."""
        return self._fill_gradient

    @fill_gradient.setter
    def fill_gradient(self, value: LinearGradient | None) -> None:
        if value is not None and not isinstance(value, LinearGradient):
            raise TypeError("fill_gradient must be a LinearGradient or None.")
        self._local_gradient = value
        if self._resolve_face():
            self.invalidate(reason="fill_gradient")

    def _label_ink(self, content: Rect) -> tuple[Color, float] | None:
        gradient = self._fill_gradient
        if (gradient is None or "_foreground" in self._theme_overrides or not self.text
                or not content.width or not content.height):
            return None
        scale = self.mounted_window.scale if self.mounted_window else 1.
        key = self.bounds, content, scale
        if key != self._ink_key:
            self._ink = _gradient_ink(gradient, self.bounds, content, scale)
            self._ink_key = key
        return self._ink

    @property
    def gradient_label_contrast(self) -> float | None:
        """Estimated minimum contrast for the automatic label on a resting gradient.

        Includes the normal and focused text boxes, before gloss or compositing.
        Requires an enabled button with a nonempty label and content area,
        an opaque gradient and no explicit foreground. Otherwise returns None.
        """
        if not self.enabled or self._fill_gradient is None:
            return None
        label = self._label_ink(self._content_bounds())
        return label[1] if label else None

    def _has_solid_override(self) -> bool:
        if self._pressed:
            return "_pressed_background" in self._theme_overrides
        if self._hovered:
            return "_hover_background" in self._theme_overrides
        return self._focused and "_focused_background" in self._theme_overrides

    def _target_light(self) -> float:
        return -1.0 if self._pressed else float(self._hovered)

    def _settle_light(self) -> None:
        previous, self._lighting = self._lighting, None
        if previous is not None and self._animations is not None:
            self._animations.cancel(previous)
        self._light = self._target_light()

    def _set_light(self, light: float) -> None:
        if self._lighting is not None and light != self._light:
            self._light = light
            self.invalidate(reason="fill_gradient")

    def _on_invalidated(self, event: Event) -> None:
        super()._on_invalidated(event)
        if ((self._fill_gradient is None and not self._gloss)
                or event.data.get("component") is not self):
            return
        if not self.enabled or not self.visible:
            self._settle_light()
            return
        end = self._target_light()
        if end == (self._lighting.to_value if self._lighting else self._light):
            return
        start = self._light
        controller = self._animations
        theme = self._theme or DEFAULT_THEME
        with state_transaction():
            self._settle_light()
            if (controller and not controller.disposed and self.mounted_window is controller.window
                    and not theme.reduced_motion and theme.motion_duration and start != end
                    and (self._gloss or not self._has_solid_override())):
                self._light = start
                duration = theme.motion_duration * (0.5 if self._pressed else 1.0)
                self._lighting = _SettlingTween(start, end, duration, self._set_light,
                                                easing=ease_out_cubic)
                controller.play(self._lighting)

    def on_theme_changed(self, previous: Theme | None, current: Theme | None) -> None:
        super().on_theme_changed(previous, current)
        if current and (current.reduced_motion or not current.motion_duration):
            self._settle_light()

    def _button_theme_styles(self) -> dict[str, ThemeStyle]:
        primary = self._variant is ButtonVariant.PRIMARY
        return {
            "_background": ("constant", "", Color(0, 0, 0, 0))
            if self._variant is ButtonVariant.GHOST
            else ("surface", "accent" if primary else "raised", _DEFAULT_BACKGROUND),
            "_hover_background": (
                "surface",
                "accent_hover" if primary else "hover",
                _DEFAULT_HOVER_BACKGROUND,
            ),
            "_pressed_background": (
                "surface",
                "accent_pressed" if primary else "pressed",
                _DEFAULT_PRESSED_BACKGROUND,
            ),
            "_focused_background": (
                "surface",
                "accent_hover" if primary else "hover",
                _DEFAULT_FOCUSED_BACKGROUND,
            ),
            "_disabled_background": ("surface", "disabled", _DEFAULT_DISABLED_BACKGROUND),
            "_foreground": ("text", "on_accent" if primary else "text", _DEFAULT_FOREGROUND),
            "_font_family": ("token", "font_family", "Segoe UI"),
            "_corner_radius": ("token", "control_radius", 8.0),
        }

    @property
    def variant(self) -> ButtonVariant:
        return self._variant

    @variant.setter
    def variant(self, value: ButtonVariant) -> None:
        normalized = ButtonVariant(value)
        if normalized is self._variant:
            return
        self._variant = normalized
        self._theme_styles = self._button_theme_styles()
        self._theme_fallback = DEFAULT_THEME
        self._refresh_theme_tree()
        self._apply_theme_values(self.effective_theme)
        self.invalidate(reason="theme")

    @property
    def text(self) -> str:
        return self._text

    @text.setter
    def text(self, value: str) -> None:
        normalized = str(value)
        if normalized == self._text:
            return
        self._text = normalized
        self._label_width_key = None
        if self._auto_accessible_name:
            self.accessible_name = normalized
        self.invalidate(reason="text")

    @property
    def text_align(self) -> ButtonTextAlign:
        """Physical alignment inside the padded face, or the renderer's default with auto."""
        return self._text_align

    @text_align.setter
    def text_align(self, value: ButtonTextAlign) -> None:
        align = validate_text_align(value)
        if align != self._text_align:
            self._text_align = align
            if align == "auto":
                self._label_width_key = None
            self.invalidate(reason="text_align")

    def on_unmount(self, window: Window) -> None:
        self._label_width_key = None
        super().on_unmount(window)
        self._settle_light()

    @property
    def hovered(self) -> bool:
        return self._hovered

    @property
    def pressed(self) -> bool:
        return self._pressed

    @property
    def focused(self) -> bool:
        return self._focused

    def intrinsic_size(self, available: Size | None = None) -> Size:
        """Measure the button label and retain explicit authored minimum geometry."""

        _ = available
        content = measure_text_block(
            self.text,
            font_size=self._font_size,
            wrap=False,
        )
        return Size(
            max(self.preferred_size.width, content.width + (2.0 * self._padding)),
            max(self.preferred_size.height, content.height),
        )

    def build_scene_node(self) -> SceneNode:
        background = self._current_background()
        gloss = self._gloss if self.enabled else 0.0
        content_bounds = self._content_bounds()
        gradient = None
        label = None
        if self._fill_gradient is not None and self.enabled and not self._has_solid_override():
            label = self._label_ink(content_bounds)
            gradient = _lit_gradient(self._fill_gradient, self._light, label)
        node = SceneNode(
            key=self.key,
            kind=SceneNodeKind.RECTANGLE,
            bounds=self.bounds,
            opacity=self.opacity,
            z_index=self.z_index,
            fill=None if gradient or gloss else background,
            corner_radius=CornerRadius.uniform(self._corner_radius),
            clip_to_bounds=True,
            hit_testable=self.enabled,
        )
        theme = self._theme or (DEFAULT_THEME if self._fill_gradient or gloss else None)
        face = self.bounds
        radius = self._corner_radius
        suffix = "face"
        if (
            theme
            and self.focused
            and self.enabled
            and min(self.bounds.width, self.bounds.height) > 4
        ):
            node.fill = theme.surface_color("focus")
            # Several palettes share a color for focus and hover. Separate
            # the ring from the face even when the pointer is over the button.
            unit = min(1.0, min(self.bounds.width, self.bounds.height) / 8)
            def inset(distance: float) -> Rect:
                return Rect(self.bounds.x + distance, self.bounds.y + distance,
                            self.bounds.width - 2 * distance, self.bounds.height - 2 * distance)

            node.add(SceneNode(
                f"{self.key}:focus-gap", SceneNodeKind.RECTANGLE, inset(2 * unit),
                fill=theme.surface_color("canvas"), hit_testable=False, z_index=-2,
                corner_radius=CornerRadius.uniform(max(0, radius - 2 * unit)),
            ))
            face = inset(3 * unit)
            radius = max(0, radius - 3 * unit)
            suffix = "focus-surface"
            if gradient is None and not gloss:
                node.add(SceneNode(
                    f"{self.key}:{suffix}", SceneNodeKind.RECTANGLE, face,
                    fill=background, hit_testable=False, z_index=-1,
                    corner_radius=CornerRadius.uniform(radius),
                ))
        if (gradient or gloss) and face.width > 0 and face.height > 0:
            face_key = f"{self.key}:{suffix}"
            corners = CornerRadius.uniform(radius)
            if gradient is not None:
                paint = _gradient_track_fill(gradient, face_key, face, face, corners,
                                             gloss=gloss, light=self._light)
                paint.z_index = -1
            else:
                paint = _GradientFace(
                    face_key, SceneNodeKind.RECTANGLE, face, fill=background,
                    hit_testable=False, corner_radius=corners, z_index=-1,
                    gloss=gloss, light=self._light,
                )
            node.add(paint)
        if self.text and content_bounds.width > 0.0 and content_bounds.height > 0.0:
            ink = self._foreground
            if self._theme and not self.enabled and "_foreground" not in self._theme_overrides:
                ink = self._theme.text_color("disabled_text")
            elif label:
                ink = label[0]
            node.add(
                SceneNode(
                    key=f"{self.key}:content",
                    kind=SceneNodeKind.TEXT,
                    bounds=content_bounds,
                    fill=ink,
                    text=self.text,
                    font_size=self._font_size,
                    font_family=self._font_family,
                    hit_testable=False,
                )
            )
        return node

    def _content_bounds(self) -> Rect:
        width = max(0.0, self.bounds.width - (2.0 * self._padding))
        x = self.bounds.x + self._padding
        if self._text_align != "auto" and self.text and width:
            label_width = min(width, self._natural_label_width())
            if self._text_align == "center":
                x += (width - label_width) / 2
            elif self._text_align == "right":
                x += width - label_width
            width = label_width
        line_height = self._font_size * 1.25
        content_height = min(self.bounds.height, line_height)
        y = self.bounds.y + max(0.0, (self.bounds.height - content_height) * 0.5)
        return Rect(x, y, width, content_height)

    def _natural_label_width(self) -> float:
        window = self.mounted_window
        shaper = window._text_shaper if window else None
        scale = window.scale if window else 1.0
        key = (self.text, self._font_family, self._font_size, scale, shaper)
        if key != self._label_width_key:
            # Button content is one line high. Keep the full authored string on
            # the node so the renderer retains its wrapping and clipping rules.
            first_line = self.text.splitlines()[0]
            if shaper is None:
                width = measure_text_block(first_line, font_size=self._font_size).width
            else:
                try:
                    width = shaper.shape_line(first_line, self._font_size,
                                              self._font_family, scale).width
                except ValueError:
                    # Labels outside the native measurer's limits retain the full content box.
                    width = math.inf
            self._label_width = max(1.0, width)
            self._label_width_key = key
        return self._label_width

    def _current_background(self) -> Color:
        if not self.enabled:
            return self._disabled_background
        if self._pressed:
            return self._pressed_background
        if self._hovered:
            return self._hover_background
        if self._focused:
            return self._focused_background
        return self._background

    def _on_pointer_enter(self, _event: Event) -> None:
        if self.enabled:
            self._set_interaction_state(hovered=True, reason="pointer_enter")

    def _on_pointer_up(self, event: Event) -> None:
        if self._finish_pointer_press(event):
            self.emit("click", input_event=event)

    def _on_key_up(self, event: Event) -> None:
        if self._finish_key_press(event):
            self.emit("click", input_event=event)

    def _on_focus_gained(self, _event: Event) -> None:
        self._set_interaction_state(focused=True, reason="focus_gained")

    def _on_focus_lost(self, _event: Event) -> None:
        self._set_interaction_state(focused=False, pressed=False, reason="focus_lost")

    @staticmethod
    def _validate_positive(value: float, name: str) -> float:
        normalized = float(value)
        if not math.isfinite(normalized) or normalized <= 0.0:
            raise ValueError(f"{name} must be finite and greater than zero.")
        return normalized

    @staticmethod
    def _validate_non_negative(value: float, name: str) -> float:
        normalized = float(value)
        if not math.isfinite(normalized) or normalized < 0.0:
            raise ValueError(f"{name} must be finite and non-negative.")
        return normalized

    @staticmethod
    def _validate_font_family(value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("font_family cannot be empty.")
        return normalized


class IconButton(Button):
    """Compact button for a Unicode icon/glyph with an explicit accessible name."""

    def __init__(
        self,
        icon: str,
        *,
        bounds: Rect,
        accessible_name: str,
        key: str | None = None,
        font_size: float = 18.0,
        font_family: str = "Segoe UI Symbol",
        text_align: ButtonTextAlign = "center",
        **kwargs: Any,
    ) -> None:
        normalized_icon = icon.strip()
        if not normalized_icon:
            raise ValueError("icon cannot be empty.")
        normalized_name = accessible_name.strip()
        if not normalized_name:
            raise ValueError("IconButton requires a non-empty accessible_name.")
        super().__init__(
            normalized_icon,
            bounds=bounds,
            key=key,
            accessible_name=normalized_name,
            font_size=font_size,
            font_family=font_family,
            padding=0.0,
            text_align=text_align,
            **kwargs,
        )

    @property
    def icon(self) -> str:
        return self.text

    @icon.setter
    def icon(self, value: str) -> None:
        normalized = value.strip()
        if not normalized:
            raise ValueError("icon cannot be empty.")
        self.text = normalized
