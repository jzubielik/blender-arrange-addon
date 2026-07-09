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
from mathutils import Euler, Matrix, Vector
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

    def overlaps(self, index: int, position: Vec3, yaw: float, tilt: float) -> bool:
        """Would item `index` at this transform intersect any existing geometry?

        Builds the candidate's evaluated mesh (depsgraph-evaluated, same
        source used by add_item) transformed exactly as add_item would place
        it, but lifted 1e-4 m in Z: a base resting exactly coplanar on a
        shelf board would otherwise register as a false-positive overlap
        from the two faces sharing the same plane.

        Deliberately done entirely in *world* space, unlike cast()'s
        per-object local-space convention: BVHTree.overlap needs both trees
        in one shared coordinate frame (there is no per-call transform), and
        re-expressing the candidate into each stored object's own local
        space (rebuilding a fresh BVHTree there every check) was measured to
        occasionally disagree with an equivalent world-space comparison by a
        few tenths of a mm for a rotated, many-triangle (beveled) mesh at
        near-zero clearance — a real discrepancy in Blender's BVH overlap
        for that combination, not just a rounding wobble an epsilon margin
        can paper over (raising BVHTree's own epsilon on both sides up to
        2 mm did not change the result in the case that surfaced this).
        World space sidesteps it entirely: every stored static/placed object
        is re-evaluated and rebuilt in world space fresh on each call
        (books are cheap meshes; this scene is small), matching the
        independent world-space measurement that is authoritative.
        """
        src = self._sources[index]
        dg = bpy.context.evaluated_depsgraph_get()
        eval_obj = src.evaluated_get(dg)
        mesh = eval_obj.to_mesh()
        lifted = (position[0], position[1], position[2] + 1e-4)
        world_xform = (
            Matrix.Translation(Vector(lifted))
            @ Euler((0.0, tilt, yaw), "XYZ").to_matrix().to_4x4()
            @ Matrix.Diagonal(Vector((*src.scale, 1.0)))
        )
        world_verts = [world_xform @ v.co for v in mesh.vertices]
        polys = [list(p.vertices) for p in mesh.polygons]
        eval_obj.to_mesh_clear()
        candidate_tree = BVHTree.FromPolygons(world_verts, polys)
        for _tree, obj in self._trees:
            other_eval = obj.evaluated_get(dg)
            other_mesh = other_eval.to_mesh()
            mw = obj.matrix_world
            other_world_verts = [mw @ v.co for v in other_mesh.vertices]
            other_polys = [list(p.vertices) for p in other_mesh.polygons]
            other_eval.to_mesh_clear()
            other_tree = BVHTree.FromPolygons(other_world_verts, other_polys)
            if other_tree.overlap(candidate_tree):
                return True
        return False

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
