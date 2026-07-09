"""BoxWorld stub — exact ray casts against a floor plane and oriented boxes."""

import math

from arrange_addon.core.support import BoxWorld, Item

DOWN = (0.0, 0.0, -1.0)


def test_floor_cast_down():
    w = BoxWorld([], floor_z=0.5)
    hit = w.cast((0.3, -0.2, 2.0), DOWN)
    assert hit.point == (0.3, -0.2, 0.5)
    assert hit.normal == (0.0, 0.0, 1.0)
    assert math.isclose(hit.distance, 1.5)


def test_axis_aligned_box_cast_down_and_side():
    w = BoxWorld([])
    w.add_static_box(center=(0.0, 0.0, 0.5), size=(1.0, 1.0, 1.0))
    top = w.cast((0.2, 0.1, 3.0), DOWN)
    assert math.isclose(top.point[2], 1.0) and top.normal == (0.0, 0.0, 1.0)
    assert math.isclose(top.distance, 2.0)
    side = w.cast((2.0, 0.0, 0.5), (-1.0, 0.0, 0.0))
    assert math.isclose(side.point[0], 0.5) and side.normal == (1.0, 0.0, 0.0)
    assert math.isclose(side.distance, 1.5)


def test_cast_miss_returns_none():
    w = BoxWorld([])
    w.add_static_box(center=(0.0, 0.0, 0.5), size=(1.0, 1.0, 1.0))
    assert w.cast((5.0, 5.0, 3.0), DOWN) is None
    assert w.cast((0.0, 0.0, 3.0), (0.0, 0.0, 1.0)) is None


def test_tilted_box_cast_down():
    # size (0.4, 1, 1) tilted 90 deg around Y: local X (0.4) becomes world Z
    w = BoxWorld([])
    w.add_static_box(center=(0.0, 0.0, 0.2), size=(0.4, 1.0, 1.0), tilt=math.pi / 2)
    hit = w.cast((0.0, 0.0, 2.0), DOWN)
    assert math.isclose(hit.point[2], 0.4, abs_tol=1e-9)


def test_nearest_of_many_boxes_wins():
    w = BoxWorld([], floor_z=0.0)
    w.add_static_box(center=(0.0, 0.0, 0.25), size=(1.0, 1.0, 0.5))
    w.add_static_box(center=(0.0, 0.0, 0.75), size=(0.2, 0.2, 0.5))
    hit = w.cast((0.0, 0.0, 3.0), DOWN)
    assert math.isclose(hit.point[2], 1.0)  # the tall thin box on top


def test_add_item_becomes_castable_and_recorded():
    w = BoxWorld([Item(width=0.2, depth=0.2, height=0.4)], floor_z=0.0)
    w.add_item(0, (0.0, 0.0, 1.0), 0.0, 0.0)  # origin = bottom-center
    hit = w.cast((0.0, 0.0, 3.0), DOWN)
    assert math.isclose(hit.point[2], 1.4)
    assert w.placed == [(0, (0.0, 0.0, 1.0), 0.0, 0.0)]
