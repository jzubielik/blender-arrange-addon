"""BVH adapter for SupportQuery + bpy-side stack/shelf entrypoints.

The adapter is also the effector: add_item() creates the linked duplicate
immediately, updates the depsgraph and indexes the duplicate's evaluated
geometry, so casts always see exactly what will render — Suzanne's real
head, not her bounding box.

Idempotency follows the v1 rule (reuse, don't delete datablocks): existing
`prefix.NNN` result objects are reused by index (obj.data is swapped to the
source mesh); finalize() removes only excess *objects*, never mesh data.

Static geometry for casts = all scene MESH objects except the sources and
anything named `Arrange_*`. GN instances from grid/curve/radial are attached
to `Arrange_<mode>` points objects, so v1 instances are invisible to casts
(real meshes only) — a documented limitation.
"""

from __future__ import annotations

import bpy
from mathutils import Euler, Vector
from mathutils.bvhtree import BVHTree

from .core.instancing import bbox_top_frame
from .core.params import ShelfParams, StackParams
from .core.placing import PlacementResult, shelf_placements, stack_placements
from .core.support import Hit, Item, Vec3

_FAR = 1.0e6


def item_of(obj: bpy.types.Object) -> Item:
    # obj.bound_box is cached and can be stale after direct mesh-vertex edits
    # (e.g. a freshly-built source) until the view layer re-evaluates it.
    bpy.context.view_layer.update()
    xs = [c[0] for c in obj.bound_box]
    ys = [c[1] for c in obj.bound_box]
    zs = [c[2] for c in obj.bound_box]
    sx, sy, sz = obj.scale
    return Item(
        width=(max(xs) - min(xs)) * abs(sx),
        depth=(max(ys) - min(ys)) * abs(sy),
        height=(max(zs) - min(zs)) * abs(sz),
    )


def _result_pool(prefix: str) -> list[bpy.types.Object]:
    pool = [o for o in bpy.data.objects if o.name == prefix or o.name.startswith(prefix + ".")]
    return sorted(pool, key=lambda o: o.name)


class BVHSupportQuery:
    def __init__(
        self,
        sources: list[bpy.types.Object],
        prefix: str,
        static_objects: list[bpy.types.Object],
    ):
        dg = bpy.context.evaluated_depsgraph_get()
        # BVHTree.FromObject builds the tree in the object's local (mesh) space,
        # not world space — casts must transform origin/direction into local
        # space and transform hits back, or every object appears at the origin
        # with unscaled unit-cube geometry.
        self._trees: list[tuple[BVHTree, "bpy.types.Object"]] = [
            (BVHTree.FromObject(o, dg), o) for o in static_objects
        ]
        self._sources = sources
        self._prefix = prefix
        self._pool = _result_pool(prefix)
        self.created: list[bpy.types.Object] = []

    def cast(self, origin: Vec3, direction: Vec3) -> Hit | None:
        best: Hit | None = None
        o_world, d_world = Vector(origin), Vector(direction)
        for tree, obj in self._trees:
            mw = obj.matrix_world
            mw_inv = mw.inverted()
            o_local = mw_inv @ o_world
            d_local = (mw_inv.to_3x3() @ d_world).normalized()
            loc, normal, _index, _dist = tree.ray_cast(o_local, d_local, _FAR)
            if loc is None:
                continue
            world_loc = mw @ loc
            world_normal = (mw.to_3x3() @ normal).normalized()
            dist = (world_loc - o_world).length
            if best is None or dist < best.distance:
                best = Hit(point=tuple(world_loc), normal=tuple(world_normal), distance=dist)
        return best

    def add_item(self, index: int, position: Vec3, yaw: float, tilt: float) -> None:
        src = self._sources[index]
        n = len(self.created)
        if n < len(self._pool):
            dup = self._pool[n]
            dup.data = src.data
        else:
            dup = bpy.data.objects.new(f"{self._prefix}.{n:03d}", src.data)
            bpy.context.scene.collection.objects.link(dup)
        dup.location = position
        dup.rotation_euler = Euler((0.0, tilt, yaw), "XYZ")
        dup.scale = src.scale[:]
        self.created.append(dup)
        bpy.context.view_layer.update()
        tree = BVHTree.FromObject(dup, bpy.context.evaluated_depsgraph_get())
        self._trees.append((tree, dup))

    def finalize(self) -> None:
        for obj in self._pool[len(self.created) :]:
            bpy.data.objects.remove(obj)  # objects only; mesh data lives on the source


def _static_meshes(sources: list[bpy.types.Object]) -> list[bpy.types.Object]:
    return [
        o
        for o in bpy.context.scene.objects
        if o.type == "MESH" and o not in sources and not o.name.startswith("Arrange_")
    ]


def run_stack(
    sources: list[bpy.types.Object],
    target: bpy.types.Object,
    params: StackParams,
    prefix: str = "Arrange_stack",
) -> PlacementResult:
    order = sorted(sources, key=lambda o: o.name)
    cycle = [order[i % len(order)] for i in range(params.count)]
    items = [item_of(o) for o in cycle]
    center, _w, _d, z_top = bbox_top_frame(target)
    cx = params.center_x if params.center_x is not None else center.x
    cy = params.center_y if params.center_y is not None else center.y
    query = BVHSupportQuery(cycle, prefix, _static_meshes(sources))
    result = stack_placements(items, query, params, (cx, cy), z_top)
    query.finalize()
    return result


def run_shelf(
    sources: list[bpy.types.Object],
    target: bpy.types.Object,
    params: ShelfParams,
    prefix: str = "Arrange_shelf",
) -> PlacementResult:
    order = sorted(sources, key=lambda o: o.name)
    items = [item_of(o) for o in order]
    center, width, _depth, z_top = bbox_top_frame(target)
    max_h = max(i.height for i in items)
    query = BVHSupportQuery(order, prefix, _static_meshes(sources))
    result = shelf_placements(
        items,
        query,
        params,
        start_x=center.x - width / 2,
        end_x=center.x + width / 2,
        y=center.y,
        z_from=z_top + max_h + 0.01,
    )
    query.finalize()
    return result
