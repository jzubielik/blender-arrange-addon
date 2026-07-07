"""Turn Placements into Geometry Nodes instances.

Pipeline: layout math (pure) → points mesh with a `yaw` FLOAT attribute →
one small GN group (Instance on Points, rotation from the attribute).
Deterministic and testable at every stage.

Gotcha handled: modifier instance values (`Socket_N`) initialise to 0 when
interface sockets are created after the modifier — the Source object socket
is set explicitly on the modifier.
"""

from __future__ import annotations

import bpy
from mathutils import Vector

from .layout import Placement, grid_placements, polyline_placements, radial_placements
from .params import CurveParams, GridParams, ParamsError, RadialParams

_SOURCE_SOCKET = "Source"


def bbox_corners_world(obj: bpy.types.Object) -> list[Vector]:
    return [obj.matrix_world @ Vector(c) for c in obj.bound_box]


def bbox_top_frame(obj: bpy.types.Object) -> tuple[Vector, float, float, float]:
    """World-space AABB summary: (center, width, depth, z_top)."""
    cs = bbox_corners_world(obj)
    xs, ys, zs = [c.x for c in cs], [c.y for c in cs], [c.z for c in cs]
    center = Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2))
    return center, max(xs) - min(xs), max(ys) - min(ys), max(zs)


def bbox_center(obj: bpy.types.Object) -> Vector:
    center, _w, _d, _zt = bbox_top_frame(obj)
    return center


def curve_polyline(obj: bpy.types.Object) -> list[tuple[float, float, float]]:
    """Ordered world-space polyline of an evaluated bevel-less CURVE object."""
    if obj.type != "CURVE":
        raise ParamsError(f"curve mode needs a CURVE target, got {obj.type} '{obj.name}'")
    dg = bpy.context.evaluated_depsgraph_get()
    mesh = obj.evaluated_get(dg).to_mesh()
    verts = [obj.matrix_world @ v.co for v in mesh.vertices]
    adj: dict[int, list[int]] = {}
    for e in mesh.edges:
        a, b = e.vertices
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    if not adj:
        raise ParamsError(f"curve '{obj.name}' produced no edges")
    start = next((i for i, ns in adj.items() if len(ns) == 1), min(adj))
    order, seen = [start], {start}
    while True:
        nxt = [n for n in adj[order[-1]] if n not in seen]
        if not nxt:
            break
        order.append(nxt[0])
        seen.add(nxt[0])
    obj.evaluated_get(dg).to_mesh_clear()
    return [tuple(verts[i]) for i in order]


def _fill_points_mesh(mesh: bpy.types.Mesh, placements: list[Placement]) -> None:
    """(Re)populate a points mesh with placement positions + a `yaw` attribute."""
    mesh.clear_geometry()
    mesh.from_pydata([p.position for p in placements], [], [])
    mesh.update()
    attr = mesh.attributes.get("yaw") or mesh.attributes.new("yaw", "FLOAT", "POINT")
    for i, p in enumerate(placements):
        attr.data[i].value = p.yaw


def placements_to_points(name: str, placements: list[Placement]) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    _fill_points_mesh(mesh, placements)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def build_instance_group() -> bpy.types.GeometryNodeTree:
    ng = bpy.data.node_groups.new("ArrangeInstancer", "GeometryNodeTree")
    ng.is_modifier = True
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket(_SOURCE_SOCKET, in_out="INPUT", socket_type="NodeSocketObject")

    nodes, links = ng.nodes, ng.links
    group_in = nodes.new("NodeGroupInput")
    group_in.location = (-600, 0)
    group_out = nodes.new("NodeGroupOutput")
    group_out.location = (300, 0)

    info = nodes.new("GeometryNodeObjectInfo")
    info.location = (-400, -200)
    links.new(group_in.outputs[_SOURCE_SOCKET], info.inputs["Object"])

    yaw = nodes.new("GeometryNodeInputNamedAttribute")
    yaw.location = (-400, 200)
    yaw.data_type = "FLOAT"
    yaw.inputs["Name"].default_value = "yaw"
    rot = nodes.new("ShaderNodeCombineXYZ")
    rot.location = (-200, 200)
    links.new(yaw.outputs["Attribute"], rot.inputs["Z"])

    inst = nodes.new("GeometryNodeInstanceOnPoints")
    inst.location = (0, 0)
    links.new(group_in.outputs["Geometry"], inst.inputs["Points"])
    links.new(info.outputs["Geometry"], inst.inputs["Instance"])
    links.new(rot.outputs["Vector"], inst.inputs["Rotation"])
    links.new(inst.outputs["Instances"], group_out.inputs["Geometry"])
    return ng


def arrange(
    source: bpy.types.Object,
    target: bpy.types.Object,
    mode: str,
    params: GridParams | CurveParams | RadialParams,
) -> bpy.types.Object:
    if mode == "grid":
        if not isinstance(params, GridParams):
            raise ParamsError(f"grid mode needs GridParams, got {type(params).__name__}")
        center, width, depth, z_top = bbox_top_frame(target)
        local = grid_placements(width, depth, 0.0, params)
        placements = [
            Placement(
                position=(center.x + p.position[0], center.y + p.position[1], z_top), yaw=p.yaw
            )
            for p in local
        ]
    elif mode == "curve":
        if not isinstance(params, CurveParams):
            raise ParamsError(f"curve mode needs CurveParams, got {type(params).__name__}")
        placements = polyline_placements(curve_polyline(target), params)
    elif mode == "radial":
        if not isinstance(params, RadialParams):
            raise ParamsError(f"radial mode needs RadialParams, got {type(params).__name__}")
        center = bbox_center(target)
        _c, _w, _d, z_top = bbox_top_frame(target)
        local = radial_placements(0.0, params)
        placements = [
            Placement(
                position=(center.x + p.position[0], center.y + p.position[1], z_top), yaw=p.yaw
            )
            for p in local
        ]
    else:
        raise ParamsError(f"unknown mode {mode!r} (grid|curve|radial)")

    # Idempotent: REUSE the prior result for this mode rather than deleting it.
    # The operator is REGISTER|UNDO, so an F9 redo re-runs execute(); a plain
    # create-every-time left Arrange_<mode>.NNN orphans (instances piled up: 24
    # where 16 was intended). We overwrite the existing object's mesh in place
    # instead of remove()+create — deleting ID-data the viewport/redo panel is
    # still holding crashed Blender in the GUI, and reuse sidesteps that entirely.
    name = f"Arrange_{mode}"
    points = bpy.data.objects.get(name)
    if points is not None and points.type == "MESH":
        _fill_points_mesh(points.data, placements)
        mod = points.modifiers.get("Instancer") or points.modifiers.new("Instancer", "NODES")
        if mod.node_group is None:
            mod.node_group = build_instance_group()
    else:
        points = placements_to_points(name, placements)
        mod = points.modifiers.new("Instancer", "NODES")
        mod.node_group = build_instance_group()

    ng = mod.node_group
    for item in ng.interface.items_tree:
        if item.item_type == "SOCKET" and item.in_out == "INPUT" and item.name == _SOURCE_SOCKET:
            mod[item.identifier] = source
    points.update_tag()
    return points


def count_instances() -> int:
    dg = bpy.context.evaluated_depsgraph_get()
    return sum(1 for inst in dg.object_instances if inst.is_instance)
