"""Placement math — pure Python, deterministic, unit-tested without Blender.

All functions return Placements in a LOCAL frame: grid/radial are centered on
the origin (the bpy layer translates them to the target), polyline placements
are in the same space as the input points. yaw rotates around +Z; assets are
authored with their front along +X.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .params import CurveParams, GridParams, ParamsError, RadialParams


@dataclass(frozen=True)
class Placement:
    position: tuple[float, float, float]
    yaw: float = 0.0
    tilt: float = 0.0  # rad, rotation around Y before yaw (euler XYZ (0, tilt, yaw)); shelf lean


def grid_placements(width: float, depth: float, z: float, p: GridParams) -> list[Placement]:
    usable_w = width - 2 * p.margin
    usable_d = depth - 2 * p.margin
    if (p.cols > 1 and usable_w <= 0) or (p.rows > 1 and usable_d <= 0):
        raise ParamsError(
            f"grid margin {p.margin} leaves no usable area on a {width}x{depth} surface"
        )
    xs = (
        [0.0]
        if p.cols == 1
        else [i * usable_w / (p.cols - 1) - usable_w / 2 for i in range(p.cols)]
    )
    ys = (
        [0.0]
        if p.rows == 1
        else [j * usable_d / (p.rows - 1) - usable_d / 2 for j in range(p.rows)]
    )
    rng = random.Random(p.seed)
    out: list[Placement] = []
    for y in ys:
        for x in xs:
            jx = rng.uniform(-p.jitter, p.jitter) if p.jitter > 0 else 0.0
            jy = rng.uniform(-p.jitter, p.jitter) if p.jitter > 0 else 0.0
            out.append(Placement(position=(x + jx, y + jy, z)))
    return out


def polyline_placements(
    points: list[tuple[float, float, float]], p: CurveParams
) -> list[Placement]:
    if len(points) < 2:
        raise ParamsError("polyline needs at least 2 points")
    seg_lengths = [math.dist(points[i], points[i + 1]) for i in range(len(points) - 1)]
    total = sum(seg_lengths)
    if total <= 0:
        raise ParamsError("polyline has zero length")
    n = max(1, int(total / p.spacing)) if p.spacing is not None else p.count
    out: list[Placement] = []
    for i in range(n):
        t = (i + 0.5) * total / n  # centered slots: no instance collides with the ends
        pos, tangent = _point_at(points, seg_lengths, t)
        yaw = math.atan2(tangent[1], tangent[0]) if p.align_tangent else 0.0
        # lateral offset: left of travel = tangent rotated +90° around Z
        lx, ly = -tangent[1], tangent[0]
        out.append(
            Placement(
                position=(pos[0] + lx * p.offset, pos[1] + ly * p.offset, pos[2]),
                yaw=yaw,
            )
        )
    return out


def radial_placements(z: float, p: RadialParams) -> list[Placement]:
    out: list[Placement] = []
    start = math.radians(p.start_angle_deg)
    for i in range(p.count):
        angle = start + i * 2 * math.pi / p.count
        yaw = angle + math.pi if p.face_center else 0.0
        out.append(
            Placement(
                position=(p.radius * math.cos(angle), p.radius * math.sin(angle), z),
                yaw=yaw,
            )
        )
    return out


def _point_at(points, seg_lengths, t):
    """Position + unit tangent at arc-length t along the polyline."""
    acc = 0.0
    for i, seg in enumerate(seg_lengths):
        if t <= acc + seg or i == len(seg_lengths) - 1:
            u = 0.0 if seg == 0 else (t - acc) / seg
            a, b = points[i], points[i + 1]
            pos = tuple(a[k] + (b[k] - a[k]) * u for k in range(3))
            d = math.dist(a, b) or 1.0
            tangent = tuple((b[k] - a[k]) / d for k in range(3))
            return pos, tangent
        acc += seg
    raise AssertionError("unreachable")
