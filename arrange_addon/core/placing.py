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
        pl = _slide_to_contact(query, item, cx, y, drop.point[2], tilt, p)
        if _right_edge(item, pl) > end_x + _EPS:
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


def _slide_to_contact(
    query: SupportQuery,
    item: Item,
    cx: float,
    y: float,
    z: float,
    tilt: float,
    p: ShelfParams,
) -> Placement:
    lift = (item.width / 2) * abs(math.sin(tilt))
    pos: Vec3 = (cx, y, z + lift)
    dmin: float | None = None
    for sample in _minus_x_face_samples(item, pos, tilt, p.contact_samples):
        hit = query.cast(sample, (-1.0, 0.0, 0.0))
        if hit is not None and (dmin is None or hit.distance < dmin):
            dmin = hit.distance
    if dmin is not None:
        pos = (pos[0] - (dmin - p.gap), pos[1], pos[2])
    return Placement(position=pos, yaw=0.0, tilt=tilt)


def _minus_x_face_samples(item: Item, pos: Vec3, tilt: float, n: int) -> list[Vec3]:
    """World-space samples of the item's -X face: N×N interior grid + corners.

    Corners make the minimum exact for planar faces against convex
    neighbours; the grid covers non-convex ones (density = contact_samples).
    """
    fracs = [0.0] + [(i + 0.5) / n for i in range(n)] + [1.0]
    out: list[Vec3] = []
    for fy in fracs:
        for fz in fracs:
            local = (
                -item.width / 2,
                -item.depth / 2 + item.depth * fy,
                item.height * fz,
            )
            out.append(add3(pos, rotate_zy(0.0, tilt, local)))
    return out


def _right_edge(item: Item, pl: Placement) -> float:
    """World X of the placed item's rightmost bounding corner."""
    xs = []
    for sx in (-item.width / 2, item.width / 2):
        for sz in (0.0, item.height):
            local = (sx, 0.0, sz)
            xs.append(pl.position[0] + rotate_zy(pl.yaw, pl.tilt, local)[0])
    return max(xs)
