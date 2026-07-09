"""Run inside Blender: make bpy-one FILE=tests/bpy/test_support_bvh.py"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import bpy  # noqa: E402

from arrange_addon.bpy_support import item_of, run_shelf, run_stack  # noqa: E402
from arrange_addon.core.params import ShelfParams, StackParams  # noqa: E402
from arrange_addon.core.placing import shelf_placements  # noqa: E402
from arrange_addon.core.support import BoxWorld, Item  # noqa: E402


def _cube(name, size, location):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = (size[0], size[1], size[2])
    return obj


def _box_source(name, w, d, h):
    """Book-like source: origin at bottom-center, base at Z=0, off-camera."""
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0))
    obj = bpy.context.active_object
    obj.name = name
    for v in obj.data.vertices:
        v.co.x *= w
        v.co.y *= d
        v.co.z = v.co.z * h + h / 2
    obj.location = (10.0, 10.0, 0.0)
    return obj


def _monkey_source(name, size):
    """Suzanne source: origin at bottom-center, base at Z=0, off-camera.

    primitive_monkey_add centers the mesh on its own object origin; shift it
    like _box_source/assets._to_object so the bottom-center convention that
    item_of/shelf_placements assume for every source holds for her too.
    """
    bpy.ops.mesh.primitive_monkey_add(size=size, location=(0, 0, 0))
    obj = bpy.context.active_object
    obj.name = name
    minz = min(v.co.z for v in obj.data.vertices)
    for v in obj.data.vertices:
        v.co.z -= minz
    obj.location = (10.0, 10.0, 0.0)
    return obj


def _fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def test_conformance_shelf_matches_boxworld():
    _fresh()
    # Board spans x=[-0.05, 0.75]: its left edge is tucked behind WallL's face (x=0) so the
    # first item's rest position (near the wall) never grazes the board's own edge — a real
    # mesh raycast registers that grazing contact (BVHTree hits triangles at their exact
    # boundary) where the analytic box slab test below does not (tmin < eps => "inside").
    # top at z=-0.005, matching bbox_top_frame(board) used by run_shelf.
    board = _cube("Board", (0.8, 0.15, 0.01), (0.35, 0.0, -0.01))
    _cube("WallL", (0.05, 0.3, 0.5), (-0.025, 0.0, 0.25))  # +X face at x=0
    sources = [_box_source(f"Book{i}", 0.04, 0.14, 0.22) for i in range(3)]
    p = ShelfParams(gap=0.002, lean="last", lean_angle=12.0, seed=5)
    res = run_shelf(sources, board, p)
    assert len(res.placed) == 3 and res.skipped == []

    # Static box sizes/span mirror the real Blender scene above: _cube(name, size, loc)
    # scales a size=1.0 primitive_cube_add (edge length 1.0), so world extents equal
    # `size` directly (e.g. Board's world width is 0.8, not 1.6) — the oracle here must
    # use those same real-world extents, not the nominal size tuple doubled.
    items = [Item(0.04, 0.14, 0.22) for _ in range(3)]
    world = BoxWorld(items, floor_z=None)
    world.add_static_box(center=(0.35, 0.0, -0.01), size=(0.8, 0.15, 0.01))
    world.add_static_box(center=(-0.025, 0.0, 0.25), size=(0.05, 0.3, 0.5))
    expected = shelf_placements(items, world, p, -0.05, 0.75, 0.0, 0.225)
    for (ia, pa), (ib, pb) in zip(res.placed, expected.placed):
        assert ia == ib
        assert all(abs(a - b) < 1e-4 for a, b in zip(pa.position, pb.position)), (pa, pb)
        assert abs(pa.tilt - pb.tilt) < 1e-9


def test_stack_on_suzanne_rests_above_head():
    _fresh()
    bpy.ops.mesh.primitive_monkey_add(size=0.4, location=(0.0, 0.0, 0.2))
    suzanne = bpy.context.active_object
    src = _box_source("Crate", 0.1, 0.1, 0.06)
    p = StackParams(count=2, foot_samples=4, max_support_tilt=45.0)
    res = run_stack([src], suzanne, p)
    assert len(res.placed) >= 1
    z0 = res.placed[0][1].position[2]
    assert 0.2 < z0 < 0.45, z0  # on the head, not floating or sunk
    if len(res.placed) == 2:
        z1 = res.placed[1][1].position[2]
        assert z1 >= z0 + 0.06 - 1e-5  # second crate rests on the first


def test_shelf_suzanne_nose_does_not_penetrate_next_book():
    # Direct regression for the reported bug: Suzanne's nose/brow (a
    # protrusion narrower than the fixed contact_samples ray grid) used to
    # penetrate the next book by ~12.5 mm because no ray sampling can find
    # an interior local minimum with no hit/miss transition -- only the
    # query.overlaps BVH back-off (rays propose, overlap decides) catches
    # it, since it tests the *real* evaluated mesh, not a sampled proxy.
    _fresh()
    board = _cube("Board", (0.8, 0.15, 0.01), (0.35, 0.0, -0.01))
    _cube("WallL", (0.05, 0.3, 0.5), (-0.025, 0.0, 0.25))  # +X face at x=0
    # "AAASuzanne" sorts before "Book0" so run_shelf's name-sorted `order`
    # list has Suzanne at index 0; seed=0 keeps shelf_placements' shuffle at
    # the identity [0, 1] for n=2 (matches test_shelf_leaning_book_binds_on_
    # shorter_neighbours_top_edge's seed-0 derivation in tests/test_placing.py),
    # so Suzanne is placed first and the book's contact cast measures against
    # her real mesh, not the other way around.
    suzanne = _monkey_source("AAASuzanne", size=0.22)
    book = _box_source("Book0", 0.05, 0.14, 0.24)
    p = ShelfParams(gap=0.002, lean="none", seed=0)
    res = run_shelf([suzanne, book], board, p)
    assert len(res.placed) == 2 and res.skipped == []

    # Created duplicates are named f"{prefix}.{n:03d}" in creation order,
    # which follows shelf_placements' placement order (Suzanne first here,
    # per the seed-0/name-sort argument above) -- so dups[0] is Suzanne's
    # duplicate and dups[1] is the book's, confirmed by comparing obj.data
    # identity against the sources below (not just assumed by position).
    dups = sorted(
        (o for o in bpy.data.objects if o.name.startswith("Arrange_shelf.")),
        key=lambda o: o.name,
    )
    assert len(dups) == 2
    dup_suzanne, dup_book = dups[0], dups[1]
    assert dup_suzanne.data is suzanne.data
    assert dup_book.data is book.data

    # Measure exactly like the probe (scratchpad/probe_collisions.py):
    # the book's -X face plane vs. Suzanne's farthest-+X world vertex,
    # restricted to the book's own z (and y) band.
    book_x = dup_book.location.x
    book_w = 0.05
    face_x = book_x - book_w / 2
    book_z0, book_z1 = dup_book.location.z, dup_book.location.z + 0.24
    mw = dup_suzanne.matrix_world
    penetration = -math.inf
    for v in dup_suzanne.data.vertices:
        wv = mw @ v.co
        if book_z0 <= wv.z <= book_z1:
            penetration = max(penetration, wv.x - face_x)
    assert penetration <= 1e-4, f"Suzanne penetrates the next book by {penetration * 1000:.2f} mm"


def test_rerun_reuses_objects_and_trims_excess():
    _fresh()
    counter = _cube("Counter", (1.0, 1.0, 0.1), (0.0, 0.0, 0.05))
    src = _box_source("Plate", 0.12, 0.12, 0.03)
    run_stack([src], counter, StackParams(count=5))
    names5 = sorted(o.name for o in bpy.data.objects if o.name.startswith("Arrange_stack"))
    assert len(names5) == 5
    run_stack([src], counter, StackParams(count=3))
    names3 = sorted(o.name for o in bpy.data.objects if o.name.startswith("Arrange_stack"))
    assert len(names3) == 3 and names3 == names5[:3]
    assert src.data.users >= 4  # source + 3 duplicates share the mesh


def test_item_of_includes_scale():
    _fresh()
    obj = _cube("Scaled", (0.5, 0.25, 0.1), (0.0, 0.0, 0.0))
    it = item_of(obj)
    assert math.isclose(it.width, 0.5, abs_tol=1e-6)
    assert math.isclose(it.depth, 0.25, abs_tol=1e-6)
    assert math.isclose(it.height, 0.1, abs_tol=1e-6)


def main():
    test_conformance_shelf_matches_boxworld()
    test_stack_on_suzanne_rests_above_head()
    test_shelf_suzanne_nose_does_not_penetrate_next_book()
    test_rerun_reuses_objects_and_trims_excess()
    test_item_of_includes_scale()
    print("OK support_bvh")


main()
