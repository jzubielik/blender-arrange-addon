"""N-sidebar panel (View3D ▸ N ▸ Arrange): one button per mode."""

from __future__ import annotations

import bpy


def curve_mode_available(active_obj) -> bool:
    """Curve mode needs a CURVE target (the panel's active object)."""
    return active_obj is not None and active_obj.type == "CURVE"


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

        curve_ok = curve_mode_available(context.active_object)
        row = col.row()
        row.enabled = curve_ok
        row.operator("arrange.place", text="Along Curve", icon="CURVE_DATA").mode = "CURVE"

        col.operator("arrange.place", text="Radial Ring", icon="MESH_CIRCLE").mode = "RADIAL"

        if not curve_ok:
            layout.label(text="Along Curve needs a curve target", icon="INFO")
        layout.label(text="Tweak live in the F9 panel", icon="INFO")

        layout.separator()
        layout.label(text="Stack / Shelf (multi-select sources)")
        col2 = layout.column(align=True)
        col2.operator("arrange.stack", text="Stack on Top", icon="SORTSIZE").mode = "STACK"
        col2.operator("arrange.stack", text="Pack on Shelf", icon="BOOKMARKS").mode = "SHELF"
