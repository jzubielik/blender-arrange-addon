"""Run inside Blender: make bpy-one FILE=tests/bpy/test_panel.py
Curve mode is available only when the active target is a curve."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import bpy  # noqa: E402

import arrange_addon  # noqa: E402
from arrange_addon.ui.panel import curve_mode_available  # noqa: E402


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    arrange_addon.register()
    try:
        # None active object -> unavailable
        assert curve_mode_available(None) is False, "None should be unavailable"

        # MESH target -> unavailable
        bpy.ops.mesh.primitive_cube_add(size=2.0)
        mesh_obj = bpy.context.active_object
        assert mesh_obj.type == "MESH"
        assert curve_mode_available(mesh_obj) is False, "mesh target should disable curve mode"

        # CURVE target -> available
        bpy.ops.curve.primitive_bezier_curve_add()
        curve_obj = bpy.context.active_object
        assert curve_obj.type == "CURVE"
        assert curve_mode_available(curve_obj) is True, "curve target should enable curve mode"
    finally:
        arrange_addon.unregister()
    print("OK panel")


main()
