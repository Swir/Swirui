"""Reactive, application-local message catalogs."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from string import Formatter

from .core import State, state_transaction


class Translations:
    """Switch UI language without changing the process locale.

    Catalogs are copied at construction. Use named fields such as ``{count}``
    and double braces for literal braces. Preformat dates and numbers in the
    application when they require language-specific formatting.
    """

    def __init__(
        self,
        catalogs: Mapping[str, Mapping[str, str]],
        *,
        language: str = "en",
        fallback: str = "en",
    ) -> None:
        self._catalogs: dict[str, dict[str, str]] = {}
        formatter = Formatter()
        for name, messages in catalogs.items():
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Language names must be non-empty strings.")
            if not isinstance(messages, Mapping):
                raise TypeError("Each language requires a mapping of messages.")
            catalog = dict(messages)
            for key, template in catalog.items():
                if not isinstance(key, str) or not isinstance(template, str):
                    raise TypeError("Message keys and templates must be strings.")
                for _, field, spec, conversion in formatter.parse(template):
                    if field is not None and (not field.isidentifier() or spec or conversion):
                        raise ValueError(f"Use simple named fields in {name!r} message {key!r}.")
            self._catalogs[name] = catalog
        self._check_language(fallback)
        self._check_language(language)
        self._fallback = self._catalogs[fallback]
        self._language = State(language)

    def _check_language(self, language: str) -> None:
        if language not in self._catalogs:
            raise ValueError(f"Unsupported language: {language!r}")

    @property
    def languages(self) -> tuple[str, ...]:
        """Return the available languages in catalog order."""
        return tuple(self._catalogs)

    @property
    def language(self) -> str:
        """Read the active language as a reactive dependency."""
        return self._language.value

    @language.setter
    def language(self, language: str) -> None:
        self._check_language(language)
        with state_transaction():
            self._language.set(language)

    def text(self, key: str, /, **values: str | int | float | bool) -> str:
        """Resolve and format a message. Missing keys and fields raise KeyError."""
        messages = self._catalogs[self.language]
        template = messages[key] if key in messages else self._fallback[key]
        if any(type(value) not in (str, int, float, bool) for value in values.values()):
            raise TypeError("Message values must be plain strings, numbers or booleans.")
        return template.format_map(values)

    def subscribe(
        self, callback: Callable[[str], None], *, immediate: bool = False,
    ) -> Callable[[], None]:
        """Observe language changes and return a function that detaches the callback."""
        with state_transaction():
            return self._language.subscribe(callback, immediate=immediate)
