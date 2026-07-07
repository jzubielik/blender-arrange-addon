"""Run inside Blender: make bpy-one FILE=tests/bpy/test_instancing.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import bpy  # noqa: E402

from arrange_addon.core.instancing import (  # noqa: E402
    arrange,
    count_instances,
    curve_polyline,
)
from arrange_addon.core.params import CurveParams, GridParams, ParamsError, RadialParams  # noqa: E402


def _cube(name, size=2.0, location=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=size, location=location)
    obj = bpy.context.active_object
    obj.name = name
    return obj


def _cone(name):
    bpy.ops.mesh.primitive_cone_add(radius1=0.1, depth=0.3)
    obj = bpy.context.active_object
    obj.name = name
    return obj


def _line_curve(name, start=(0, 0, 0), end=(4, 0, 0)):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions = "3D"
    spline = data.splines.new("POLY")
    spline.points.add(1)
    spline.points[0].co = (*start, 1.0)
    spline.points[1].co = (*end, 1.0)
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    target = _cube("Table", size=2.0, location=(1.0, 2.0, 0.0))  # top at z=1
    source = _cone("Widget")

    pts = arrange(source, target, "grid", GridParams(rows=2, cols=3, margin=0.2))
    assert pts.name.startswith("Arrange_grid")
    assert pts.modifiers.get("Instancer") is not None
    assert len(pts.data.vertices) == 6
    zs = {round((pts.matrix_world @ v.co).z, 5) for v in pts.data.vertices}
    assert zs == {1.0}, f"grid must sit on the bbox top plane, got {zs}"
    assert count_instances() == 6

    curve = _line_curve("Rail")
    poly = curve_polyline(curve)
    # edge-chain walk may start from either endpoint — assert order-agnostically
    assert len(poly) >= 2 and {round(poly[0][0], 6), round(poly[-1][0], 6)} == {0.0, 4.0}
    pts2 = arrange(source, curve, "curve", CurveParams(count=4))
    assert len(pts2.data.vertices) == 4
    assert count_instances() == 6 + 4

    pts3 = arrange(source, target, "radial", RadialParams(count=5, radius=1.5))
    assert len(pts3.data.vertices) == 5
    dists = {
        round(((pts3.matrix_world @ v.co).xy - target.matrix_world.translation.xy).length, 4)
        for v in pts3.data.vertices
    }
    assert dists == {1.5}, f"radial ring must honour the radius, got {dists}"
    assert count_instances() == 6 + 4 + 5

    try:
        arrange(source, target, "curve", CurveParams(count=3))
        raise AssertionError("curve mode with a MESH target must raise ParamsError")
    except ParamsError:
        pass

    # Idempotent per mode: re-running the same mode replaces its result rather
    # than accumulating orphans (regression: F9 redo left Arrange_grid.NNN behind,
    # piling instances to 24 where 16 was intended).
    before = count_instances()
    arrange(source, target, "grid", GridParams(rows=2, cols=4, margin=0.2))  # was 2x3
    grid_objs = [o for o in bpy.data.objects if o.name.startswith("Arrange_grid")]
    assert len(grid_objs) == 1, (
        f"grid must not accumulate objects, got {[o.name for o in grid_objs]}"
    )
    assert count_instances() == before - 6 + 8, "grid re-run must replace, not add"
    print("OK instancing")


main()
