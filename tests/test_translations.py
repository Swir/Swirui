import pytest

from swirui import App, Button, Component, Label, Window, computed, mount, state_transaction
from swirui.platforms import NullPlatformBackend
from swirui.rendering import NullRenderer, Rect
from swirui.translations import Translations


@pytest.fixture
def translations():
    return Translations({
        "pl": {"title": "Kolory", "apply": "Zastosuj", "hint": ""},
        "en": {"title": "Colors", "apply": "Apply", "hint": "Preview",
               "count": "Stop {number} of {total}"},
        "fr": {"title": "Couleurs"},
    }, language="en", fallback="en")


def test_key_fallback_uses_the_explicit_language_and_preserves_empty_text(translations):
    assert translations.languages == ("pl", "en", "fr")
    translations.language = "pl"
    assert translations.text("title") == "Kolory"
    assert translations.text("hint") == ""
    assert translations.text("count", total=7, number=2) == "Stop 2 of 7"
    with pytest.raises(KeyError, match="missing"):
        translations.text("missing")
    with pytest.raises(KeyError, match="total"):
        translations.text("count", number=1)


def test_catalogs_are_local_snapshots_and_values_are_never_reparsed():
    source = {"en": {"caption": "{{{key}}}"}}
    first = Translations(source)
    source["en"]["caption"] = "changed"
    assert first.text("caption", key="{x.y}") == "{{x.y}}"
    assert Translations(source).text("caption") == "changed"
    with pytest.raises(TypeError):
        first.text("caption", key=object())


@pytest.mark.parametrize("template", [
    "{}", "{0}", "{user.name}", "{user[0]}", "{user!r}", "{user:>{width}}", "unclosed {",
])
def test_catalog_rejects_fields_other_than_plain_names(template):
    with pytest.raises(ValueError):
        Translations({"en": {"caption": template}})


def test_unsupported_language_does_not_change_state_or_notify(translations):
    for option in ("language", "fallback"):
        with pytest.raises(ValueError, match="xx"):
            Translations({"en": {}}, **{option: "xx"})
    events = []
    translations.subscribe(events.append)
    with pytest.raises(ValueError, match="xx"):
        translations.language = "xx"
    assert translations.language == "en" and events == []


def test_reactive_reads_and_nested_language_changes_coalesce(translations):
    title = computed(lambda: translations.text("title"))
    language = computed(lambda: translations.language)
    events = []
    unsubscribe = translations.subscribe(events.append)
    with state_transaction():
        translations.language = "pl"
        translations.language = "fr"
        assert translations.text("title") == "Couleurs" and not events
    assert (language.value, title.value) == ("fr", "Couleurs")
    translations.language = "fr"
    unsubscribe()
    unsubscribe()
    translations.language = "en"
    assert events == ["fr"]
    assert (language.value, title.value) == ("en", "Colors")


def test_language_switch_rebuilds_two_mounted_captions_once(translations):
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window(width=300, height=150))
    title = Label("", bounds=Rect(10, 10, 240, 32))
    action = Button("", bounds=Rect(10, 60, 180, 44))
    runtime = mount(window, Component().add(title, action))

    def localize(_language):
        title.text = translations.text("title")
        action.text = translations.text("apply")

    with app:
        initial = runtime.generation
        unsubscribe = translations.subscribe(localize, immediate=True)
        assert (title.text, action.text) == ("Colors", "Apply")
        assert runtime.generation == initial + 1
        translations.language = "pl"
        assert runtime.generation == initial + 2
        assert (title.accessible_name, action.accessible_name) == ("Kolory", "Zastosuj")
        captions = {node.text for node in window.scene.walk() if node.text}
        assert {"Kolory", "Zastosuj"} <= captions
        unsubscribe()
