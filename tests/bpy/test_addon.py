"""Run inside Blender: make bpy-one FILE=tests/bpy/test_addon.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import bpy  # noqa: E402

import arrange_addon  # noqa: E402
from arrange_addon.core.instancing import count_instances  # noqa: E402


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    arrange_addon.register()
    try:
        bpy.ops.mesh.primitive_cube_add(size=2.0)
        target = bpy.context.active_object
        bpy.ops.mesh.primitive_cone_add(radius1=0.1, depth=0.3)
        source = bpy.context.active_object

        source.select_set(True)
        target.select_set(True)
        bpy.context.view_layer.objects.active = target

        result = bpy.ops.arrange.place(mode="GRID", grid_rows=2, grid_cols=3, grid_margin=0.2)
        assert result == {"FINISHED"}, f"operator returned {result}"
        assert count_instances() == 6

        pts = next(o for o in bpy.context.scene.objects if o.name.startswith("Arrange_grid"))
        assert pts.modifiers.get("Instancer") is not None

        # poll: with only one object selected the operator must be unavailable
        bpy.ops.object.select_all(action="DESELECT")
        target.select_set(True)
        bpy.context.view_layer.objects.active = target
        assert not bpy.ops.arrange.place.poll(), "poll must require exactly 2 selected"
    finally:
        arrange_addon.unregister()
    print("OK addon")


main()
