"""Stack & shelf placement over the BoxWorld stub — exact oracles, no bpy."""

import math

from arrange_addon.core.params import ShelfParams, StackParams
from arrange_addon.core.placing import shelf_placements, stack_placements
from arrange_addon.core.support import BoxWorld, Item


def _boxes(n, w=0.2, d=0.2, h=0.1):
    return [Item(width=w, depth=d, height=h) for _ in range(n)]


def test_stack_on_flat_floor_climbs_exactly():
    items = _boxes(3, h=0.1)
    world = BoxWorld(items, floor_z=1.0)
    res = stack_placements(items, world, StackParams(count=3), (0.0, 0.0), 1.0)
    assert res.skipped == []
    zs = [pl.position[2] for _idx, pl in res.placed]
    assert all(math.isclose(z, expected, abs_tol=1e-9) for z, expected in zip(zs, [1.0, 1.1, 1.2]))
    assert all(pl.position[:2] == (0.0, 0.0) for _i, pl in res.placed)


def test_stack_is_deterministic_with_jitter():
    p = StackParams(count=4, jitter=0.02, seed=9)
    items = _boxes(4)
    a = stack_placements(items, BoxWorld(items, floor_z=0.0), p, (0.0, 0.0), 0.0)
    b = stack_placements(items, BoxWorld(items, floor_z=0.0), p, (0.0, 0.0), 0.0)
    assert a == b
    assert any(pl.position[:2] != (0.0, 0.0) for _i, pl in a.placed)


def test_stack_no_support_skips_everything():
    items = _boxes(2)
    res = stack_placements(items, BoxWorld(items), StackParams(count=2), (0.0, 0.0), 0.0)
    assert res.placed == [] and res.skipped == [0, 1]


def test_stack_rejects_sloped_support():
    items = _boxes(1)
    world = BoxWorld(items)
    world.add_static_box(center=(0.0, 0.0, 0.0), size=(2.0, 2.0, 1.0), tilt=math.radians(30))
    res = stack_placements(
        items, world, StackParams(count=1, max_support_tilt=15.0), (0.0, 0.0), 1.5
    )
    assert res.placed == [] and res.skipped == [0]


def test_stack_accepts_contact_ring_like_a_plate_rim():
    # four posts under the footprint corners, tops level: plane fit is flat
    items = _boxes(1, w=0.2, d=0.2)
    world = BoxWorld(items, floor_z=0.0)
    for sx in (-0.08, 0.08):
        for sy in (-0.08, 0.08):
            world.add_static_box(center=(sx, sy, 0.15), size=(0.05, 0.05, 0.3))
    res = stack_placements(items, world, StackParams(count=1, foot_samples=5), (0.0, 0.0), 0.3)
    assert res.skipped == []
    assert math.isclose(res.placed[0][1].position[2], 0.3, abs_tol=1e-9)


def _shelf_world(items, wall_x=0.0):
    """Floor at z=0 plus a wall whose +X face sits exactly at wall_x."""
    world = BoxWorld(items, floor_z=0.0)
    world.add_static_box(center=(wall_x - 0.05, 0.0, 0.5), size=(0.1, 0.6, 1.0))
    return world


def test_shelf_vertical_books_pack_with_exact_gap():
    items = _boxes(3, w=0.04, d=0.15, h=0.2)
    p = ShelfParams(gap=0.002, lean="none", seed=0)
    res = shelf_placements(items, _shelf_world(items), p, 0.0, 1.0, 0.0, 0.6)
    assert res.skipped == []
    xs = sorted(pl.position[0] for _i, pl in res.placed)
    w, g = 0.04, 0.002
    assert math.isclose(xs[0], g + w / 2, abs_tol=1e-9)
    assert math.isclose(xs[1], xs[0] + w + g, abs_tol=1e-9)
    assert math.isclose(xs[2], xs[1] + w + g, abs_tol=1e-9)
    assert all(pl.tilt == 0.0 and pl.position[2] == 0.0 for _i, pl in res.placed)


def test_shelf_zero_gap_means_contact():
    items = _boxes(2, w=0.05, d=0.15, h=0.2)
    p = ShelfParams(gap=0.0, lean="none", seed=0)
    res = shelf_placements(items, _shelf_world(items), p, 0.0, 1.0, 0.0, 0.6)
    xs = sorted(pl.position[0] for _i, pl in res.placed)
    assert math.isclose(xs[1] - xs[0], 0.05, abs_tol=1e-9)


def test_shelf_single_leaning_book_rests_on_wall_oracle():
    w, h, d = 0.04, 0.24, 0.16
    theta = math.radians(12.0)
    items = [Item(width=w, depth=d, height=h)]
    p = ShelfParams(gap=0.0, lean_angle=12.0, lean="last", seed=0)
    res = shelf_placements(items, _shelf_world(items), p, 0.0, 1.0, 0.0, 0.6)
    assert res.skipped == []
    [(_, pl)] = res.placed
    assert math.isclose(pl.tilt, -theta, abs_tol=1e-12)
    # top -X corner touches the wall: x = (w/2)cosθ + h·sinθ; bottom corner on shelf
    assert math.isclose(
        pl.position[0], (w / 2) * math.cos(theta) + h * math.sin(theta), abs_tol=1e-9
    )
    assert math.isclose(pl.position[2], (w / 2) * math.sin(theta), abs_tol=1e-9)


def test_shelf_every_n_leans_exactly_every_fourth():
    items = _boxes(8, w=0.03, d=0.15, h=0.2)
    p = ShelfParams(gap=0.001, lean_angle=10.0, lean="every_n", lean_every=4, seed=3)
    res = shelf_placements(items, _shelf_world(items), p, 0.0, 2.0, 0.0, 0.6)
    assert res.skipped == []
    tilts = [pl.tilt for _i, pl in res.placed]
    assert sum(1 for t in tilts if t != 0.0) == 2  # slots 4 and 8


def test_shelf_overflow_skips_but_keeps_packing():
    items = _boxes(5, w=0.04, d=0.15, h=0.2)
    p = ShelfParams(gap=0.0, lean="none", seed=0)
    res = shelf_placements(items, _shelf_world(items), p, 0.0, 0.10, 0.0, 0.6)
    assert len(res.placed) == 2 and len(res.skipped) == 3  # 2×0.04 fits in 0.10


def test_shelf_shuffle_is_deterministic_and_seed_dependent():
    items = [Item(width=0.02 + 0.01 * i, depth=0.15, height=0.2) for i in range(5)]
    p1 = ShelfParams(lean="none", seed=1)
    a = shelf_placements(items, _shelf_world(items), p1, 0.0, 2.0, 0.0, 0.6)
    b = shelf_placements(items, _shelf_world(items), p1, 0.0, 2.0, 0.0, 0.6)
    c = shelf_placements(
        items, _shelf_world(items), ShelfParams(lean="none", seed=2), 0.0, 2.0, 0.0, 0.6
    )
    assert a == b
    assert [i for i, _p in a.placed] != [i for i, _p in c.placed]
