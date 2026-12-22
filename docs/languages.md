# Switch languages in a running app

In this development checkout, [Gradient Lab](../examples/gradient_lab.py)
and [Focus](../examples/aurora_focus.py) open in English by default.
Select **PL** to switch to Polish or **EN** to return to English. To
start in Polish, run either example with `--lang pl`.

```console
python examples/gradient_lab.py --lang pl
python examples/aurora_focus.py examples/themes/opal.swirui-theme.json --lang pl
```

Try switching while editing a color. The field keeps its current text,
including an incomplete HEX value. The validation message changes language.
In Focus, the timer keeps the same deadline. Theme files keep the author's
original names and metadata.

## A three-language window

This example uses one catalog per window. It updates the captions in place,
so focus stays on the selected control. Save the code in a Python file
and run it with the native build of this branch.

![Greeting in Spanish with the EN, PL and ES selector focused](screenshots/language-switch.png)

```python
import swirui as ui
from swirui.rendering import Rect

words = ui.Translations({
    "en": {"language": "Language", "hello": "Welcome, {name}"},
    "pl": {"language": "Język", "hello": "Witaj, {name}"},
    "es": {"language": "Idioma", "hello": "Hola, {name}"},
})

app = ui.App("SwirUI")
window = app.add_window(ui.Window(width=440, height=180))
clock = ui.AnimationController(app, window)
root = ui.Panel(bounds=Rect(0, 0, 440, 180), theme=ui.FUTURE_DARK)
greeting = ui.Label("", bounds=Rect(24, 24, 392, 52), font_size=26, text_align="center")
choice = ui.SegmentedControl(
    tuple(code.upper() for code in words.languages),
    bounds=Rect(108, 98, 224, 42),
    animations=clock,
)

def translate(language):
    choice.selected_index = words.languages.index(language)
    choice.accessible_name = words.text("language")
    greeting.text = words.text("hello", name="Alex")

def select(event):
    words.language = words.languages[event.data["index"]]

detach = words.subscribe(translate, immediate=True)
choice.on("changed", select)
root.add(greeting, choice)
ui.mount(window, root)
try:
    app.run()
finally:
    detach()
    clock.dispose()
```

## Message catalogs

- `Translations` copies the supplied dictionaries. The initial language
  and fallback both default to `"en"`. Specify `language=` and `fallback=`
  explicitly if your catalog uses different keys.
- `text(key, **values)` looks in the active language and then the fallback.
  An unknown message or missing placeholder raises `KeyError`. Assigning
  an unknown language raises `ValueError` and leaves the selection intact.
- Use simple named fields such as `{name}` with strings, integers, floats
  or booleans. Double braces produce literal braces. Format dates, decimal
  separators and units in your application. The process locale stays unchanged.
- Set `words.language = "pl"` from code or from a control. A subscriber
  receives the new language once per change. Use `immediate=True` to apply
  the initial captions too. Updates share a UI transaction. The return value
  is an unsubscribe function.
- Keep message keys in application state so a visible error, pause message
  or confirmation can be translated after it appears. Update accessible
  names and descriptions alongside visible captions. Both `ColorPicker`
  and `ColorPlane` accept `set_channel_labels(hue="Barwa", saturation="Nasycenie",
  value="Jasność", alpha="Krycie", description="Kanał koloru")`.

## Single-choice controls

`SegmentedControl` accepts two or more short, single-line labels. It also
works for tools, display modes and other choices. Read or set
`selected_index` to select one option. The `changed` event includes
`index`, `old_index`, `value` and `old_value`. The values are the displayed
labels. Choosing the same index twice emits no second event.

Tab focuses the group. Left and Right cycle through the choices. Home and End
select the first and last. A supplied animation controller slides the
highlight. The selected value changes immediately, and themes with
`reduced_motion=True` skip the slide. Accessible choices keep their complete
labels even in a narrow layout.
