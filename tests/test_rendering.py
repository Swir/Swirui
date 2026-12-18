import pytest

from swirui.rendering import (
    Color,
    CornerRadius,
    FrameScheduler,
    Point,
    Rect,
    RenderNode,
    RenderTree,
    Scene,
    SceneNode,
    SceneNodeKind,
)


def test_geometry_and_color_primitives() -> None:
    rect = Rect(10, 20, 100, 50)

    assert rect.contains(Point(10, 20))
    assert rect.contains(Point(110, 70))
    assert not rect.contains(Point(111, 70))
    assert rect.intersects(Rect(100, 60, 20, 20))
    assert not rect.intersects(Rect(200, 200, 10, 10))
    assert rect.intersection(Rect(80, 40, 60, 60)) == Rect(80, 40, 30, 30)
    assert rect.intersection(Rect(200, 200, 10, 10)) is None

    color = Color.from_hex("#00A8FFFF")
    assert color == Color(0.0, 168 / 255.0, 1.0, 1.0)
    assert color.with_alpha(0.5).a == 0.5
    assert CornerRadius.uniform(12).bottom_left == 12


def test_scene_nodes_share_only_immutable_geometry_defaults() -> None:
    a = SceneNode("a", SceneNodeKind.GROUP, Rect(0, 0, 10, 10))
    b = SceneNode("b", SceneNodeKind.GROUP, a.bounds)
    assert a.transform is b.transform
    assert a.corner_radius is b.corner_radius
    assert a.children is not b.children
    a.corner_radius = CornerRadius.uniform(3)
    a.transform = a.transform.translation(3, 2)
    assert b.corner_radius == CornerRadius() and b.transform.is_identity


def test_scene_membership_uses_identity_independent_of_paint_order() -> None:
    box = Rect(0, 0, 10, 10)
    root = SceneNode("root", SceneNodeKind.GROUP, box)
    back = SceneNode("back", SceneNodeKind.GROUP, box, z_index=-1)
    front = SceneNode("front", SceneNodeKind.GROUP, box)
    twin = SceneNode("front", SceneNodeKind.GROUP, box)
    root.add(front, back)
    assert root.contains(root) and root.contains(front)
    assert front == twin and not root.contains(twin)
    assert [item.key for item in root.walk()] == ["root", "back", "front"]
    assert root.children == [front, back]
    # Cycle checks must not depend on the recursion limit of the painter's walk.
    tail = back
    for i in range(1200):
        child = SceneNode(str(i), SceneNodeKind.GROUP, box)
        tail.add(child)
        tail = child
    assert root.contains(tail) and not root.contains(twin)
    with pytest.raises(ValueError, match="cycle"):
        tail.add(root)


def test_render_tree_orders_children_by_z_index() -> None:
    root = RenderNode("root", Rect(0, 0, 100, 100))
    front = RenderNode("front", Rect(0, 0, 10, 10), z_index=10)
    back = RenderNode("back", Rect(0, 0, 10, 10), z_index=-1)
    hidden = RenderNode("hidden", Rect(0, 0, 10, 10), visible=False)
    root.add(front, hidden, back)

    tree = RenderTree(root)

    assert [node.key for node in tree.walk()] == ["root", "back", "hidden", "front"]
    assert [node.key for node in tree.walk(visible_only=True)] == ["root", "back", "front"]

    tree.invalidate()
    assert tree.generation == 1


def test_render_tree_rejects_cycles() -> None:
    root = RenderNode("root", Rect(0, 0, 100, 100))
    child = RenderNode("child", Rect(0, 0, 10, 10))
    root.add(child)

    with pytest.raises(ValueError, match="cycle"):
        child.add(root)


def test_scene_validates_specialized_nodes() -> None:
    root = SceneNode("root", SceneNodeKind.GROUP, Rect(0, 0, 800, 600))
    card = SceneNode(
        "card",
        SceneNodeKind.RECTANGLE,
        Rect(20, 20, 300, 180),
        fill=Color.from_hex("#101824"),
        corner_radius=CornerRadius.uniform(20),
    )
    text = SceneNode("title", SceneNodeKind.TEXT, Rect(40, 40, 200, 40), text="SwirUI")
    root.add(card, text)
    scene = Scene(800, 600, root)

    assert [node.key for node in scene.walk()] == ["root", "card", "title"]

    with pytest.raises(ValueError, match="text content"):
        SceneNode("invalid", SceneNodeKind.TEXT, Rect(0, 0, 10, 10))


def test_scene_composited_walk_inherits_opacity_and_nested_clips() -> None:
    root = SceneNode(
        "root",
        SceneNodeKind.GROUP,
        Rect(0, 0, 500, 400),
        opacity=0.8,
    )
    outer = SceneNode(
        "outer",
        SceneNodeKind.GROUP,
        Rect(40, 50, 240, 180),
        opacity=0.5,
        clip_to_bounds=True,
    )
    inner = SceneNode(
        "inner",
        SceneNodeKind.GROUP,
        Rect(100, 20, 240, 160),
        opacity=0.5,
        clip_to_bounds=True,
    )
    child = SceneNode(
        "child",
        SceneNodeKind.RECTANGLE,
        Rect(60, 70, 300, 120),
        fill=Color.from_hex("#55AAFF"),
        opacity=0.5,
    )
    inner.add(child)
    outer.add(inner)
    root.add(outer)

    composited = {
        node.key: (opacity, clip) for node, opacity, clip in Scene(500, 400, root).walk_composited()
    }

    assert composited["root"] == (pytest.approx(0.8), None)
    assert composited["outer"] == (pytest.approx(0.4), Rect(40, 50, 240, 180))
    assert composited["inner"] == (pytest.approx(0.2), Rect(100, 50, 180, 130))
    assert composited["child"] == (pytest.approx(0.1), Rect(100, 50, 180, 130))


def test_scene_composited_walk_prunes_empty_clipped_subtree() -> None:
    root = SceneNode("root", SceneNodeKind.GROUP, Rect(0, 0, 500, 400))
    outer = SceneNode(
        "outer",
        SceneNodeKind.GROUP,
        Rect(20, 20, 80, 80),
        clip_to_bounds=True,
    )
    outside = SceneNode(
        "outside",
        SceneNodeKind.GROUP,
        Rect(200, 200, 80, 80),
        clip_to_bounds=True,
    )
    outside.add(
        SceneNode(
            "never",
            SceneNodeKind.RECTANGLE,
            Rect(210, 210, 20, 20),
            fill=Color.from_hex("#FFFFFF"),
        )
    )
    outer.add(outside)
    root.add(outer)

    assert [node.key for node, _opacity, _clip in Scene(500, 400, root).walk_composited()] == [
        "root",
        "outer",
    ]


def test_scene_hit_testing_returns_topmost_visual_and_path() -> None:
    root = SceneNode("root", SceneNodeKind.GROUP, Rect(0, 0, 800, 600))
    panel = SceneNode("panel", SceneNodeKind.GROUP, Rect(20, 20, 400, 300))
    back = SceneNode(
        "back",
        SceneNodeKind.RECTANGLE,
        Rect(60, 60, 180, 140),
        fill=Color.from_hex("#112233"),
        z_index=1,
    )
    front = SceneNode(
        "front",
        SceneNodeKind.RECTANGLE,
        Rect(80, 80, 180, 140),
        fill=Color.from_hex("#00A8FF"),
        z_index=10,
    )
    invisible = SceneNode(
        "invisible",
        SceneNodeKind.RECTANGLE,
        Rect(80, 80, 180, 140),
        fill=Color.from_hex("#FFFFFF"),
        opacity=0.0,
        z_index=50,
    )
    panel.add(back, front, invisible)
    root.add(panel)
    scene = Scene(800, 600, root)

    target = scene.hit_test(Point(100, 100))
    path = scene.hit_path(Point(100, 100))

    assert target is front
    assert [node.key for node in path] == ["root", "panel", "front"]
    assert scene.hit_test(Point(700, 500)) is None


def test_scene_hit_testing_respects_clipping_ancestors() -> None:
    root = SceneNode("root", SceneNodeKind.GROUP, Rect(0, 0, 400, 300))
    panel = SceneNode(
        "panel",
        SceneNodeKind.GROUP,
        Rect(40, 40, 100, 100),
        clip_to_bounds=True,
    )
    oversized = SceneNode(
        "oversized",
        SceneNodeKind.RECTANGLE,
        Rect(20, 20, 220, 180),
        fill=Color.from_hex("#00A8FF"),
    )
    panel.add(oversized)
    root.add(panel)
    scene = Scene(400, 300, root)

    assert scene.hit_test(Point(80, 80)) is oversized
    assert scene.hit_test(Point(180, 80)) is None


def test_scene_hit_testing_uses_later_insertion_for_equal_z() -> None:
    root = SceneNode("root", SceneNodeKind.GROUP, Rect(0, 0, 400, 300))
    first = SceneNode(
        "first",
        SceneNodeKind.RECTANGLE,
        Rect(20, 20, 100, 100),
        fill=Color.from_hex("#111111"),
    )
    second = SceneNode(
        "second",
        SceneNodeKind.RECTANGLE,
        Rect(20, 20, 100, 100),
        fill=Color.from_hex("#222222"),
    )
    root.add(first, second)
    scene = Scene(400, 300, root)

    assert scene.hit_test(Point(40, 40)) is second


def test_frame_scheduler_is_invalidation_driven() -> None:
    scheduler = FrameScheduler(target_fps=120)

    assert scheduler.consume(0.0) is True
    assert scheduler.consume(0.001) is False
    assert scheduler.stats.dropped_requests == 0

    scheduler.invalidate()
    assert scheduler.consume(0.001) is False
    assert scheduler.stats.dropped_requests == 1
    assert scheduler.seconds_until_due(0.001) == pytest.approx((1 / 120) - 0.001)

    assert scheduler.consume(1 / 120) is True
    assert scheduler.stats.frame_number == 2
    assert scheduler.dirty is False
