"""Procedural bar props — stylized, low-poly, built in bmesh/primitives.

Everything the hero scene needs is generated in code: no external assets.
All props: base at Z=0, front along +X (yaw conventions in layout.py).
"""

from __future__ import annotations

import math
import random

import bmesh
import bpy
from mathutils import Matrix


def _material(name, color, roughness=0.7, metallic=0.0, emission=0.0, transmission=0.0):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        if emission > 0:
            bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
            bsdf.inputs["Emission Strength"].default_value = emission
        if transmission > 0:
            bsdf.inputs["Transmission Weight"].default_value = transmission
            bsdf.inputs["Roughness"].default_value = 0.05
    return mat


def _to_object(bm, name, materials):
    minz = min((v.co.z for v in bm.verts), default=0.0)
    for v in bm.verts:
        v.co.z -= minz
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    for mat in materials:
        obj.data.materials.append(mat)
    return obj


def _link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj


def make_stool(name: str) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        segments=16,
        radius1=0.17,
        radius2=0.17,
        depth=0.04,
        matrix=Matrix.Translation((0, 0, 0.65)),
    )
    for k in range(4):
        ang = math.pi / 4 + k * math.pi / 2
        x, y = 0.12 * math.cos(ang), 0.12 * math.sin(ang)
        tilt = Matrix.Rotation(0.08, 4, (-math.sin(ang), math.cos(ang), 0.0))
        bmesh.ops.create_cone(
            bm,
            cap_ends=True,
            segments=8,
            radius1=0.015,
            radius2=0.012,
            depth=0.63,
            matrix=Matrix.Translation((x, y, 0.315)) @ tilt,
        )
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    # Assign material by face center Z: seat disk is at z≈0.65, legs below
    for f in bm.faces:
        cz = sum(v.co.z for v in f.verts) / len(f.verts)
        f.material_index = 0 if cz > 0.55 else 1
    return _to_object(
        bm,
        name,
        [
            _material("StoolSeat", (0.72, 0.42, 0.18), roughness=0.5),
            _material("StoolLegs", (0.10, 0.10, 0.11), metallic=0.9, roughness=0.35),
        ],
    )


def make_glass(name: str) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        segments=16,
        radius1=0.028,
        radius2=0.036,
        depth=0.11,
        matrix=Matrix.Translation((0, 0, 0.055)),
    )
    return _to_object(bm, name, [_material("GlassMat", (0.9, 0.95, 1.0), transmission=1.0)])


def make_bottle(name: str) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        segments=16,
        radius1=0.034,
        radius2=0.034,
        depth=0.20,
        matrix=Matrix.Translation((0, 0, 0.10)),
    )
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        segments=16,
        radius1=0.034,
        radius2=0.011,
        depth=0.05,
        matrix=Matrix.Translation((0, 0, 0.225)),
    )
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        segments=12,
        radius1=0.011,
        radius2=0.011,
        depth=0.07,
        matrix=Matrix.Translation((0, 0, 0.285)),
    )
    return _to_object(bm, name, [_material("BottleMat", (0.05, 0.18, 0.08), transmission=0.9)])


#: bar counter runs along +X; the guide curve is 0.45 m in FRONT (−Y side).
_COUNTER_LEN = 3.6
_COUNTER_H = 1.08
_COUNTER_W = 0.55


def make_counter(name: str) -> tuple[bpy.types.Object, bpy.types.Object]:
    bm = bmesh.new()
    # base block
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= _COUNTER_LEN
        v.co.y *= _COUNTER_W
        v.co.z *= _COUNTER_H
        v.co.z += _COUNTER_H / 2
    base_faces = len(bm.faces)
    # top slab, slightly proud of the base
    bmesh.ops.create_cube(bm, size=1.0)
    bm.verts.ensure_lookup_table()
    for v in bm.verts[-8:]:
        v.co.x *= _COUNTER_LEN + 0.08
        v.co.y *= _COUNTER_W + 0.10
        v.co.z *= 0.05
        v.co.z += _COUNTER_H + 0.025
    bm.faces.ensure_lookup_table()
    for i, f in enumerate(bm.faces):
        f.material_index = 0 if i < base_faces else 1
    counter = _link(
        _to_object(
            bm,
            name,
            [
                _material("CounterBase", (0.10, 0.06, 0.04), roughness=0.6),
                _material("CounterTop", (0.35, 0.20, 0.09), roughness=0.25),
            ],
        )
    )

    data = bpy.data.curves.new(f"{name}_guide", "CURVE")
    data.dimensions = "3D"
    spline = data.splines.new("POLY")
    spline.points.add(1)
    y = -(_COUNTER_W / 2 + 0.45)
    spline.points[0].co = (-_COUNTER_LEN / 2 + 0.25, y, 0.0, 1.0)
    spline.points[1].co = (_COUNTER_LEN / 2 - 0.25, y, 0.0, 1.0)
    guide = bpy.data.objects.new(f"{name}_guide", data)
    _link(guide)
    return counter, guide


def make_shelf(name: str, location) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= 2.6
        v.co.y *= 0.24
        v.co.z *= 0.035
    obj = _to_object(bm, name, [_material("CounterTop", (0.35, 0.20, 0.09), roughness=0.25)])
    obj.location = location
    return _link(obj)


def make_tray(name: str, location) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        segments=24,
        radius1=0.30,
        radius2=0.30,
        depth=0.02,
        matrix=Matrix.Translation((0, 0, 0.01)),
    )
    obj = _to_object(
        bm, name, [_material("StoolLegs", (0.08, 0.08, 0.09), metallic=0.9, roughness=0.35)]
    )
    obj.location = location
    return _link(obj)


def make_room() -> bpy.types.Object:
    bm = bmesh.new()
    # floor 8x6 centered a bit toward the camera side
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= 8.0
        v.co.y *= 6.0
        v.co.z *= 0.05
        v.co.z -= 0.025
    floor_faces = len(bm.faces)
    # back wall behind the bar (+Y side)
    bmesh.ops.create_cube(bm, size=1.0)
    bm.verts.ensure_lookup_table()
    for v in bm.verts[-8:]:
        v.co.x *= 8.0
        v.co.y *= 0.05
        v.co.z *= 3.0
        v.co.y += 2.4
        v.co.z += 1.5
    # right side wall (+X side) to close the void visible from camera
    bmesh.ops.create_cube(bm, size=1.0)
    bm.verts.ensure_lookup_table()
    for v in bm.verts[-8:]:
        v.co.x *= 0.05
        v.co.y *= 6.0
        v.co.z *= 3.0
        v.co.x += 2.2
        v.co.z += 1.5
    bm.faces.ensure_lookup_table()
    for i, f in enumerate(bm.faces):
        if i < floor_faces:
            f.material_index = 0
        else:
            f.material_index = 1
    return _link(
        _to_object(
            bm,
            "Room",
            [
                _material("Floor", (0.16, 0.10, 0.06), roughness=0.4),
                _material("Wall", (0.14, 0.09, 0.08), roughness=0.9),
            ],
        )
    )


def add_bar_lights() -> list[bpy.types.Object]:
    out = []
    # Key over counter: warm overhead
    key = bpy.data.lights.new("BarKey", "AREA")
    key.energy = 250.0
    key.color = (1.0, 0.75, 0.5)
    key.size = 4.0
    key_obj = bpy.data.objects.new("BarKey", key)
    key_obj.location = (0.0, -0.4, 2.8)
    out.append(_link(key_obj))

    # Fill from front-right high: covers stool area and right side
    fill = bpy.data.lights.new("BarFill", "AREA")
    fill.energy = 120.0
    fill.color = (0.7, 0.75, 1.0)
    fill.size = 4.5
    fill_obj = bpy.data.objects.new("BarFill", fill)
    fill_obj.location = (2.5, -2.5, 3.5)
    fill_obj.rotation_euler = (math.radians(30), 0.0, math.radians(-30))
    out.append(_link(fill_obj))

    # Stool fill: point light close to stool row — omnidirectional, hits tops from all sides
    stool_fill = bpy.data.lights.new("StoolFill", "POINT")
    stool_fill.energy = 30.0
    stool_fill.color = (1.0, 0.75, 0.5)
    stool_fill.shadow_soft_size = 0.5
    stool_obj = bpy.data.objects.new("StoolFill", stool_fill)
    stool_obj.location = (0.0, -0.6, 1.5)
    out.append(_link(stool_obj))

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= 2.6
        v.co.y *= 0.04
        v.co.z *= 0.02
    strip = _to_object(bm, "ShelfGlow", [_material("GlowStrip", (1.0, 0.55, 0.25), emission=2.5)])
    strip.location = (0.0, 1.78, 1.46)
    out.append(_link(strip))
    return out


_BOOK_PALETTE = [
    (0.55, 0.12, 0.10),
    (0.10, 0.25, 0.45),
    (0.13, 0.35, 0.18),
    (0.60, 0.45, 0.12),
    (0.35, 0.15, 0.40),
    (0.16, 0.16, 0.18),
]


def make_book(name: str, seed: int) -> bpy.types.Object:
    """Beveled box with seeded dimensions; material 0 cover, 1 pages (+Y face)."""
    rng = random.Random(seed)
    w = rng.uniform(0.025, 0.06)
    d = rng.uniform(0.12, 0.20)
    h = rng.uniform(0.18, 0.28)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(w, d, h), verts=bm.verts)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.0015, segments=1, affect="EDGES")
    bm.normal_update()
    for face in bm.faces:
        face.material_index = 1 if face.normal.y > 0.9 else 0
    cover = _material(f"{name}_cover", rng.choice(_BOOK_PALETTE), roughness=0.55)
    pages = _material("BookPages", (0.92, 0.88, 0.80), roughness=0.9)
    return _to_object(bm, name, [cover, pages])


def _board(name: str, size, location, mat) -> bpy.types.Object:
    # location is the part's BASE (min-Z), not its center — _to_object shifts
    # the mesh so its own minimum Z sits at 0 (origin-at-base convention).
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    obj = _to_object(bm, name, [mat])
    obj.location = location
    return _link(obj)


def make_bookshelf(name: str, width: float = 1.0, levels: int = 2, location=(0.0, 0.0, 0.0)):
    """Open bookcase. Returns (all parts, level boards) — each board is a
    separate object so it can be a shelf-run target.

    The bottom board is a thicker plinth (0.05 m) so the case reads as
    visibly grounded once its base sits on the room floor (see
    scene._FLOOR_TOP); the boards above stay thin (0.02 m) shelves."""
    wood = _material("CaseWood", (0.28, 0.18, 0.10), roughness=0.6)
    lx, ly, lz = location
    board_t, depth, level_h = 0.02, 0.24, 0.34
    plinth_t = 0.05
    height = levels * level_h + board_t
    parts: list[bpy.types.Object] = []
    boards: list[bpy.types.Object] = []
    for side, sx in (("L", -1.0), ("R", 1.0)):
        parts.append(
            _board(
                f"{name}_side{side}",
                (board_t, depth, height),
                (lx + sx * (width / 2 + board_t / 2), ly, lz),
                wood,
            )
        )
    parts.append(
        _board(
            f"{name}_back",
            (width + 2 * board_t, board_t, height),
            (lx, ly + depth / 2 + board_t / 2, lz),
            wood,
        )
    )
    for lvl in range(levels):
        if lvl == 0:
            # bottom board is a thicker plinth at the case's base, spanning
            # [lz, lz + plinth_t] — it reads as a visible foot once the case
            # sits on the room floor. Boards above are unaffected: level_h
            # spacing is measured from lz, so board1 stays at [lz + level_h, ...].
            board = _board(
                f"{name}_board{lvl}",
                (width, depth, plinth_t),
                (lx, ly, lz),
                wood,
            )
        else:
            board = _board(
                f"{name}_board{lvl}",
                (width, depth, board_t),
                (lx, ly, lz + lvl * level_h),
                wood,
            )
        parts.append(board)
        boards.append(board)
    parts.append(
        _board(
            f"{name}_top",
            (width, depth, board_t),
            (lx, ly, lz + height - board_t),
            wood,
        )
    )
    return parts, boards


def make_plate(name: str) -> bpy.types.Object:
    """Flat flared plate with a shallow well — stacks rest on the rim."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=0.075, radius2=0.11, depth=0.028)
    top = max(bm.faces, key=lambda f: f.calc_center_median().z)
    res = bmesh.ops.inset_individual(bm, faces=[top], thickness=0.02, depth=0.0)
    inner = [f for f in bm.faces if f not in res["faces"] and f.calc_center_median().z > 0.01]
    for f in inner:
        for v in f.verts:
            v.co.z -= 0.012
    ceramic = _material("PlateCeramic", (0.85, 0.83, 0.78), roughness=0.25)
    return _to_object(bm, name, [ceramic])


def add_library_lights() -> list[bpy.types.Object]:
    key = bpy.data.lights.new("LibKey", type="AREA")
    key.energy = 60.0
    key.size = 0.8
    key.color = (1.0, 0.85, 0.65)
    key_obj = bpy.data.objects.new("LibKey", key)
    key_obj.location = (0.8, 0.4, 1.6)
    key_obj.rotation_euler = (0.9, 0.0, 0.5)
    fill = bpy.data.lights.new("LibFill", type="AREA")
    fill.energy = 15.0
    fill.size = 1.5
    fill.color = (0.7, 0.8, 1.0)
    fill_obj = bpy.data.objects.new("LibFill", fill)
    fill_obj.location = (-1.0, 0.0, 1.2)
    fill_obj.rotation_euler = (1.1, 0.0, -0.6)
    for obj in (key_obj, fill_obj):
        bpy.context.scene.collection.objects.link(obj)
    return [key_obj, fill_obj]


def make_monkey(name: str, size: float = 0.16) -> bpy.types.Object:
    """Suzanne — the built-in irregular mesh; baked so she faces the viewer
    when shelved (front -Y); deliberate deviation from the front=+X asset
    convention, since on the bookshelf (yaw=0) a +X front points down the
    shelf row instead of out through the case's open side."""
    bm = bmesh.new()
    bmesh.ops.create_monkey(bm)
    bmesh.ops.scale(bm, vec=(size, size, size), verts=bm.verts)
    # Suzanne's raw mesh already faces -Y (nose toward -Y, back of head +Y);
    # no rotation needed to get front=-Y — see docstring above.
    stone = _material("SuzanneStone", (0.45, 0.42, 0.38), roughness=0.8)
    return _to_object(bm, name, [stone])
