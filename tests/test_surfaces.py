import pytest

from swirui import (
    App,
    Button,
    Card,
    Component,
    Frame,
    GlassCard,
    Label,
    Panel,
    Window,
    mount,
    state_transaction,
)
from swirui.core import AccessibilityRole, Event
from swirui.platforms import NullPlatformBackend
from swirui.rendering import (
    Bloom,
    Color,
    DropShadow,
    DynamicShadow,
    FrostedGlass,
    Glow,
    NullRenderer,
    Point,
    Rect,
    SceneNodeKind,
)
from swirui.widgets import compile_component_scene


def _node(scene: object, key: str) -> object:
    return next(node for node in scene.walk() if node.key == key)  # type: ignore[attr-defined]


def test_panel_compiles_surface_border_and_widget_children() -> None:
    root = Component("root")
    panel = Panel(
        key="panel",
        bounds=Rect(20.0, 20.0, 280.0, 150.0),
        border_width=2.0,
        corner_radius=14.0,
        clip_to_bounds=True,
        accessible_name="Settings panel",
    )
    label = Label("Retained child", key="panel-label", bounds=Rect(42.0, 46.0, 180.0, 28.0))
    panel.add(label)
    root.add(panel)

    scene = compile_component_scene(root, width=360.0, height=220.0)

    assert scene is not None
    panel_node = next(node for node in scene.walk() if node.key == "panel")
    border = next(node for node in scene.walk() if node.key == "panel:border")
    surface = next(node for node in scene.walk() if node.key == "panel:surface")
    content = next(node for node in scene.walk() if node.key == "panel-label")
    assert panel_node.kind is SceneNodeKind.GROUP
    assert panel_node.clip_to_bounds is True
    assert panel_node.hit_testable is False
    assert border.kind is SceneNodeKind.RECTANGLE
    assert surface.kind is SceneNodeKind.RECTANGLE
    assert content.kind is SceneNodeKind.TEXT
    assert panel.accessibility_role is AccessibilityRole.GROUP
    assert scene.hit_test(Point(52.0, 54.0)) is None


def test_frame_is_border_only_and_preserves_child_content() -> None:
    root = Component("root")
    frame = Frame(key="frame", bounds=Rect(12.0, 14.0, 240.0, 120.0))
    child = Label("Inside", key="inside", bounds=Rect(28.0, 32.0, 100.0, 24.0))
    frame.add(child)
    root.add(frame)

    scene = compile_component_scene(root, width=300.0, height=180.0)

    assert scene is not None
    keys = {node.key for node in scene.walk()}
    assert "frame:border" in keys
    assert "frame:surface" not in keys
    assert "inside" in keys


def test_card_adds_noninteractive_retained_shadow_below_surface() -> None:
    root = Component("root")
    card = Card(
        key="card",
        bounds=Rect(30.0, 30.0, 260.0, 150.0),
        accessible_name="Summary card",
    )
    card.add(Label("Summary", key="card-title", bounds=Rect(54.0, 54.0, 160.0, 28.0)))
    root.add(card)

    scene = compile_component_scene(root, width=360.0, height=240.0)

    assert scene is not None
    card_node = next(node for node in scene.walk() if node.key == "card")
    shadow = next(node for node in scene.walk() if node.key == "card:shadow")
    shadow_layers = [node for node in scene.walk() if node.key.startswith("card:shadow:layer:")]
    surface = next(node for node in scene.walk() if node.key == "card:surface")
    assert card_node.kind is SceneNodeKind.GROUP
    assert shadow.kind is SceneNodeKind.GROUP
    assert shadow.hit_testable is False
    assert len(shadow_layers) == 8
    assert all(node.hit_testable is False for node in shadow_layers)
    assert shadow.z_index < surface.z_index
    assert isinstance(card.shadow, DropShadow) and card.glow is None


@pytest.mark.parametrize(("shadow", "glow"), [
    (DropShadow(steps=3), Glow(steps=5)),
    (DynamicShadow(elevation=9), Bloom(steps=8)),
])
def test_card_paints_shadow_and_glow_behind_border_without_intercepting_hits(shadow, glow):
    bounds = Rect(40, 40, 240, 140)
    card = Card(key="card", bounds=bounds, shadow=shadow, glow=glow)
    card.add(Button("Open", key="open", bounds=Rect(70, 70, 100, 40)))
    scene = compile_component_scene(card, width=320, height=220)
    nodes = {node.key: node for node in scene.walk()}
    shade, light = nodes["card:shadow"], nodes["card:glow"]
    border, face = nodes["card:border"], nodes["card:surface"]
    assert shade.z_index < light.z_index < border.z_index < face.z_index
    for group, effect in ((shade, shadow), (light, glow)):
        assert group == effect.to_scene_node(
            group.key, bounds, corner_radius=card.corner_radius, z_index=group.z_index,
        )
        assert all(not node.hit_testable for node in group.walk())
    assert scene.hit_test(Point(36, 90)) is None
    assert scene.hit_test(Point(80, 90)).key == "open"


def test_mounted_card_updates_effects_once_per_change_and_can_disable_both():
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window(width=320, height=220))
    card = Card(key="card", bounds=Rect(40, 40, 240, 140), shadow=DropShadow(), show_shadow=False)
    runtime = mount(window, card)
    with app:
        assert card.shadow is None and card.glow is None
        generation = runtime.generation
        card.glow = Bloom(intensity=.6)
        assert runtime.generation == generation + 1
        assert "card:glow:core" in {node.key for node in window.scene.walk()}
        card.shadow = DynamicShadow(elevation=7)
        assert runtime.generation == generation + 2
        assert "card:shadow" in {node.key for node in window.scene.walk()}
        card.glow = Bloom(intensity=.6)
        card.shadow = DynamicShadow(elevation=7)
        assert runtime.generation == generation + 2
        with state_transaction():
            card.shadow = None
            card.glow = None
        assert runtime.generation == generation + 3
        assert {node.key for node in window.scene.walk()} == {"card", "card:border", "card:surface"}


@pytest.mark.parametrize(("name", "invalid"), [("glow", DropShadow()), ("shadow", Glow())])
def test_card_rejects_wrong_effect_types_without_mutating_or_invalidating(name, invalid):
    bounds = Rect(40, 40, 240, 140)
    with pytest.raises(TypeError):
        Card(bounds=bounds, **{name: invalid})
    card = Card(bounds=bounds, glow=Glow())
    previous = getattr(card, name)
    changes = []
    card.on("invalidated", changes.append)
    with pytest.raises(TypeError):
        setattr(card, name, invalid)
    assert getattr(card, name) == previous and not changes


def test_glass_card_reuses_backdrop_material_and_keeps_child_sharp() -> None:
    root = Component("root")
    material = FrostedGlass(blur_radius=18.0)
    glass = GlassCard(
        key="glass",
        bounds=Rect(24.0, 24.0, 300.0, 170.0),
        material=material,
        accessible_name="Glass status card",
    )
    label = Label("Foreground", key="glass-label", bounds=Rect(48.0, 54.0, 180.0, 30.0))
    glass.add(label)
    root.add(glass)
    invalidations: list[Event] = []
    root.on("invalidated", invalidations.append)

    scene = compile_component_scene(root, width=380.0, height=240.0)

    assert scene is not None
    glass_node = next(node for node in scene.walk() if node.key == "glass")
    tint = next(node for node in scene.walk() if node.key == "glass:tint")
    content = next(node for node in scene.walk() if node.key == "glass-label")
    assert glass_node.kind is SceneNodeKind.BACKDROP_BLUR
    assert glass_node.blur_radius == 18.0
    assert glass_node.hit_testable is False
    assert tint.z_index < content.z_index
    assert glass.accessibility_role is AccessibilityRole.GROUP

    glass.material = FrostedGlass(blur_radius=26.0, tint=Color.from_hex("#0A2444AA"))

    assert invalidations[-1].data["component"] is glass
    assert invalidations[-1].data["reason"] == "material"
    updated = compile_component_scene(root, width=380.0, height=240.0)
    assert updated is not None
    assert next(node for node in updated.walk() if node.key == "glass").blur_radius == 26.0


def test_panel_rejects_border_that_cannot_fit_bounds() -> None:
    panel = Panel(
        bounds=Rect(0.0, 0.0, 20.0, 20.0),
        border_width=11.0,
    )
    with pytest.raises(ValueError, match="border_width"):
        panel.build_scene_node()
