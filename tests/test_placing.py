"""Stack & shelf placement over the BoxWorld stub — exact oracles, no bpy."""

import math
import random

from arrange_addon.core.params import ShelfParams, StackParams
from arrange_addon.core.placing import _SLACK, _slide_to_contact, shelf_placements, stack_placements
from arrange_addon.core.support import BoxWorld, Item


def _boxes(n, w=0.2, d=0.2, h=0.1):
    return [Item(width=w, depth=d, height=h) for _ in range(n)]


class _SpyWorld(BoxWorld):
    """BoxWorld wrapper counting `cast` calls that hit the tagged nose box(es)
    and every `overlaps` call, so tests can assert the back-off path actually
    ran rather than merely passing by accident (e.g. rays grazing a boundary).
    """

    def __init__(self, items, floor_z=None):
        super().__init__(items, floor_z=floor_z)
        self._tagged_ids: set[int] = set()
        self.overlaps_calls = 0
        self.tagged_hit_count = 0

    def add_tagged_static_box(self, center, size, yaw=0.0, tilt=0.0):
        self.add_static_box(center, size, yaw, tilt)
        self._tagged_ids.add(id(self._boxes[-1]))

    def cast(self, origin, direction):
        hit = super().cast(origin, direction)
        if hit is not None:
            for box in self._boxes:
                if id(box) in self._tagged_ids:
                    candidate = box.cast(origin, direction)
                    if candidate is not None and math.isclose(
                        candidate.distance, hit.distance, abs_tol=1e-9
                    ):
                        self.tagged_hit_count += 1
                    break
        return hit

    def overlaps(self, index, position, yaw, tilt):
        self.overlaps_calls += 1
        return super().overlaps(index, position, yaw, tilt)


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


def test_shelf_leaning_book_binds_on_shorter_neighbours_top_edge():
    # A short vertical book already at the wall, then a taller leaning book
    # placed next to it: the leaning face's plane must graze the short
    # book's top-right corner, not the (too-large) sampled-minimum distance
    # that lets the face slide past and penetrate the corner.
    w_short, d_short, h_short = 0.04, 0.15, 0.12
    w_lean, d_lean, h_lean = 0.05, 0.15, 0.24
    theta = math.radians(12.0)
    items = [Item(w_short, d_short, h_short), Item(w_lean, d_lean, h_lean)]
    p = ShelfParams(gap=0.0, lean_angle=12.0, lean="last", seed=0)
    order = list(range(len(items)))
    random.Random(p.seed).shuffle(order)
    assert order == [0, 1]  # seed keeps input order for n=2

    res = shelf_placements(items, _shelf_world(items), p, 0.0, 2.0, 0.0, 0.6)
    assert res.skipped == []
    by_idx = dict(res.placed)
    pl_short, pl_lean = by_idx[0], by_idx[1]
    assert pl_short.tilt == 0.0

    # Face plane x(z) = pos_x - (w/2)cosθ - z·tanθ must pass through the
    # short book's top-right corner (x_right_of_short, h_short):
    #   pos_x = x_right_of_short + gap + (w/2)cosθ + h_short·tanθ
    x_right_of_short = pl_short.position[0] + w_short / 2
    expected_x = (
        x_right_of_short + p.gap + (w_lean / 2) * math.cos(theta) + h_short * math.tan(theta)
    )
    assert math.isclose(pl_lean.position[0], expected_x, abs_tol=1e-5)
    assert math.isclose(pl_lean.position[2], (w_lean / 2) * math.sin(theta), abs_tol=1e-9)
    assert math.isclose(pl_lean.tilt, -theta, abs_tol=1e-12)


def test_shelf_vertical_book_binds_on_leaning_neighbours_bottom_corner():
    # Reproduces defect (A): near a leaning neighbour's *bottom* corner, the
    # cast-distance sequence along the vertical book's -X face can jump the
    # other way from the already-covered top-edge case -- MISS at a low fz
    # sample (the ray at that height passes entirely under the neighbour's
    # silhouette, which starts above the shelf plane once the neighbour
    # itself is raised, e.g. by a lower shelf/plinth step in the real
    # scene) then HIT at the next fz sample up. The true contact (the
    # neighbour's bottom-right corner) falls strictly between those two
    # fixed samples. The old bisection only refined hit->(farther-or-miss)
    # brackets; it never refined a miss->hit bracket, so it fell back to the
    # coarse hit sample above the corner as "the" minimum distance and let
    # the vertical book slide too far in, penetrating the corner (this
    # mirrors the probe's measured 1.9-4.3 mm shelf-contact overlap).
    #
    # Construction: leaning book (tilt=-theta, so it leans back and its
    # +X-facing bottom-right corner is its point of maximum protrusion)
    # raised so that corner's world height falls strictly between the
    # vertical book's fz=0.125 and fz=0.375 samples (h_vert fractions
    # 0.025 m and 0.075 m) -- verified numerically to produce exactly one
    # MISS (fz in {0.0, 0.125}) then a monotonically-increasing HIT
    # sequence (fz in {0.375, 0.625, 0.875, 1.0}), so the true minimum
    # distance is the bisected corner point, not any fixed sample.
    w_lean, d_lean, h_lean = 0.05, 0.15, 0.22
    w_vert, d_vert, h_vert = 0.04, 0.15, 0.20
    theta = math.radians(12.0)
    lean_x = 0.10
    corner_rise = (w_lean / 2) * math.sin(theta)  # bottom-right corner's own z offset
    target_corner_z = 0.05  # strictly between fz=0.125 (0.025 m) and fz=0.375 (0.075 m)
    raise_z = target_corner_z - corner_rise

    items = [Item(w_lean, d_lean, h_lean), Item(w_vert, d_vert, h_vert)]
    world = BoxWorld(items, floor_z=0.0)  # floor only for the drop cast to land on
    # Place the leaning book directly at index 0 (bypassing shelf_placements'
    # shuffle / lean-selection so the test controls exactly which book leans
    # and exactly where its corner sits); its own contact is book-vs-book
    # only. Call _slide_to_contact directly (rather than shelf_placements)
    # for the vertical book at index 1, so `index` stays correctly aligned
    # with `items` (shelf_placements would re-place index 0 through its own
    # drop+slide, discarding this hand-placed corner geometry).
    world.add_item(0, (lean_x, 0.0, raise_z), 0.0, -theta)

    p = ShelfParams(gap=0.0, lean="none")  # the vertical book must not lean
    bottom_right_x = lean_x + (w_lean / 2) * math.cos(theta)
    cx = bottom_right_x + 0.3  # anywhere to the right; slide finds the same contact
    pl_vert = _slide_to_contact(world, 1, items[1], cx, 0.0, 0.0, 0.0, p)
    assert pl_vert.tilt == 0.0

    # Oracle: the vertical book's -X face must come to rest exactly at the
    # leaning book's bottom-right corner x (any z on a flat -X face binds
    # the same x, since the vertical book has tilt=0):
    #   pos_x - w_vert/2 = lean_x + (w_lean/2)cosθ + gap
    expected_x = bottom_right_x + p.gap + w_vert / 2
    assert math.isclose(pl_vert.position[0], expected_x, abs_tol=1e-9)
    assert pl_vert.position[2] == 0.0


def test_shelf_overlap_backoff_catches_a_protrusion_between_rays():
    # Reproduces defect (B): a protrusion narrower than the ray grid can sit
    # entirely between rays in *both* fy and fz -- an interior local
    # minimum with no hit/miss transition at all, which no fixed sampling
    # (however dense) is guaranteed to find. Fixed sampling only *proposes*
    # a candidate distance; `query.overlaps` back-off is what actually
    # guarantees non-penetration.
    #
    # Body: a plain vertical book, previously placed, flush on the shelf.
    # Nose: a thin static box protruding 0.02 m past the body's +X face.
    # contact_samples=4 puts fixed fy/fz fractions at
    # [0, .125, .375, .625, .875, 1]; a nose spanning exactly (.125, .375)
    # has its edges COINCIDENT with two of those fractions, so 2 of the 36
    # fixed rays graze its boundary and the old (buggy) code could still
    # "find" it by luck. Placing the nose strictly INSIDE one grid cell --
    # fractions (0.15, 0.35), with margin on both sides of .125/.375 --
    # guarantees zero fixed rays hit it, so this test only passes if
    # `query.overlaps` back-off genuinely runs and finds it.
    w_body, d_body, h_body = 0.05, 0.15, 0.20
    w_vert, d_vert, h_vert = 0.04, 0.15, 0.20  # same d/h as body: fy/fz fractions align
    body_x = 0.10
    nose_protrusion = 0.02

    items = [Item(w_body, d_body, h_body), Item(w_vert, d_vert, h_vert)]
    world = _SpyWorld(items, floor_z=0.0)
    world.add_item(0, (body_x, 0.0, 0.0), 0.0, 0.0)

    body_right_x = body_x + w_body / 2
    frac_lo, frac_hi = 0.15, 0.35  # strictly inside the (.125, .375) grid cell
    nose_h = h_body * (frac_hi - frac_lo)
    nose_d = d_body * (frac_hi - frac_lo)
    nose_y_center = -d_body / 2 + d_body * (frac_lo + frac_hi) / 2
    nose_z_center = h_body * (frac_lo + frac_hi) / 2
    nose_center_x = body_right_x + nose_protrusion / 2
    world.add_tagged_static_box(
        center=(nose_center_x, nose_y_center, nose_z_center),
        size=(nose_protrusion, nose_d, nose_h),
    )
    nose_far_x = nose_center_x + nose_protrusion / 2  # the face the vertical book must clear

    p = ShelfParams(gap=0.0, lean="none")
    cx = body_right_x + 0.3
    pl_vert = _slide_to_contact(world, 1, items[1], cx, 0.0, 0.0, 0.0, p)
    assert pl_vert.tilt == 0.0

    # Verify the premise: no fixed cast ray (proposal pass) ever touched the
    # nose -- so if this test passes, it is `overlaps` back-off doing the work.
    assert world.tagged_hit_count == 0
    assert world.overlaps_calls >= 1

    face_x = pl_vert.position[0] - w_vert / 2
    # Non-penetration: the -X face must not pass the nose's far face (allow a
    # hair of float slack, not the 20 mm the un-backed-off contact would show).
    assert face_x >= nose_far_x - 1e-5
    # Convergence: the bisection actually moved the item -- final contact
    # lands within 1e-4 m of the nose face, not at the un-backed-off distance.
    assert math.isclose(face_x, nose_far_x, abs_tol=1e-4)


def test_shelf_all_miss_candidate_is_skipped_not_placed_overlapping():
    # Reproduces the Finding-1 defect: when every -X face ray misses
    # (dmin stays None in _slide_to_contact), the old code returned the raw,
    # un-backed-off slack position with no overlap check at all. Here a
    # static obstacle occupies the interior of the raw slack candidate's own
    # footprint -- its nearest-X face is flush with (not past) the
    # candidate's own -X face, so no -X ray fired from that face (which can
    # only ever hit something at a *smaller* x) can ever reach it, no matter
    # how densely sampled -- yet the obstacle still overlaps the item's
    # final placed box on every axis. `shelf_placements` must skip this
    # item rather than place it overlapping.
    w, d, h = 0.04, 0.15, 0.20
    items = [Item(w, d, h)]
    p = ShelfParams(gap=0.0, lean="none", seed=0)
    start_x, end_x, y, z_from = 0.0, 1.0, 0.0, 0.6

    world = _SpyWorld(items, floor_z=0.0)
    cursor = start_x
    cx = cursor + p.gap + _SLACK + w / 2
    face_x = cx - w / 2

    # Obstacle: x-range starts strictly to the +X side of the raw candidate's
    # own -X face (so no -X ray can hit it); y-range offset off of y=0 (so
    # the single-point drop cast at (cx, 0, z_from) misses it) yet still
    # overlapping the item's own depth footprint near its +Y edge; z-range
    # inside [0, h] so the final placed OBB genuinely overlaps it.
    obstacle_x_min = face_x + 0.005
    obstacle_x_max = cx + w / 2
    obstacle_y_min = d / 2 - 0.02
    obstacle_y_max = d / 2 + 0.02
    obstacle_z_min = 0.02
    obstacle_z_max = h - 0.02
    world.add_tagged_static_box(
        center=(
            (obstacle_x_min + obstacle_x_max) / 2,
            (obstacle_y_min + obstacle_y_max) / 2,
            (obstacle_z_min + obstacle_z_max) / 2,
        ),
        size=(
            obstacle_x_max - obstacle_x_min,
            obstacle_y_max - obstacle_y_min,
            obstacle_z_max - obstacle_z_min,
        ),
    )

    res = shelf_placements(items, world, p, start_x, end_x, y, z_from)
    assert res.placed == []
    assert res.skipped == [0]
    assert world.tagged_hit_count == 0  # confirms the all-miss premise
    assert world.overlaps_calls >= 1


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
