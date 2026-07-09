"""The arrange operator — properties live on the operator, so Blender's
F9/redo panel gives live parameter tweaking for free (REGISTER + UNDO)."""

from __future__ import annotations

import math

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty

from ..core.instancing import arrange
from ..core.params import (
    CurveParams,
    GridParams,
    ParamsError,
    RadialParams,
    ShelfParams,
    StackParams,
)


class ARRANGE_OT_place(bpy.types.Operator):
    """Arrange the selected object onto/around the active object"""

    bl_idname = "arrange.place"
    bl_label = "Arrange"
    bl_options = {"REGISTER", "UNDO"}

    mode: EnumProperty(
        name="Mode",
        items=[
            ("GRID", "Grid", "N×M grid on the target's top plane"),
            ("CURVE", "Along Curve", "Even slots along a curve target"),
            ("RADIAL", "Radial", "Ring around the target"),
        ],
        default="GRID",
    )
    grid_rows: IntProperty(name="Rows", default=2, min=1, max=64)
    grid_cols: IntProperty(name="Columns", default=4, min=1, max=64)
    grid_margin: FloatProperty(name="Margin", default=0.05, min=0.0, subtype="DISTANCE")
    grid_jitter: FloatProperty(name="Jitter", default=0.0, min=0.0, subtype="DISTANCE")
    seed: IntProperty(name="Seed", default=7, min=0)
    curve_count: IntProperty(name="Count", default=5, min=1, max=256)
    curve_offset: FloatProperty(name="Offset", default=0.0, subtype="DISTANCE")
    align_tangent: BoolProperty(name="Align to Tangent", default=True)
    radial_count: IntProperty(name="Count", default=7, min=1, max=256)
    radius: FloatProperty(name="Radius", default=0.28, min=0.001, subtype="DISTANCE")
    start_angle: FloatProperty(name="Start Angle", default=0.0, subtype="ANGLE")
    face_center: BoolProperty(name="Face Center", default=True)

    @classmethod
    def poll(cls, context):
        return (
            context.mode == "OBJECT"
            and len(context.selected_objects) == 2
            and context.active_object in context.selected_objects
        )

    def execute(self, context):
        target = context.active_object
        source = next(o for o in context.selected_objects if o != target)
        try:
            if self.mode == "GRID":
                params = GridParams(
                    rows=self.grid_rows,
                    cols=self.grid_cols,
                    margin=self.grid_margin,
                    jitter=self.grid_jitter,
                    seed=self.seed,
                )
                points = arrange(source, target, "grid", params)
            elif self.mode == "CURVE":
                params = CurveParams(
                    count=self.curve_count,
                    offset=self.curve_offset,
                    align_tangent=self.align_tangent,
                )
                points = arrange(source, target, "curve", params)
            else:
                params = RadialParams(
                    count=self.radial_count,
                    radius=self.radius,
                    start_angle_deg=math.degrees(self.start_angle),
                    face_center=self.face_center,
                )
                points = arrange(source, target, "radial", params)
        except ParamsError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Arranged {len(points.data.vertices)} × '{source.name}'")
        return {"FINISHED"}

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "mode")
        if self.mode == "GRID":
            layout.prop(self, "grid_rows")
            layout.prop(self, "grid_cols")
            layout.prop(self, "grid_margin")
            layout.prop(self, "grid_jitter")
            layout.prop(self, "seed")
        elif self.mode == "CURVE":
            layout.prop(self, "curve_count")
            layout.prop(self, "curve_offset")
            layout.prop(self, "align_tangent")
        else:
            layout.prop(self, "radial_count")
            layout.prop(self, "radius")
            layout.prop(self, "start_angle")
            layout.prop(self, "face_center")


class ARRANGE_OT_stack(bpy.types.Operator):
    """Stack the selected objects on, or shelf-pack them along, the active object"""

    bl_idname = "arrange.stack"
    bl_label = "Stack / Shelf"
    bl_options = {"REGISTER", "UNDO"}

    mode: EnumProperty(
        name="Mode",
        items=[
            ("STACK", "Stack on Top", "Drop elements onto whatever is below"),
            ("SHELF", "Pack on Shelf", "Side-by-side along the target with contact"),
        ],
        default="STACK",
    )
    count: IntProperty(name="Count", default=5, min=1, max=256)
    jitter: FloatProperty(name="Jitter", default=0.0, min=0.0, subtype="DISTANCE")
    seed: IntProperty(name="Seed", default=0, min=0)
    gap: FloatProperty(name="Gap", default=0.002, min=0.0, subtype="DISTANCE")
    lean_angle: FloatProperty(
        name="Lean Angle",
        default=math.radians(12.0),
        min=0.0,
        max=math.radians(89.0),
        subtype="ANGLE",
    )
    lean: EnumProperty(
        name="Lean",
        items=[
            ("none", "None", "All elements vertical"),
            ("last", "Last", "Only the final element leans"),
            ("every_n", "Every Nth", "Every Nth element leans"),
        ],
        default="last",
    )
    lean_every: IntProperty(name="Every", default=4, min=2, max=64)

    @classmethod
    def poll(cls, context):
        return (
            context.mode == "OBJECT"
            and len(context.selected_objects) >= 2
            and context.active_object in context.selected_objects
        )

    def execute(self, context):
        from ..bpy_support import run_shelf, run_stack

        target = context.active_object
        sources = [o for o in context.selected_objects if o != target and o.type == "MESH"]
        if not sources:
            self.report({"ERROR"}, "select at least one MESH source besides the target")
            return {"CANCELLED"}
        try:
            if self.mode == "STACK":
                params = StackParams(count=self.count, jitter=self.jitter, seed=self.seed)
                params.validate("stack")
                result = run_stack(sources, target, params)
            else:
                params = ShelfParams(
                    gap=self.gap,
                    lean_angle=math.degrees(self.lean_angle),
                    lean=self.lean,
                    lean_every=self.lean_every,
                    seed=self.seed,
                )
                params.validate("shelf")
                result = run_shelf(sources, target, params)
        except ParamsError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        if not result.placed:
            self.report({"ERROR"}, "nothing placed — nothing fits or no support hit")
            return {"CANCELLED"}
        self.report({"INFO"}, f"{len(result.placed)} placed, {len(result.skipped)} skipped")
        return {"FINISHED"}

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "mode")
        layout.prop(self, "seed")
        if self.mode == "STACK":
            layout.prop(self, "count")
            layout.prop(self, "jitter")
        else:
            layout.prop(self, "gap")
            layout.prop(self, "lean")
            if self.lean != "none":
                layout.prop(self, "lean_angle")
            if self.lean == "every_n":
                layout.prop(self, "lean_every")
