"""Text-input filtering shared by retained cell editors."""

import re

# Tabs and line breaks have editor-specific handling.
_KEY_CONTROLS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def strip_key_controls(text: str) -> str:
    """Discard control characters from translated keystrokes such as Backspace."""
    return _KEY_CONTROLS.sub("", text)
