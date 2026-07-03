"""Run inside Blender: make bpy-one FILE=tests/bpy/test_assets.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import bpy  # noqa: E402

from arrange_addon.core.assets import (  # noqa: E402
    add_bar_lights,
    make_bottle,
    make_counter,
    make_glass,
    make_room,
    make_shelf,
    make_stool,
    make_tray,
)


def _zmin(obj):
    return min((obj.matrix_world @ v.co).z for v in obj.data.vertices)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    for factory, name in ((make_stool, "Stool"), (make_glass, "Glass"), (make_bottle, "Bottle")):
        obj = factory(name)
        assert obj.type == "MESH" and len(obj.data.polygons) > 0, name
        assert obj.data.materials, f"{name} missing material"
        assert _zmin(obj) > -0.01, f"{name} must sit on Z=0, zmin={_zmin(obj)}"

    counter, guide = make_counter("Bar")
    assert counter.type == "MESH" and guide.type == "CURVE"
    assert counter.name in {o.name for o in bpy.context.scene.objects}
    assert guide.name in {o.name for o in bpy.context.scene.objects}
    assert guide.data.bevel_depth == 0.0, "guide must stay bevel-less for curve_polyline"

    shelf = make_shelf("Shelf", location=(0.0, 1.8, 1.5))
    tray = make_tray("Tray", location=(1.0, 1.2, 1.12))
    room = make_room()
    assert shelf.type == "MESH" and tray.type == "MESH" and room.type == "MESH"

    lights = add_bar_lights()
    assert any(o.type == "LIGHT" for o in lights), "expected at least one area light"
    print("OK assets")


main()
