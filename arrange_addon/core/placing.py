"""Stack & shelf placement — pure algorithms over an injected SupportQuery.

Every spatial relation (resting height, side contact, lean support) goes
through query.cast; the analytic formulas live in tests as oracles.
Positions are object origins (bottom-center), matching the assets.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .layout import Placement
from .params import ShelfParams, StackParams
from .support import Hit, Item, SupportQuery, Vec3, add3, rotate_zy

_EPS = 1e-9
_CLEARANCE = 0.001  # m, drop casts start this far above the candidate's top


@dataclass(frozen=True)
class PlacementResult:
    placed: list[tuple[int, Placement]]
    skipped: list[int]


def stack_placements(
    items: list[Item],
    query: SupportQuery,
    p: StackParams,
    center: tuple[float, float],
    z_from: float,
) -> PlacementResult:
    """Stack `items` on top of each other starting from a support surface.

    Contract: `z_from` must be at or above the top of the support surface
    under the stack (e.g. the target's bbox top) — the bpy layer passes the
    target's bbox top. Each item's drop-cast origin is placed just above the
    current stack top (`z_from + lift`), not an arbitrary margin above it, so
    casts never start below the surface they need to land on.
    """
    rng = random.Random(p.seed)
    placed: list[tuple[int, Placement]] = []
    skipped: list[int] = []
    lift = 0.0  # cumulative height of everything placed so far
    for idx, item in enumerate(items):
        jx = rng.uniform(-p.jitter, p.jitter) if p.jitter > 0 else 0.0
        jy = rng.uniform(-p.jitter, p.jitter) if p.jitter > 0 else 0.0
        x, y = center[0] + jx, center[1] + jy
        # Start cast just above the current stack top (z_from + lift)
        origin_z = z_from + lift + item.height + _CLEARANCE
        hits = _drop_footprint(query, item, x, y, origin_z, p.foot_samples)
        if not hits or _support_tilt_deg(hits) > p.max_support_tilt:
            skipped.append(idx)
            continue
        z = max(h.point[2] for h in hits)
        pl = Placement(position=(x, y, z))
        placed.append((idx, pl))
        query.add_item(idx, pl.position, pl.yaw, pl.tilt)
        lift += item.height
    return PlacementResult(placed, skipped)


def _drop_footprint(
    query: SupportQuery, item: Item, x: float, y: float, origin_z: float, n: int
) -> list[Hit]:
    hits: list[Hit] = []
    for i in range(n):
        for j in range(n):
            sx = x - item.width / 2 + item.width * (i + 0.5) / n
            sy = y - item.depth / 2 + item.depth * (j + 0.5) / n
            hit = query.cast((sx, sy, origin_z), (0.0, 0.0, -1.0))
            if hit is not None:
                hits.append(hit)
    return hits


def _support_tilt_deg(hits: list[Hit]) -> float:
    """Tilt of the least-squares plane z = ax + by + c through the hit points.

    A flat contact ring (plate rim) fits a horizontal plane and passes; a
    sloped or partially-missing support fits a steep plane and is rejected.
    """
    n = len(hits)
    mx = sum(h.point[0] for h in hits) / n
    my = sum(h.point[1] for h in hits) / n
    mz = sum(h.point[2] for h in hits) / n
    sxx = sum((h.point[0] - mx) ** 2 for h in hits)
    syy = sum((h.point[1] - my) ** 2 for h in hits)
    sxy = sum((h.point[0] - mx) * (h.point[1] - my) for h in hits)
    sxz = sum((h.point[0] - mx) * (h.point[2] - mz) for h in hits)
    syz = sum((h.point[1] - my) * (h.point[2] - mz) for h in hits)
    det = sxx * syy - sxy * sxy
    if det < _EPS:  # degenerate spread → treat as flat
        return 0.0
    a = (sxz * syy - syz * sxy) / det
    b = (syz * sxx - sxz * sxy) / det
    return math.degrees(math.atan(math.hypot(a, b)))


_SLACK = 0.05  # m, candidate starts this far right of the cursor before sliding back


def shelf_placements(
    items: list[Item],
    query: SupportQuery,
    p: ShelfParams,
    start_x: float,
    end_x: float,
    y: float,
    z_from: float,
) -> PlacementResult:
    """Pack `items` left-to-right onto a shelf, sliding each to contact.

    Invariant: a placed element never overlaps existing geometry. `_slide_to_
    contact` backs a candidate off using `query.overlaps` whenever its cast-
    proposed contact distance is non-None, which covers every case a
    successful back-off can reach — but when every -X face ray misses
    (`dmin is None`, e.g. an obstacle sits entirely between the fixed sample
    rays and the slack candidate's own face), `_slide_to_contact` returns the
    raw, un-backed-off slack position unchecked. `shelf_placements` closes
    that gap: after every call to `_slide_to_contact`, it re-checks
    `query.overlaps` on the returned placement and skips (rather than places)
    any candidate that still overlaps. Unplaceable candidates are counted in
    `skipped`, and the packing cursor is not advanced for them. In practice
    this final check only fires on the pathological all-miss path — after a
    successful cast+back-off the returned position is already strictly
    non-overlapping, and gap > 0 boxes never overlap by construction, so all
    existing placement outcomes are unchanged.
    """
    order = list(range(len(items)))
    random.Random(p.seed).shuffle(order)
    theta = math.radians(p.lean_angle)
    placed: list[tuple[int, Placement]] = []
    skipped: list[int] = []
    cursor = start_x
    for k, idx in enumerate(order):
        item = items[idx]
        lean = _leans(p, k, len(order))
        tilt = -theta if lean else 0.0
        span = item.width * math.cos(theta) + item.height * math.sin(theta) if lean else item.width
        if cursor + p.gap + span > end_x + _EPS:
            skipped.append(idx)
            continue
        cx = cursor + p.gap + _SLACK + span / 2
        drop = query.cast((cx, y, z_from), (0.0, 0.0, -1.0))
        if drop is None:
            skipped.append(idx)
            continue
        pl = _slide_to_contact(query, idx, item, cx, y, drop.point[2], tilt, p)
        if _right_edge(item, pl) > end_x + _EPS:
            skipped.append(idx)
            continue
        if query.overlaps(idx, pl.position, pl.yaw, pl.tilt):
            # All -X face rays missed (dmin was None in _slide_to_contact),
            # so no back-off ever ran: the candidate is still at its raw
            # slack position. Skip rather than place it overlapping.
            skipped.append(idx)
            continue
        placed.append((idx, pl))
        query.add_item(idx, pl.position, pl.yaw, pl.tilt)
        cursor = _right_edge(item, pl)
    return PlacementResult(placed, skipped)


def _leans(p: ShelfParams, k: int, n: int) -> bool:
    if p.lean == "none" or p.lean_angle == 0.0:
        return False
    if p.lean == "last":
        return k == n - 1
    return (k + 1) % p.lean_every == 0


_BISECT_ITERS = 24  # fixed count, no epsilon-loops


def _slide_to_contact(
    query: SupportQuery,
    index: int,
    item: Item,
    cx: float,
    y: float,
    z: float,
    tilt: float,
    p: ShelfParams,
) -> Placement:
    """Cast proposes the slide distance; BVH overlap decides the final back-off.

    Rays alone cannot find every binding contact: a face sample can graze a
    neighbour tangentially and miss (the true contact is at that neighbour's
    *bottom* edge, where the ray toward it is nearly parallel to the surface)
    or a protrusion narrower than the sample grid can sit entirely between
    rays (an interior local minimum no fixed sampling finds). So the cast
    pass below is a *proposal*: it refines every single-hit transition along
    each sample column (hit->miss and miss->hit alike, since either can be
    the near side of the true edge), then a final `query.overlaps` check
    binary-backs the slide off until the placed item provably does not
    penetrate anything — independent of how the geometry samples.
    """
    lift = (item.width / 2) * abs(math.sin(tilt))
    pos: Vec3 = (cx, y, z + lift)
    dmin: float | None = None

    def cast_at(fy: float, fz: float) -> Hit | None:
        local = (
            -item.width / 2,
            -item.depth / 2 + item.depth * fy,
            item.height * fz,
        )
        sample = add3(pos, rotate_zy(0.0, tilt, local))
        return query.cast(sample, (-1.0, 0.0, 0.0))

    for column in _minus_x_face_columns(p.contact_samples):
        fy = column[0]
        fracs = column[1]
        dists: list[float | None] = []
        for fz in fracs:
            hit = cast_at(fy, fz)
            dist = hit.distance if hit is not None else None
            dists.append(dist)
            if dist is not None and (dmin is None or dist < dmin):
                dmin = dist

        # A leaning face's distance to a single convex neighbour decreases
        # monotonically with fz until the neighbour's silhouette edge, then
        # jumps to whatever lies behind it (farther hit, or a miss). That
        # jump straddles the true binding contact — the neighbour's edge —
        # which generally falls between two fixed samples. The same jump can
        # also run the other way: near the neighbour's *bottom* edge, a low
        # sample can graze the surface tangentially and miss while a sample
        # just above it hits solidly — the binding edge is still between the
        # two, on the miss side. Refine any adjacent pair where exactly one
        # of the two samples hits (a miss counts as infinitely far in either
        # direction) by bisection on fz, folding the limiting (nearer) hit
        # distance from whichever end of the bracket has one into dmin.
        for i in range(len(fracs) - 1):
            fz_lo, fz_hi = fracs[i], fracs[i + 1]
            d_lo, d_hi = dists[i], dists[i + 1]
            if d_lo is None and d_hi is None:
                continue  # both miss: no transition to refine
            if d_lo is not None and d_hi is not None and d_hi <= d_lo:
                continue  # both hit, non-increasing: no silhouette-edge jump
            # Exactly one of the two is a genuine hit-below/hit-above jump
            # (hit->farther-or-miss, or miss->hit). Track the limiting
            # (nearer) distance on the hit side of the bracket as it shrinks.
            if d_lo is not None:
                near_is_lo = True
                lo_dist = d_lo
            else:
                near_is_lo = False
                lo_dist = d_hi
            for _ in range(_BISECT_ITERS):
                fz_mid = (fz_lo + fz_hi) / 2
                hit = cast_at(fy, fz_mid)
                mid_dist = hit.distance if hit is not None else None
                if near_is_lo:
                    if mid_dist is not None and mid_dist <= lo_dist:
                        fz_lo, lo_dist = fz_mid, mid_dist
                    else:
                        fz_hi = fz_mid
                else:
                    if mid_dist is not None and mid_dist <= lo_dist:
                        fz_hi, lo_dist = fz_mid, mid_dist
                    else:
                        fz_lo = fz_mid
            if dmin is None or lo_dist < dmin:
                dmin = lo_dist

    if dmin is not None:
        shift = dmin - p.gap
        candidate: Vec3 = (pos[0] - shift, pos[1], pos[2])
        if query.overlaps(index, candidate, 0.0, tilt):
            # The slack candidate (pos, before any slide) is clear by
            # construction — it starts _SLACK back from the cursor, past
            # anything already placed. Binary-search the shift down from the
            # cast-proposed value until the overlap clears. Fixed iteration
            # count keeps this deterministic; guarantees non-penetration for
            # arbitrary (non-box) meshes where no ray grid can be exhaustive.
            lo, hi = 0.0, shift
            for _ in range(_BISECT_ITERS):
                mid = (lo + hi) / 2
                mid_candidate: Vec3 = (pos[0] - mid, pos[1], pos[2])
                if query.overlaps(index, mid_candidate, 0.0, tilt):
                    hi = mid
                else:
                    lo = mid
            shift = lo
        pos = (pos[0] - shift, pos[1], pos[2])
    return Placement(position=pos, yaw=0.0, tilt=tilt)


def _minus_x_face_columns(n: int) -> list[tuple[float, list[float]]]:
    """Fractional (fy, [fz...]) columns of the item's -X face: N×N grid + corners.

    Corners make the minimum exact for planar faces against convex
    neighbours; the grid covers non-convex ones (density = contact_samples).
    Each column's fz list is sorted ascending so adjacent-pair bisection
    refinement can walk it directly.
    """
    fracs = [0.0] + [(i + 0.5) / n for i in range(n)] + [1.0]
    return [(fy, fracs) for fy in fracs]


def _right_edge(item: Item, pl: Placement) -> float:
    """World X of the placed item's rightmost bounding corner."""
    xs = []
    for sx in (-item.width / 2, item.width / 2):
        for sz in (0.0, item.height):
            local = (sx, 0.0, sz)
            xs.append(pl.position[0] + rotate_zy(pl.yaw, pl.tilt, local)[0])
    return max(xs)
