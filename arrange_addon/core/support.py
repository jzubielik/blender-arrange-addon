"""Spatial queries for stack/shelf placement — pure Python, no bpy.

SupportQuery is the single seam between the placement algorithms and scene
geometry. Production adapter: bpy_support.BVHSupportQuery (BVH ray casts on
the real meshes). Test stub: BoxWorld — an optional floor plane plus
oriented boxes cast via the slab test, exact for planar faces.

Conventions: item origins sit at bottom-center (base at Z=0, like the
procedural assets); rotations are Blender euler XYZ (0, tilt, yaw), i.e.
world matrix R = Rz(yaw) @ Ry(tilt).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Protocol

Vec3 = tuple[float, float, float]

_EPS = 1e-9


@dataclass(frozen=True)
class Hit:
    point: Vec3
    normal: Vec3
    distance: float


@dataclass(frozen=True)
class Item:
    """Local-space bounding-box extents of one element to place."""

    width: float  # X
    depth: float  # Y
    height: float  # Z


class SupportQuery(Protocol):
    def cast(self, origin: Vec3, direction: Vec3) -> Hit | None:
        """Nearest hit strictly in front of origin along a unit direction."""

    def add_item(self, index: int, position: Vec3, yaw: float, tilt: float) -> None:
        """Register item `index` as placed so subsequent casts see it."""


def add3(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub3(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def rotate_zy(yaw: float, tilt: float, v: Vec3) -> Vec3:
    """Apply R = Rz(yaw) @ Ry(tilt) to v."""
    x, y, z = v
    ct, st = math.cos(tilt), math.sin(tilt)
    x, z = x * ct + z * st, -x * st + z * ct
    cy, sy = math.cos(yaw), math.sin(yaw)
    return (x * cy - y * sy, x * sy + y * cy, z)


def _rotate_zy_inv(yaw: float, tilt: float, v: Vec3) -> Vec3:
    x, y, z = v
    cy, sy = math.cos(yaw), math.sin(yaw)
    x, y = x * cy + y * sy, -x * sy + y * cy
    ct, st = math.cos(tilt), math.sin(tilt)
    return (x * ct - z * st, y, x * st + z * ct)


@dataclass(frozen=True)
class _Box:
    center: Vec3
    size: Vec3
    yaw: float = 0.0
    tilt: float = 0.0

    def cast(self, origin: Vec3, direction: Vec3) -> Hit | None:
        o = _rotate_zy_inv(self.yaw, self.tilt, sub3(origin, self.center))
        d = _rotate_zy_inv(self.yaw, self.tilt, direction)
        tmin, tmax, axis = -math.inf, math.inf, -1
        for i in range(3):
            half = self.size[i] / 2
            if abs(d[i]) < _EPS:
                if abs(o[i]) > half:
                    return None
                continue
            t1, t2 = (-half - o[i]) / d[i], (half - o[i]) / d[i]
            lo, hi = min(t1, t2), max(t1, t2)
            if lo > tmin:
                tmin, axis = lo, i
            tmax = min(tmax, hi)
            if tmin > tmax:
                return None
        if axis < 0 or tmin < _EPS:  # inside or behind: not a support hit
            return None
        p_local = tuple(o[i] + tmin * d[i] for i in range(3))
        n_local = [0.0, 0.0, 0.0]
        n_local[axis] = 1.0 if p_local[axis] > 0 else -1.0
        return Hit(
            point=add3(rotate_zy(self.yaw, self.tilt, p_local), self.center),
            normal=rotate_zy(self.yaw, self.tilt, (n_local[0], n_local[1], n_local[2])),
            distance=tmin,
        )


class BoxWorld:
    """Test stub: optional floor plane at floor_z plus oriented boxes."""

    def __init__(self, items: list[Item], floor_z: float | None = None):
        self._items = items
        self._boxes: list[_Box] = []
        self.floor_z = floor_z
        self.placed: list[tuple[int, Vec3, float, float]] = []

    def add_static_box(self, center: Vec3, size: Vec3, yaw: float = 0.0, tilt: float = 0.0) -> None:
        self._boxes.append(_Box(center, size, yaw, tilt))

    def add_item(self, index: int, position: Vec3, yaw: float, tilt: float) -> None:
        it = self._items[index]
        center = add3(position, rotate_zy(yaw, tilt, (0.0, 0.0, it.height / 2)))
        self._boxes.append(_Box(center, (it.width, it.depth, it.height), yaw, tilt))
        self.placed.append((index, position, yaw, tilt))

    def cast(self, origin: Vec3, direction: Vec3) -> Hit | None:
        best: Hit | None = None
        for box in self._boxes:
            hit = box.cast(origin, direction)
            if hit is not None and (best is None or hit.distance < best.distance):
                best = hit
        if self.floor_z is not None and abs(direction[2]) > _EPS:
            t = (self.floor_z - origin[2]) / direction[2]
            if t > _EPS and (best is None or t < best.distance):
                point = (
                    origin[0] + t * direction[0],
                    origin[1] + t * direction[1],
                    self.floor_z,
                )
                best = Hit(point=point, normal=(0.0, 0.0, 1.0), distance=t)
        return best
