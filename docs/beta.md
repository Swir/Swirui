# Windows desktop beta: 0.2.0b8

The beta is a usable, deliberately bounded desktop release, separate from the
full roadmap. Canonical roadmap completion remains 68%. See the
[release page](https://github.com/Swir/Swirui/releases/tag/v0.2.0b8) for publication
status, installation files and the actual qualification run.

On supported Windows/Python, install with
`python -m pip install --only-binary=:all: swirui==0.2.0b8`, then run
`python -m swirui doctor`, `python -m swirui demo` and `python -m swirui studio`.

## Supported scope

- Windows x64, 64-bit CPython 3.11–3.14, and a working wgpu-compatible graphics
  adapter/driver. The ABI3 wheel contains both Python API and native core.
- Retained core and professional widgets, layouts, reactive state, animation,
  keyboard/mouse editing, text clipboard, and Windows GPU materials/effects.
- Runtime/inherited themes, nine presets, custom JSON theme packages, Windows
  appearance synchronization, and decorative perspective surfaces.
- Edit color harmonies and gradient stops, apply shared button styles and
  preview translucent surfaces and two-sided satin lighting with `SilkLoop`.
- Try [welcome.py](../examples/welcome.py) in Polish or English. The example
  switches palettes, light and dark themes, language and motion at runtime.
  The examples ship in the source archive and are separate from Studio.
- Opt-in `SurfaceInteraction` for animated hover/press/keyboard-focus material
  feedback, with reduced motion, preserved child controls and bounded rendering.
- An integrated Studio showcase with dashboard, preview, editor, asset list,
  inspector, settings and console. Its CPU/GPU samples are generated demo data.
- Live comparison of dark and light variants, theme-package export and an
  installed `python -m swirui preview-theme FILE` command with F5 reload.
- File and folder pickers inherit the application theme. Narrow panes fit long
  names to their available width and return the original filesystem paths.
- Preview a draft HEX accent on Studio's Apply button. In tabbed editors,
  Ctrl+Page Up and Ctrl+Page Down switch tabs and preserve the edited text.
- On Windows, `ColorPicker` exchanges RGB and RGBA HEX codes with the clipboard.
  Short inspectors lay out four channels in two columns. Gray colors retain the
  chosen hue when saturation rises again.
- Page through long theme and command lists with Page Up and Page Down. Tab
  captions can use spare space from neighboring headers as a window narrows.
- Searchable theme variants show their accent swatches and fit long keys to
  the preview. Multiline notes support paging and keyboard selection by page.
- Multiline checkbox, radio and switch captions with optional automatic row
  height in managed layouts. Tab visits each radio group once and returns to
  its selected option.
- Arrow-key selection in radio groups, centered checkbox ticks and indicators
  that use the theme’s disabled colors when controls are locked.
- Synchronized switch travel and track fades, responsive headings and shared gradient scales
  for sliders, progress bars and rings.
- An installed-package demo (`python -m swirui demo`) and read-only installation
  diagnostics (`python -m swirui doctor`, optionally `--json`). No checkout or
  compiler is required to run the Windows wheel.

## Boundaries

Linux/X11 and macOS/Cocoa window backends have native smoke coverage, but their
GPU presentation and Wayland are not part of this desktop beta. The portable
wheel is intended for Python models/tooling and tests on those systems.

Perspective layers are decoration; a general 3D viewport, models, interactive
3D widgets, a production visual application builder, WebView and PdfViewer are
outside beta scope. Studio is an integrated showcase, not a project compiler
or full IDE.
Markdown implementation exists, while its roadmap closeout remains tracked by
PR #189. OS screen-reader integration, IME, touch/pen and full internationalization
are unfinished; beta adoption must account for those limitations. Some advanced
media widgets still use explicit styling rather than complete theme inheritance.
API changes may occur during beta. No universal FPS or hardware guarantee is made.

## Qualification

The release workflow must pass Ruff, mypy and pytest on Python 3.11–3.14,
Windows Rust tests, and the full installed native-wheel suite. A separate empty
environment installs only that wheel, then runs diagnostics and a real native
gallery and Studio smoke tests from outside the source checkout. Portable/native wheels and
sdist must contain identical Python sources and pass metadata checks.

PR checks qualify a candidate without publishing it. Publication requires a new
matching release tag and the existing PyPI Trusted Publisher. Published files
are never overwritten. Actual CI run links and publication status belong in the
release notes; this checklist alone is not evidence of a successful run.

For a bug report, include the version, `python -m swirui doctor --json`, a minimal
program, reproduction steps and the graphics error if applicable. Diagnostics
load the extension but do not claim a rendered frame; `demo --smoke-test` checks
the latter explicitly.
