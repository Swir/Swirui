"""Retained source-code editor with bounded history and syntax highlighting."""

from __future__ import annotations

import io
import keyword
import math
import token as token_module
import tokenize
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from swirui.core import Component, Event
from swirui.platforms import PlatformEventKind, PointerButton
from swirui.rendering.geometry import Color, Rect
from swirui.rendering.scene import SceneNode, SceneNodeKind
from swirui.theme import ColorRole, Theme

from .input import TextArea
from .scroll_events import routed_scroll_deltas, update_scroll_residual

if TYPE_CHECKING:
    from swirui.window import Window

_VK_ESCAPE = 0x1B
# Win32 virtual keys and X11 keysyms. Cocoa reports Shift as a modifier flag.
_SHIFT_KEYS = frozenset({0x10, 0xA0, 0xA1, 0xFFE1, 0xFFE2})
_VK_Y = 0x59
_VK_Z = 0x5A

_DEFAULT_GUTTER_BACKGROUND = Color.from_hex("#050D15")
_DEFAULT_GUTTER_FOREGROUND = Color.from_hex("#718797")
_DEFAULT_GUTTER_ACTIVE = Color.from_hex("#62E5FF")
_DEFAULT_GUTTER_SEPARATOR = Color.from_hex("#153247")
_DEFAULT_CURRENT_LINE = Color.from_hex("#0D2233")
_DEFAULT_MINIMAP_BACKGROUND = Color.from_hex("#071019")
_DEFAULT_MINIMAP_FOREGROUND = Color.from_hex("#355E73")
_DEFAULT_MINIMAP_VIEWPORT = Color.from_hex("#1E5F78")
_DEFAULT_MINIMAP_SEPARATOR = Color.from_hex("#163447")
_MAX_MINIMAP_BUCKETS = 96
_MINIMAP_ROW_HEIGHT = 2.0
_DEFAULT_SYNTAX_COLORS = {
    "keyword": Color.from_hex("#62E5FF"),
    "definition": Color.from_hex("#82AAFF"),
    "string": Color.from_hex("#A6E3A1"),
    "number": Color.from_hex("#F5C76E"),
    "comment": Color.from_hex("#718797"),
    "decorator": Color.from_hex("#C792EA"),
    "operator": Color.from_hex("#89DDFF"),
    "literal": Color.from_hex("#FF8CCF"),
    "key": Color.from_hex("#7FDBFF"),
}
_SYNTAX_THEME_ROLES: dict[str, ColorRole] = {
    "keyword": "accent",
    "definition": "focus",
    "string": "success",
    "number": "warning",
    "comment": "muted",
    "decorator": "accent",
    "operator": "text",
    "literal": "accent",
    "key": "focus",
}
_PYTHON_LITERALS = frozenset({"True", "False", "None", "NotImplemented", "Ellipsis"})
_HIGHLIGHTED_OPERATORS = frozenset(
    {
        "+",
        "-",
        "*",
        "/",
        "//",
        "%",
        "**",
        "=",
        "==",
        "!=",
        "<",
        ">",
        "<=",
        ">=",
        "->",
        ":=",
        "|",
        "&",
        "^",
        "~",
        "<<",
        ">>",
        "+=",
        "-=",
        "*=",
        "/=",
        "//=",
        "%=",
        "**=",
        "|=",
        "&=",
        "^=",
        "<<=",
        ">>=",
    }
)
_PYTHON_STRING_TOKENS = {token_module.STRING}
for _token_name in ("FSTRING_START", "FSTRING_MIDDLE", "FSTRING_END"):
    _token_value = getattr(token_module, _token_name, None)
    if isinstance(_token_value, int):
        _PYTHON_STRING_TOKENS.add(_token_value)

_MAX_HIGHLIGHT_NODES_PER_FRAME = 512


@dataclass(frozen=True, slots=True)
class _EditorSnapshot:
    value: str
    caret: int
    selection_anchor: int | None
    scroll_offset: float


@dataclass(frozen=True, slots=True)
class _SyntaxSpan:
    start: int
    end: int
    kind: str


class CodeEditor(TextArea):
    """Python-first retained code editor built on SwirUI's shaped-text path.

    Editor mechanics stay application-neutral while optional syntax highlighting
    provides built-in Python and JSON lexers. Highlighting is cached per source
    value and only materializes retained text overlays for visible rows, keeping
    scene complexity bounded by the viewport rather than document length.
    """

    def __init__(
        self,
        value: str = "",
        *,
        bounds: Rect,
        key: str | None = None,
        placeholder: str = "",
        read_only: bool = False,
        max_length: int | None = None,
        tab_size: int = 4,
        insert_spaces: bool = True,
        show_line_numbers: bool = True,
        undo_limit: int = 200,
        syntax_highlighting: bool = True,
        language: str | None = None,
        syntax_colors: Mapping[str, Color] | None = None,
        gutter_background: Color | None = None,
        gutter_foreground: Color | None = None,
        gutter_active_foreground: Color | None = None,
        gutter_separator: Color | None = None,
        current_line_background: Color | None = None,
        show_minimap: bool = False,
        minimap_width: float = 72.0,
        minimap_background: Color | None = None,
        minimap_foreground: Color | None = None,
        minimap_viewport: Color | None = None,
        minimap_separator: Color | None = None,
        gutter_padding: float = 8.0,
        min_gutter_width: float = 42.0,
        font_size: float = 15.0,
        font_family: str | None = None,
        accessible_name: str | None = "Code editor",
        accessible_description: str | None = None,
        **kwargs: Any,
    ) -> None:
        self._tab_size = self._validate_tab_size(tab_size)
        self._insert_spaces = bool(insert_spaces)
        self._show_line_numbers = bool(show_line_numbers)
        self._undo_limit = self._validate_undo_limit(undo_limit)
        self._syntax_highlighting = bool(syntax_highlighting)
        self._language = self._normalize_language(language)
        self._syntax_colors = self._validate_syntax_colors(syntax_colors)
        self._syntax_color_overrides = dict(syntax_colors or {})
        self._syntax_cache_value: str | None = None
        self._syntax_cache_language: str | None = None
        self._syntax_cache: dict[int, tuple[_SyntaxSpan, ...]] = {}
        self._gutter_background = gutter_background or _DEFAULT_GUTTER_BACKGROUND
        self._gutter_foreground = gutter_foreground or _DEFAULT_GUTTER_FOREGROUND
        self._gutter_active_foreground = (
            gutter_active_foreground or _DEFAULT_GUTTER_ACTIVE
        )
        self._gutter_separator = gutter_separator or _DEFAULT_GUTTER_SEPARATOR
        self._current_line_background = current_line_background or _DEFAULT_CURRENT_LINE
        self._show_minimap = bool(show_minimap)
        self._minimap_width = self._validate_positive(minimap_width, "minimap_width")
        self._minimap_background = minimap_background or _DEFAULT_MINIMAP_BACKGROUND
        self._minimap_foreground = minimap_foreground or _DEFAULT_MINIMAP_FOREGROUND
        self._minimap_viewport = minimap_viewport or _DEFAULT_MINIMAP_VIEWPORT
        self._minimap_separator = minimap_separator or _DEFAULT_MINIMAP_SEPARATOR
        self._minimap_dragging = False
        self._minimap_grab_fraction: float | None = None
        self._minimap_cache_value: str | None = None
        self._minimap_cache_bucket_count = 0
        self._minimap_cache: tuple[tuple[float, float], ...] = ()
        self._gutter_padding = self._validate_non_negative(
            gutter_padding, "gutter_padding"
        )
        self._min_gutter_width = self._validate_non_negative(
            min_gutter_width, "min_gutter_width"
        )
        self._scroll_offset = 0.0
        self._undo_stack: list[_EditorSnapshot] = []
        self._redo_stack: list[_EditorSnapshot] = []
        self._history_suspended = False
        self._tab_moves_focus = False
        self._held_escape_key: int | None = None

        super().__init__(
            value,
            bounds=bounds,
            key=key,
            placeholder=placeholder,
            read_only=read_only,
            max_length=max_length,
            font_size=font_size,
            font_family=font_family,
            accessible_name=accessible_name,
            accessible_description=accessible_description,
            **kwargs,
        )
        self._bind_theme(
            self.theme,
            {
                **self._theme_styles,
                "_font_family": ("token", "monospace_family", "Cascadia Mono"),
                "_gutter_background": ("surface", "canvas", _DEFAULT_GUTTER_BACKGROUND),
                "_gutter_foreground": ("text", "muted", _DEFAULT_GUTTER_FOREGROUND),
                "_gutter_active_foreground": ("text", "accent", _DEFAULT_GUTTER_ACTIVE),
                "_gutter_separator": ("surface", "border", _DEFAULT_GUTTER_SEPARATOR),
                "_current_line_background": ("surface", "hover", _DEFAULT_CURRENT_LINE),
                "_minimap_background": ("surface", "canvas", _DEFAULT_MINIMAP_BACKGROUND),
                "_minimap_foreground": ("surface", "muted", _DEFAULT_MINIMAP_FOREGROUND),
                "_minimap_viewport": ("surface", "selection", _DEFAULT_MINIMAP_VIEWPORT),
                "_minimap_separator": ("surface", "border", _DEFAULT_MINIMAP_SEPARATOR),
            },
            {
                **self._theme_overrides,
                "_gutter_background": gutter_background,
                "_gutter_foreground": gutter_foreground,
                "_gutter_active_foreground": gutter_active_foreground,
                "_gutter_separator": gutter_separator,
                "_current_line_background": current_line_background,
                "_minimap_background": minimap_background,
                "_minimap_foreground": minimap_foreground,
                "_minimap_viewport": minimap_viewport,
                "_minimap_separator": minimap_separator,
            },
        )
        self.on("pointer_scroll", self._on_pointer_scroll)
        self.on("key_up", self._on_key_up)
        self.on("pointer_move", self._on_minimap_pointer_move)
        self.on("pointer_up", self._on_minimap_pointer_up)
        self._sync_editor_accessibility()

    def _apply_theme_values(self, theme: Theme | None) -> None:
        super()._apply_theme_values(theme)
        self._syntax_colors = (
            {kind: theme.text_color(role) for kind, role in _SYNTAX_THEME_ROLES.items()}
            if theme is not None else dict(_DEFAULT_SYNTAX_COLORS)
        )
        self._syntax_colors.update(self._syntax_color_overrides)

    @property
    def tab_size(self) -> int:
        return self._tab_size

    @property
    def insert_spaces(self) -> bool:
        return self._insert_spaces

    @property
    def show_line_numbers(self) -> bool:
        return self._show_line_numbers

    @show_line_numbers.setter
    def show_line_numbers(self, value: bool) -> None:
        normalized = bool(value)
        if normalized == self._show_line_numbers:
            return
        self._show_line_numbers = normalized
        self._clamp_scroll_offset()
        self._sync_editor_accessibility()
        self.invalidate(reason="line_numbers")

    @property
    def show_minimap(self) -> bool:
        return self._show_minimap

    @show_minimap.setter
    def show_minimap(self, value: bool) -> None:
        normalized = bool(value)
        if normalized == self._show_minimap:
            return
        self._show_minimap = normalized
        if not normalized:
            self._end_minimap_drag(self.mounted_window)
        self._clamp_scroll_offset()
        self._sync_editor_accessibility()
        self.invalidate(reason="minimap_visibility")

    @property
    def minimap_width(self) -> float:
        return self._minimap_width

    @minimap_width.setter
    def minimap_width(self, value: float) -> None:
        normalized = self._validate_positive(value, "minimap_width")
        if math.isclose(normalized, self._minimap_width, abs_tol=1e-9):
            return
        self._minimap_width = normalized
        self._clamp_scroll_offset()
        self.invalidate(reason="minimap_width")

    @property
    def syntax_highlighting(self) -> bool:
        return self._syntax_highlighting

    @syntax_highlighting.setter
    def syntax_highlighting(self, value: bool) -> None:
        normalized = bool(value)
        if normalized == self._syntax_highlighting:
            return
        self._syntax_highlighting = normalized
        self._sync_editor_accessibility()
        self.invalidate(reason="syntax_highlighting")

    @property
    def language(self) -> str | None:
        return self._language

    @language.setter
    def language(self, value: str | None) -> None:
        normalized = self._normalize_language(value)
        if normalized == self._language:
            return
        self._language = normalized
        self._clear_syntax_cache()
        self._sync_editor_accessibility()
        self.invalidate(reason="syntax_language")

    @property
    def line_count(self) -> int:
        return len(self._lines())

    @property
    def first_visible_line(self) -> int:
        """Return the first visible line as a one-based line number."""

        return self._first_visible_line_index() + 1

    @property
    def visible_line_range(self) -> tuple[int, int]:
        """Return inclusive one-based visible line numbers."""

        capacity = self._visible_line_capacity()
        start = self._first_visible_line_index(capacity)
        return (start + 1, min(self.line_count, start + capacity))

    @property
    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    def scroll_to_line(self, line_number: int) -> bool:
        """Place a one-based line number at the top when the viewport allows it."""

        requested = max(1, min(int(line_number), self.line_count)) - 1
        capacity = self._visible_line_capacity()
        max_start = max(0, self.line_count - capacity)
        target = min(requested, max_start) * self._line_height()
        changed = not math.isclose(target, self._scroll_offset, abs_tol=1e-9)
        if changed:
            self._scroll_offset = target
            self._sync_editor_accessibility()
            self.invalidate(reason="editor_scroll")
        return changed

    def scroll_lines(self, delta: int) -> bool:
        """Scroll vertically by whole retained text rows."""

        amount = int(delta) * self._line_height()
        return self._scroll_by_dips(amount)

    def undo(self) -> bool:
        """Restore the previous editor text/caret snapshot."""

        if not self._undo_stack or self._read_only:
            return False
        target = self._undo_stack.pop()
        self._redo_stack.append(self._capture_snapshot())
        self._trim_history(self._redo_stack)
        self._restore_snapshot(target, reason="undo")
        return True

    def redo(self) -> bool:
        """Restore the next editor text/caret snapshot."""

        if not self._redo_stack or self._read_only:
            return False
        target = self._redo_stack.pop()
        self._undo_stack.append(self._capture_snapshot())
        self._trim_history(self._undo_stack)
        self._restore_snapshot(target, reason="redo")
        return True

    def build_scene_node(self) -> SceneNode:
        root = super().build_scene_node()
        content = self._content_bounds()
        if content.width <= 0.0 or content.height <= 0.0:
            return root

        line_height = self._line_height()
        visible_lines = self._visible_line_capacity()
        first_line = self._first_visible_line_index(visible_lines)
        line_starts = self._line_starts()
        caret_line = self._line_index_for_position(self._caret, line_starts)

        if first_line <= caret_line < first_line + visible_lines:
            y = content.y + ((caret_line - first_line) * line_height)
            highlight = SceneNode(
                key=f"{self.key}:current-line",
                kind=SceneNodeKind.RECTANGLE,
                bounds=Rect(
                    content.x,
                    y,
                    content.width,
                    min(line_height, max(0.0, content.bottom - y)),
                ),
                z_index=-1,
                fill=self._current_line_background,
                hit_testable=False,
            )
            root.children.insert(0, highlight)

        if self._syntax_highlighting and self._language is not None and self._value:
            self._add_syntax_highlights(
                root,
                content=content,
                first_line=first_line,
                visible_lines=visible_lines,
                line_height=line_height,
            )

        if self._show_line_numbers:
            self._add_gutter(
                root,
                content=content,
                first_line=first_line,
                visible_lines=visible_lines,
                caret_line=caret_line,
                line_height=line_height,
            )

        if self._show_minimap:
            self._add_minimap(root)

        self._sync_editor_accessibility()
        return root

    def _add_syntax_highlights(
        self,
        root: SceneNode,
        *,
        content: Rect,
        first_line: int,
        visible_lines: int,
        line_height: float,
    ) -> None:
        window = self.mounted_window
        if window is not None and getattr(window._text_shaper, "supports_color_spans", False):
            self._color_shaped_lines(root, content)
            return
        overlay = SceneNode(key=f"{self.key}:syntax-viewport", kind=SceneNodeKind.GROUP,
                            bounds=content, clip_to_bounds=True, hit_testable=False, z_index=1)
        root.add(overlay)
        syntax_lines = self._syntax_lines()
        line_starts = self._line_starts()
        source_lines = self._lines()
        char_width = self._estimated_char_width()
        visible_columns = max(1, int((content.width + self._horizontal_offset) / char_width) + 2)
        stop = min(len(source_lines), first_line + visible_lines)
        node_count = 0

        for line_index in range(first_line, stop):
            line = source_lines[line_index]
            y = content.y + ((line_index - first_line) * line_height)
            ranges = (
                _SyntaxSpan(a, b, span.kind)
                for span in syntax_lines.get(line_index, ())
                for a, b in self._unselected_syntax_ranges(span, line_starts[line_index])
            )
            for span_index, span in enumerate(ranges):
                if node_count >= _MAX_HIGHLIGHT_NODES_PER_FRAME:
                    return
                if span.start >= visible_columns:
                    break
                span_end = min(span.end, visible_columns, len(line))
                if span_end <= span.start:
                    continue
                text = line[span.start:span_end]
                if not text:
                    continue
                x = content.x + (span.start * char_width) - self._horizontal_offset
                if x >= content.right:
                    continue
                width = min(
                    max(char_width * 0.45, len(text) * char_width),
                    max(0.0, content.right - x),
                )
                if width <= 0.0:
                    continue
                overlay.add(
                    SceneNode(
                        key=(
                            f"{self.key}:syntax:{line_index + 1}:"
                            f"{span_index}:{span.kind}"
                        ),
                        kind=SceneNodeKind.TEXT,
                        bounds=Rect(
                            x,
                            y,
                            width,
                            min(line_height, max(0.0, content.bottom - y)),
                        ),
                        z_index=1,
                        fill=self._syntax_colors[span.kind],
                        text=text,
                        font_size=self._font_size,
                        font_family=self._font_family,
                        hit_testable=False,
                    )
                )
                node_count += 1

    def _color_shaped_lines(self, root: SceneNode, content: Rect) -> None:
        syntax = self._syntax_lines()
        line_starts = self._line_starts()
        remaining = _MAX_HIGHLIGHT_NODES_PER_FRAME
        prefix = f"{self.key}:text:"
        for node in root.walk():
            if node.kind is not SceneNodeKind.TEXT or not node.key.startswith(prefix):
                continue
            index = int(node.key[len(prefix):])
            layout = self._multiline_layout(node.text or "")
            visible = [(a, b) for a, b, left, right in layout.segments
                       if node.bounds.x + right > content.x
                       and node.bounds.x + left < content.right]
            if not visible:
                continue
            first_character = min(a for a, _ in visible)
            last_character = max(b for _, b in visible)
            colors = []
            for span in syntax.get(index, ()):
                if not remaining:
                    break
                if span.end <= first_character or span.start >= last_character:
                    continue
                # Selected text uses the input foreground for readable contrast.
                # Split color ranges, never the shaped text or glyph geometry.
                for start, end in self._unselected_syntax_ranges(span, line_starts[index]):
                    if not remaining:
                        break
                    colors.append((start, end, self._syntax_colors[span.kind]))
                    remaining -= 1
            node.text_spans = tuple(colors)

    def _unselected_syntax_ranges(
        self, span: _SyntaxSpan, line_start: int
    ) -> tuple[tuple[int, int], ...]:
        if self._theme is None or self.selection_start == self.selection_end:
            return ((span.start, span.end),)
        start = max(span.start, self.selection_start - line_start)
        end = min(span.end, self.selection_end - line_start)
        if start >= end:
            return ((span.start, span.end),)
        return tuple((a, b) for a, b in ((span.start, start), (end, span.end)) if a < b)

    def _syntax_lines(self) -> dict[int, tuple[_SyntaxSpan, ...]]:
        if (
            self._syntax_cache_value == self._value
            and self._syntax_cache_language == self._language
        ):
            return self._syntax_cache

        if self._language == "python":
            parsed = self._parse_python_syntax(self._value)
        elif self._language == "json":
            parsed = self._parse_json_syntax(self._value)
        else:
            parsed = {}
        self._syntax_cache_value = self._value
        self._syntax_cache_language = self._language
        self._syntax_cache = parsed
        return parsed

    @classmethod
    def _parse_python_syntax(cls, source: str) -> dict[int, tuple[_SyntaxSpan, ...]]:
        lines = source.split("\n")
        spans: dict[int, list[_SyntaxSpan]] = {}
        expect_definition = False
        expect_decorator = False

        try:
            stream = tokenize.generate_tokens(io.StringIO(source).readline)
            for info in stream:
                kind: str | None = None
                if info.type == token_module.NAME:
                    if expect_definition:
                        kind = "definition"
                        expect_definition = False
                    elif expect_decorator:
                        kind = "decorator"
                        expect_decorator = False
                    elif info.string in _PYTHON_LITERALS:
                        kind = "literal"
                    elif cls._is_python_keyword(info.string):
                        kind = "keyword"
                        expect_definition = info.string in {"def", "class"}
                elif info.type in _PYTHON_STRING_TOKENS:
                    kind = "string"
                elif info.type == token_module.NUMBER:
                    kind = "number"
                elif info.type == tokenize.COMMENT:
                    kind = "comment"
                elif info.type == token_module.OP:
                    if info.string == "@":
                        kind = "decorator"
                        expect_decorator = True
                    elif info.string in _HIGHLIGHTED_OPERATORS:
                        kind = "operator"

                if kind is not None:
                    cls._append_multiline_span(
                        spans,
                        lines,
                        info.start,
                        info.end,
                        kind,
                    )
        except (tokenize.TokenError, IndentationError):
            # Editing frequently produces temporarily incomplete source. Keep all
            # successfully emitted tokens instead of turning that into an error.
            pass

        return {line: tuple(items) for line, items in spans.items()}

    @classmethod
    def _parse_json_syntax(cls, source: str) -> dict[int, tuple[_SyntaxSpan, ...]]:
        parsed: dict[int, tuple[_SyntaxSpan, ...]] = {}
        for line_index, line in enumerate(source.split("\n")):
            spans: list[_SyntaxSpan] = []
            index = 0
            while index < len(line):
                character = line[index]
                if character in {'"', "'"}:
                    quote = character
                    end = index + 1
                    escaped = False
                    while end < len(line):
                        current = line[end]
                        if current == quote and not escaped:
                            end += 1
                            break
                        escaped = current == "\\" and not escaped
                        end += 1
                    probe = end
                    while probe < len(line) and line[probe].isspace():
                        probe += 1
                    kind = "key" if probe < len(line) and line[probe] == ":" else "string"
                    spans.append(_SyntaxSpan(index, end, kind))
                    index = end
                    continue

                if character.isdigit() or (
                    character == "-"
                    and index + 1 < len(line)
                    and line[index + 1].isdigit()
                ):
                    end = index + 1
                    while end < len(line) and line[end] in "0123456789+-.eE":
                        end += 1
                    spans.append(_SyntaxSpan(index, end, "number"))
                    index = end
                    continue

                literal = next(
                    (
                        value
                        for value in ("true", "false", "null")
                        if line.startswith(value, index)
                        and cls._json_word_boundary(line, index + len(value))
                    ),
                    None,
                )
                if literal is not None:
                    spans.append(_SyntaxSpan(index, index + len(literal), "literal"))
                    index += len(literal)
                    continue

                index += 1

            if spans:
                parsed[line_index] = tuple(spans)
        return parsed

    @staticmethod
    def _append_multiline_span(
        spans: dict[int, list[_SyntaxSpan]],
        lines: list[str],
        start: tuple[int, int],
        end: tuple[int, int],
        kind: str,
    ) -> None:
        start_row, start_column = start
        end_row, end_column = end
        first = max(0, start_row - 1)
        last = min(len(lines) - 1, end_row - 1)
        for line_index in range(first, last + 1):
            span_start = start_column if line_index == first else 0
            span_end = end_column if line_index == last else len(lines[line_index])
            span_start = max(0, min(span_start, len(lines[line_index])))
            span_end = max(span_start, min(span_end, len(lines[line_index])))
            if span_end > span_start:
                spans.setdefault(line_index, []).append(
                    _SyntaxSpan(span_start, span_end, kind)
                )

    @staticmethod
    def _is_python_keyword(value: str) -> bool:
        if keyword.iskeyword(value):
            return True
        is_softkeyword = getattr(keyword, "issoftkeyword", None)
        return bool(is_softkeyword is not None and is_softkeyword(value))

    @staticmethod
    def _json_word_boundary(line: str, index: int) -> bool:
        return index >= len(line) or not (line[index].isalnum() or line[index] == "_")

    def _clear_syntax_cache(self) -> None:
        self._syntax_cache_value = None
        self._syntax_cache_language = None
        self._syntax_cache = {}

    def _add_gutter(
        self,
        root: SceneNode,
        *,
        content: Rect,
        first_line: int,
        visible_lines: int,
        caret_line: int,
        line_height: float,
    ) -> None:
        gutter_right = content.x - self._gutter_padding
        gutter_width = max(0.0, gutter_right - self.bounds.x)
        if gutter_width <= 0.0:
            return

        root.add(
            SceneNode(
                key=f"{self.key}:gutter",
                kind=SceneNodeKind.RECTANGLE,
                bounds=Rect(self.bounds.x, self.bounds.y, gutter_width, self.bounds.height),
                z_index=2,
                fill=self._gutter_background,
                hit_testable=False,
            )
        )
        separator_x = max(self.bounds.x, gutter_right - 1.0)
        root.add(
            SceneNode(
                key=f"{self.key}:gutter-separator",
                kind=SceneNodeKind.RECTANGLE,
                bounds=Rect(separator_x, self.bounds.y, 1.0, self.bounds.height),
                z_index=3,
                fill=self._gutter_separator,
                hit_testable=False,
            )
        )

        stop = min(self.line_count, first_line + visible_lines)
        for line_index in range(first_line, stop):
            label = str(line_index + 1)
            layout = self._multiline_layout(label)
            x = max(
                self.bounds.x + self._gutter_padding,
                gutter_right - self._gutter_padding - layout.width,
            )
            y = content.y + ((line_index - first_line) * line_height)
            root.add(
                SceneNode(
                    key=f"{self.key}:line-number:{line_index + 1}",
                    kind=SceneNodeKind.TEXT,
                    bounds=Rect(
                        x,
                        y,
                        layout.width,
                        min(line_height, max(0.0, content.bottom - y)),
                    ),
                    z_index=4,
                    fill=(
                        self._gutter_active_foreground
                        if line_index == caret_line
                        else self._gutter_foreground
                    ),
                    text=label,
                    font_size=self._font_size,
                    font_family=self._font_family,
                    hit_testable=False,
                )
            )

    def _add_minimap(self, root: SceneNode) -> None:
        bounds = self._minimap_bounds()
        if bounds.width <= 0.0 or bounds.height <= 0.0:
            return

        root.add(
            SceneNode(
                key=f"{self.key}:minimap:background",
                kind=SceneNodeKind.RECTANGLE,
                bounds=bounds,
                z_index=3,
                fill=self._minimap_background,
                hit_testable=False,
            )
        )
        root.add(
            SceneNode(
                key=f"{self.key}:minimap:separator",
                kind=SceneNodeKind.RECTANGLE,
                bounds=Rect(bounds.x, bounds.y, min(1.0, bounds.width), bounds.height),
                z_index=6,
                fill=self._minimap_separator,
                hit_testable=False,
            )
        )

        buckets = self._minimap_buckets(bounds)
        document_height, viewport = self._minimap_geometry(bounds)
        if buckets:
            row_height = document_height / len(buckets)
            inner_x = bounds.x + min(3.0, bounds.width)
            usable_width = max(0.0, bounds.width - 6.0)
            for index, (indent_ratio, width_ratio) in enumerate(buckets):
                if width_ratio <= 0.0 or usable_width <= 0.0:
                    continue
                x = inner_x + (usable_width * indent_ratio)
                width = min(
                    max(1.0, usable_width * width_ratio),
                    max(0.0, bounds.right - x - 2.0),
                )
                if width <= 0.0:
                    continue
                root.add(
                    SceneNode(
                        key=f"{self.key}:minimap:bucket:{index}",
                        kind=SceneNodeKind.RECTANGLE,
                        bounds=Rect(
                            x,
                            bounds.y + (index * row_height),
                            width,
                            max(1.0, min(row_height, _MINIMAP_ROW_HEIGHT)),
                        ),
                        z_index=5,
                        fill=self._minimap_foreground,
                        hit_testable=False,
                    )
                )

        root.add(
            SceneNode(
                key=f"{self.key}:minimap:viewport",
                kind=SceneNodeKind.RECTANGLE,
                bounds=viewport,
                z_index=4,
                fill=self._minimap_viewport,
                hit_testable=False,
            )
        )

    def _minimap_buckets(self, bounds: Rect) -> tuple[tuple[float, float], ...]:
        bucket_count = min(
            self.line_count,
            _MAX_MINIMAP_BUCKETS,
            max(1, int(bounds.height / _MINIMAP_ROW_HEIGHT)),
        )
        if (
            self._minimap_cache_value == self._value
            and self._minimap_cache_bucket_count == bucket_count
        ):
            return self._minimap_cache

        lines = self._lines()
        total = max(1, len(lines))
        buckets: list[tuple[float, float]] = []
        max_columns = 120.0
        for index in range(bucket_count):
            start = (index * total) // bucket_count
            stop = max(start + 1, ((index + 1) * total) // bucket_count)
            sample = [line for line in lines[start:stop] if line.strip()]
            if not sample:
                buckets.append((0.0, 0.0))
                continue
            indent = min(len(line) - len(line.lstrip(" \t")) for line in sample)
            longest = max(len(line.rstrip()) for line in sample)
            indent_ratio = min(float(indent), max_columns * 0.35) / max_columns
            width_ratio = min(max(1.0, float(longest - indent)), max_columns) / max_columns
            buckets.append((indent_ratio, width_ratio))

        self._minimap_cache_value = self._value
        self._minimap_cache_bucket_count = bucket_count
        self._minimap_cache = tuple(buckets)
        return self._minimap_cache

    def _minimap_bounds(self) -> Rect:
        content = super()._content_bounds()
        if not self._show_minimap:
            return Rect(content.right, content.y, 0.0, content.height)
        gutter = self._gutter_width() if self._show_line_numbers else 0.0
        minimum_editor_width = self._estimated_char_width() * 4.0
        available = max(0.0, content.width - gutter - minimum_editor_width)
        width = min(self._minimap_width, available)
        return Rect(content.right - width, content.y, width, content.height)

    def _minimap_geometry(self, bounds: Rect) -> tuple[float, Rect]:
        total = self.line_count
        capacity = self._visible_line_capacity()
        document_height = min(bounds.height, total * _MINIMAP_ROW_HEIGHT)
        height = min(document_height, max(4.0, document_height * capacity / total))
        max_offset = self._max_scroll_offset(capacity)
        progress = min(1.0, self._scroll_offset / max_offset) if max_offset else 0.0
        top = bounds.y + progress * (document_height - height)
        return document_height, Rect(bounds.x, top, bounds.width, height)

    def _scroll_minimap_to_y(self, y: float) -> bool:
        bounds = self._minimap_bounds()
        document_height, viewport = self._minimap_geometry(bounds)
        if document_height <= 0.0:
            return False
        if self._minimap_grab_fraction is not None:
            travel = document_height - viewport.height
            delta = y - (viewport.y + self._minimap_grab_fraction * viewport.height)
            if travel <= 0.0 or math.isclose(delta, 0.0, abs_tol=1e-9):
                return False
            return self._scroll_by_dips(delta / travel * self._max_scroll_offset())
        ratio = min(1.0, max(0.0, (float(y) - bounds.y) / document_height))
        capacity = self._visible_line_capacity()
        max_start = max(0, self.line_count - capacity)
        target_start = int(round(ratio * max_start))
        return self.scroll_to_line(target_start + 1)

    def _on_pointer_down(self, event: Event) -> None:
        if event.source is not self or event.default_prevented:
            return
        self._tab_moves_focus = False
        native = self._platform_event(event, PlatformEventKind.POINTER_DOWN)
        if (
            self.enabled
            and self._show_minimap
            and native is not None
            and native.button is PointerButton.LEFT
            and native.x is not None
            and native.y is not None
        ):
            bounds = self._minimap_bounds()
            if (
                bounds.width > 0.0
                and bounds.x <= native.x <= bounds.right
                and bounds.y <= native.y <= bounds.bottom
            ):
                window = self.mounted_window
                if window is not None:
                    path = window._component_path_for_component(self)
                    if not path or any(not item.visible or not item.enabled for item in path):
                        return
                document_height, viewport = self._minimap_geometry(bounds)
                self._minimap_grab_fraction = None
                if (0.0 < viewport.height < document_height
                        and viewport.y <= native.y <= viewport.bottom):
                    self._minimap_grab_fraction = (native.y - viewport.y) / viewport.height
                self._minimap_dragging = True
                if window is not None:
                    window.capture_pointer(self)
                if self._minimap_dragging:
                    self._scroll_minimap_to_y(native.y)
                event.prevent_default()
                return
        super()._on_pointer_down(event)

    def _on_minimap_pointer_move(self, event: Event) -> None:
        native = self._platform_event(event, PlatformEventKind.POINTER_MOVE)
        if (
            self.enabled
            and self._minimap_dragging
            and native is not None
            and native.y is not None
        ):
            self._scroll_minimap_to_y(native.y)
            event.prevent_default()

    def _on_minimap_pointer_up(self, event: Event) -> None:
        native = self._platform_event(event, PlatformEventKind.POINTER_UP)
        if (
            native is None
            or native.button is not PointerButton.LEFT
            or not self._minimap_dragging
        ):
            return
        if self.enabled and native.y is not None:
            self._scroll_minimap_to_y(native.y)
        self._end_minimap_drag(self.mounted_window)
        event.prevent_default()
        self.invalidate(reason="minimap_pointer_up")

    def _on_focus_lost(self, event: Event) -> None:
        self._tab_moves_focus = False
        self._held_escape_key = None
        super()._on_focus_lost(event)
        if self._minimap_dragging:
            self._end_minimap_drag(self.mounted_window)
            self.invalidate(reason="minimap_focus_lost")

    def _selection_capture_lost(self, event: Event) -> None:
        self._minimap_dragging = False
        super()._selection_capture_lost(event)

    def on_unmount(self, window: Window) -> None:
        self._end_minimap_drag(window)
        super().on_unmount(window)

    def on_update(self, *, reason: str, source: Component) -> None:
        super().on_update(reason=reason, source=source)
        if self._minimap_dragging and not (self.enabled and self.visible):
            self._end_minimap_drag(self.mounted_window)

    def _end_minimap_drag(self, window: Window | None) -> None:
        if self._minimap_dragging:
            self._minimap_dragging = False
            if window is not None:
                window.release_pointer_capture(self)

    def _content_bounds(self) -> Rect:
        content = super()._content_bounds()
        gutter = self._gutter_width() if self._show_line_numbers else 0.0
        minimap = self._minimap_bounds().width if self._show_minimap else 0.0
        return Rect(
            content.x + gutter,
            content.y,
            max(0.0, content.width - gutter - minimap),
            content.height,
        )

    def _gutter_width(self) -> float:
        digits = len(str(max(1, self.line_count)))
        natural = self._multiline_layout("9" * digits).width + (2.0 * self._gutter_padding)
        return max(self._min_gutter_width, natural)

    def _first_visible_line_index(self, capacity: int | None = None) -> int:
        visible_lines = self._visible_line_capacity() if capacity is None else max(1, capacity)
        max_start = max(0, self.line_count - visible_lines)
        start = int(self._scroll_offset / self._line_height())
        return max(0, min(start, max_start))

    def _multiline_view_start(self, visible_lines: int) -> int:
        self._clamp_scroll_offset(visible_lines)
        return self._first_visible_line_index(visible_lines)

    def _max_scroll_offset(self, visible_lines: int | None = None) -> float:
        capacity = (
            self._visible_line_capacity()
            if visible_lines is None
            else max(1, int(visible_lines))
        )
        return max(0, self.line_count - capacity) * self._line_height()

    def _clamp_scroll_offset(self, visible_lines: int | None = None) -> None:
        self._scroll_offset = min(
            max(0.0, self._scroll_offset),
            self._max_scroll_offset(visible_lines),
        )

    def _scroll_by_dips(self, delta: float) -> bool:
        before = self._scroll_offset
        self._scroll_offset = min(
            max(0.0, before + float(delta)),
            self._max_scroll_offset(),
        )
        changed = not math.isclose(before, self._scroll_offset, abs_tol=1e-9)
        if changed:
            self._sync_editor_accessibility()
            self.invalidate(reason="editor_scroll")
        return changed

    def _ensure_caret_visible(self) -> None:
        capacity = self._visible_line_capacity()
        line_starts = self._line_starts()
        caret_line = self._line_index_for_position(self._caret, line_starts)
        first = self._first_visible_line_index(capacity)
        if caret_line < first:
            self._scroll_offset = caret_line * self._line_height()
        elif caret_line >= first + capacity:
            self._scroll_offset = (
                caret_line - capacity + 1
            ) * self._line_height()
        self._clamp_scroll_offset(capacity)

    def _move_caret(self, index: int, *, extend: bool) -> None:
        previous_offset = self._scroll_offset
        super()._move_caret(index, extend=extend)
        self._ensure_caret_visible()
        self._sync_editor_accessibility()
        if previous_offset != self._scroll_offset:
            self.invalidate(reason="editor_scroll")

    def _replace_range(self, start: int, end: int, text: str, *, input_event: Event) -> None:
        self._tab_moves_focus = False
        previous_offset = self._scroll_offset
        before = self._capture_snapshot()
        old_value = self._value
        super()._replace_range(start, end, text, input_event=input_event)
        if self._value == old_value:
            return
        if not self._history_suspended:
            self._remember_undo(before)
            self._redo_stack.clear()
        self._ensure_caret_visible()
        self._sync_editor_accessibility()
        if previous_offset != self._scroll_offset:
            self.invalidate(reason="editor_scroll")

    def _on_key_up(self, event: Event) -> None:
        native = self._platform_event(event, PlatformEventKind.KEY_UP)
        if native is not None and native.key_code == self._held_escape_key:
            self._held_escape_key = None

    def _on_key_down(self, event: Event) -> None:
        platform_event = self._platform_event(event, PlatformEventKind.KEY_DOWN)
        if (event.default_prevented or not self.enabled or platform_event is None
                or platform_event.key_code is None):
            return

        key = platform_event.key_code
        window = self.mounted_window
        escape = window._escape_key_code if window is not None else _VK_ESCAPE
        plain = not (platform_event.ctrl or platform_event.alt or platform_event.meta)
        if key == escape and plain and not platform_event.shift and not self._read_only:
            if self._held_escape_key == key or not self._tab_moves_focus:
                self._held_escape_key = key
                self._tab_moves_focus = True
                event.prevent_default()
            else:
                # A second, separate Escape is available to the enclosing dialog.
                self._tab_moves_focus = False
            return
        if platform_event.is_tab and plain:
            if self._read_only or self._tab_moves_focus:
                self._tab_moves_focus = False
                return
            if platform_event.shift:
                self._unindent(event)
            else:
                self._indent(event)
            event.prevent_default()
            return
        if key not in _SHIFT_KEYS:
            self._tab_moves_focus = False

        editing_key = platform_event.editing_key_code
        command_modifier = (
            platform_event.ctrl
            and not platform_event.alt
            and not platform_event.meta
        )
        if command_modifier and editing_key == _VK_Z:
            if not self._read_only:
                if platform_event.shift:
                    self.redo()
                else:
                    self.undo()
            event.prevent_default()
            return
        if command_modifier and editing_key == _VK_Y:
            if not self._read_only:
                self.redo()
            event.prevent_default()
            return

        super()._on_key_down(event)

    def _on_pointer_scroll(self, event: Event) -> None:
        if not self.enabled or not self.visible:
            return
        deltas = routed_scroll_deltas(event)
        if deltas is None:
            return
        delta_x, delta_y = deltas
        before = self._scroll_offset
        if delta_y:
            self._scroll_offset = min(
                max(0.0, before + delta_y),
                self._max_scroll_offset(),
            )
        consumed_y = self._scroll_offset - before
        if not math.isclose(consumed_y, 0.0, abs_tol=1e-9):
            self._sync_editor_accessibility()
            self.invalidate(reason="editor_scroll")
        update_scroll_residual(
            event,
            delta_x=delta_x,
            delta_y=delta_y - consumed_y,
            consumed=not math.isclose(consumed_y, 0.0, abs_tol=1e-9),
        )

    def _move_page(self, direction: int, *, extend: bool) -> None:
        self._move_vertical(direction * self._visible_line_capacity(), extend=extend)

    def _indent(self, event: Event) -> None:
        if self.selection_start != self.selection_end:
            self._indent_selected_lines(event)
            return
        if self._insert_spaces:
            line_start = self._value.rfind("\n", 0, self._caret) + 1
            column = self._caret - line_start
            count = self._tab_size - (column % self._tab_size)
            text = " " * count
        else:
            text = "\t"
        self._replace_selection(text, input_event=event)

    def _indent_selected_lines(self, event: Event) -> None:
        start, end = self._selected_line_bounds()
        block = self._value[start:end]
        prefix = (" " * self._tab_size) if self._insert_spaces else "\t"
        replacement = prefix + block.replace("\n", f"\n{prefix}")
        added_length = len(replacement) - len(block)
        if self._max_length is not None and len(self._value) + added_length > self._max_length:
            return
        self._replace_range(start, end, replacement, input_event=event)
        self.select(start, start + len(replacement))

    def _unindent(self, event: Event) -> None:
        if self.selection_start != self.selection_end:
            start, end = self._selected_line_bounds()
            block = self._value[start:end]
            replacement = "\n".join(self._unindent_line(line) for line in block.split("\n"))
            if replacement == block:
                return
            self._replace_range(start, end, replacement, input_event=event)
            self.select(start, start + len(replacement))
            return

        line_start = self._value.rfind("\n", 0, self._caret) + 1
        line_end = self._line_end(line_start)
        line = self._value[line_start:line_end]
        replacement = self._unindent_line(line)
        removed = len(line) - len(replacement)
        if removed <= 0:
            return
        original_caret = self._caret
        self._replace_range(line_start, line_start + removed, "", input_event=event)
        self._move_caret(max(line_start, original_caret - removed), extend=False)

    def _selected_line_bounds(self) -> tuple[int, int]:
        start = self.selection_start
        end = self.selection_end
        line_start = self._value.rfind("\n", 0, start) + 1
        probe = max(line_start, end - 1)
        newline = self._value.find("\n", probe)
        line_end = len(self._value) if newline < 0 else newline
        return (line_start, line_end)

    def _unindent_line(self, line: str) -> str:
        if line.startswith("\t"):
            return line[1:]
        spaces = len(line) - len(line.lstrip(" "))
        return line[min(spaces, self._tab_size) :]

    def _capture_snapshot(self) -> _EditorSnapshot:
        return _EditorSnapshot(
            value=self._value,
            caret=self._caret,
            selection_anchor=self._selection_anchor,
            scroll_offset=self._scroll_offset,
        )

    def _remember_undo(self, snapshot: _EditorSnapshot) -> None:
        if self._undo_stack and self._undo_stack[-1] == snapshot:
            return
        self._undo_stack.append(snapshot)
        self._trim_history(self._undo_stack)

    def _trim_history(self, stack: list[_EditorSnapshot]) -> None:
        if len(stack) > self._undo_limit:
            del stack[: len(stack) - self._undo_limit]

    def _restore_snapshot(self, snapshot: _EditorSnapshot, *, reason: str) -> None:
        old_value = self._value
        self._history_suspended = True
        try:
            self._value = snapshot.value
            self._caret = max(0, min(snapshot.caret, len(self._value)))
            anchor = snapshot.selection_anchor
            self._selection_anchor = (
                None
                if anchor is None
                else max(0, min(anchor, len(self._value)))
            )
            self._scroll_offset = snapshot.scroll_offset
            self._clamp_scroll_offset()
        finally:
            self._history_suspended = False
        self._sync_editor_accessibility()
        self.invalidate(reason=reason)
        if old_value != self._value:
            self.emit("changed", old_value=old_value, value=self._value, input_event=None)

    def _sync_editor_accessibility(self) -> None:
        line_starts = self._line_starts()
        caret_line = self._line_index_for_position(self._caret, line_starts)
        column = self._caret - line_starts[caret_line]
        visible_start, visible_end = self.visible_line_range
        syntax = ""
        if self._syntax_highlighting and self._language is not None:
            syntax = f"; syntax {self._language}"
        minimap = "; minimap on" if self._show_minimap else ""
        self.accessible_value_text = (
            f"{self.line_count} lines; caret line {caret_line + 1}, column {column + 1}; "
            f"visible lines {visible_start}-{visible_end}{syntax}{minimap}"
        )

    @staticmethod
    def _normalize_language(value: str | None) -> str | None:
        if value is None:
            return None
        normalized = str(value).strip().lower()
        if normalized in {"", "plain", "text", "none"}:
            return None
        aliases = {
            "py": "python",
            "python": "python",
            "json": "json",
        }
        try:
            return aliases[normalized]
        except KeyError as exc:
            raise ValueError(
                "language must be one of: python, py, json, plain, text, none."
            ) from exc

    @staticmethod
    def _validate_syntax_colors(
        value: Mapping[str, Color] | None,
    ) -> dict[str, Color]:
        colors = dict(_DEFAULT_SYNTAX_COLORS)
        if value is None:
            return colors
        for kind, color in value.items():
            if kind not in colors:
                raise ValueError(f"unknown syntax color kind: {kind!r}")
            if not isinstance(color, Color):
                raise TypeError("syntax color values must be Color instances.")
            colors[kind] = color
        return colors

    @staticmethod
    def _validate_tab_size(value: int) -> int:
        normalized = int(value)
        if normalized < 1 or normalized > 16:
            raise ValueError("tab_size must be between 1 and 16.")
        return normalized

    @staticmethod
    def _validate_undo_limit(value: int) -> int:
        normalized = int(value)
        if normalized < 1:
            raise ValueError("undo_limit must be at least 1.")
        return normalized


__all__ = ["CodeEditor"]
