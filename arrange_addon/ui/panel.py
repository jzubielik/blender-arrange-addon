"""N-sidebar panel (View3D ▸ N ▸ Arrange): one button per mode."""

from __future__ import annotations

import bpy


class ARRANGE_PT_panel(bpy.types.Panel):
    bl_label = "Arrange Demo"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Arrange"

    def draw(self, context):
        layout = self.layout
        layout.label(text="Select source + target (active)")
        col = layout.column(align=True)
        col.operator("arrange.place", text="Grid on Top", icon="MESH_GRID").mode = "GRID"
        col.operator("arrange.place", text="Along Curve", icon="CURVE_DATA").mode = "CURVE"
        col.operator("arrange.place", text="Radial Ring", icon="MESH_CIRCLE").mode = "RADIAL"
        layout.label(text="Tweak live in the F9 panel", icon="INFO")
