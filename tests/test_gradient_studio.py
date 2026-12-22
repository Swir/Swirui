import ast
from pathlib import Path
from runpy import run_path

from swirui import App, ThemePackage, Window
from swirui.platforms import NullPlatformBackend
from swirui.rendering import LinearGradient


def test_gradient_studio_code_matches_preview_after_edits_and_reversal(monkeypatch):
    monkeypatch.setattr("swirui.app.create_platform_backend", NullPlatformBackend)
    monkeypatch.setattr(App, "run", lambda self: 0)
    demo = run_path(str(Path(__file__).parents[1] / "examples" / "gradient_studio.py"))
    cycle, source, code = demo["cycle"], demo["source"], demo["code"]
    with demo["app"]:
        initial = cycle.fill_gradient
        demo["fields"][0].value = "#214"
        assert not source.enabled and cycle.fill_gradient == initial
        demo["fields"][0].value = "ff1100"
        demo["middle"].value = 29
        demo["angle"].value = 127
        demo["gloss"].value = 36
        assert all(b.gloss == .36 for b in (cycle, demo["reverse"], source, *demo["presets"]))
        demo["reverse"].emit("click")
        demo["light"].checked = demo["reduced"].checked = True
        assert source.enabled and demo["name"].text == "Custom"
        assert cycle.effective_theme.reduced_motion
        source.emit("click")
        assert code.visible and code.read_only and not demo["fields"][0].visible
        tree = ast.parse(code.value)
        button = tree.body[-1].value
        style = {kw.arg: ast.literal_eval(kw.value) for kw in button.keywords
                 if kw.arg in {"corner_radius", "font_size", "gloss"}}
        assert style == {"corner_radius": cycle.effective_theme.control_radius,
                         "font_size": 20, "gloss": .36}
        call = next(node for node in ast.walk(tree) if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute) and node.func.attr == "from_srgb_hex")
        colors = [ast.literal_eval(arg) for arg in call.args]
        settings = {kw.arg: ast.literal_eval(kw.value) for kw in call.keywords}
        assert colors == ["#BC95FF", "#61C8FF", "#FF1100"]
        assert settings == {"angle": 127, "offsets": (0, .29, 1)}
        assert LinearGradient.from_srgb_hex(*colors, **settings) == cycle.fill_gradient
        cycle.emit("click")
        assert demo["name"].text == "Aurora"
        assert cycle.fill_gradient == LinearGradient.from_srgb_hex(
            *demo["palettes"]["Aurora"], **settings,
        )
        assert "#53F1CD" in code.value and "#FF1100" not in code.value
        source.emit("click")
        assert not code.visible and demo["fields"][0].visible
        demo["fields"][0].value = "000000"
        assert demo["contrast"].text.startswith("Low contrast")


def test_theme_export_uses_chosen_endpoint_and_keeps_last_good_file(monkeypatch, tmp_path):
    monkeypatch.setattr("swirui.app.create_platform_backend", NullPlatformBackend)
    monkeypatch.setattr(App, "run", lambda self: 0)
    output = tmp_path / "design.json"
    monkeypatch.setattr(Window, "choose_save_file", lambda *a, **kw: output)
    demo = run_path(str(Path(__file__).parents[1] / "examples" / "gradient_studio.py"))
    clock, save, cycle = demo["clock"], demo["save"], demo["cycle"]
    with demo["app"]:
        initial = cycle.fill_gradient
        cycle.emit("click")
        assert clock.tick(.19) == 1
        middle = cycle.fill_gradient
        assert middle != initial
        demo["light"].checked = True
        assert cycle.fill_gradient == middle
        save.emit("click")
        restored = ThemePackage.load(output)
        assert clock.active_count == 0 and restored.default_theme == "light"
        assert restored.default == demo["root"].theme
        for key in ("dark", "light"):
            style = restored.themes[key].button_style
            assert style.colors == demo["palettes"]["Sorbet"]
            assert style.gradient == cycle.fill_gradient and style.gradient != middle
            assert style.gloss == .8
        saved = output.read_bytes()
        demo["fields"][0].value = "#123"
        assert not save.enabled
        save.emit("click")
        assert output.read_bytes() == saved
        demo["fields"][0].value = "#123456"
        monkeypatch.setattr(Window, "choose_save_file", lambda *a, **kw: None)
        save.emit("click")
        assert not demo["status"].text and output.read_bytes() == saved
        monkeypatch.setattr(Window, "choose_save_file", lambda *a, **kw: tmp_path / "none" / "x")
        save.emit("click")
        assert "Could not save" in demo["status"].text and output.read_bytes() == saved
