"""Run inside Blender: make bpy-one FILE=tests/bpy/test_stack_addon.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import bpy  # noqa: E402

import arrange_addon  # noqa: E402


def _select(objs, active):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active


def _box_source(name, w, d, h, location):
    """Book/crate-like source: origin at bottom-center, base at Z=0.

    item_of/add_item/overlaps all assume this convention (see
    core/support.py); a plain primitive_cube_add is center-origin, which
    sinks half the mesh below the surface it's placed on.
    """
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0))
    obj = bpy.context.active_object
    obj.name = name
    for v in obj.data.vertices:
        v.co.x *= w
        v.co.y *= d
        v.co.z = v.co.z * h + h / 2
    obj.location = location
    return obj


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    arrange_addon.register()
    try:
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 0.5))
        counter = bpy.context.active_object
        crate = _box_source("Crate", 0.1, 0.1, 0.1, (5.0, 5.0, 0.0))

        # STACK: 4 crates on the counter
        _select([counter, crate], active=counter)
        result = bpy.ops.arrange.stack(mode="STACK", count=4, seed=1)
        assert result == {"FINISHED"}, result
        made = [o for o in bpy.data.objects if o.name.startswith("Arrange_stack")]
        assert len(made) == 4, [o.name for o in made]
        zs = sorted(o.location.z for o in made)
        assert all(zs[i] < zs[i + 1] for i in range(3)), zs

        # F9-style rerun with fewer items must trim, not accumulate
        result = bpy.ops.arrange.stack(mode="STACK", count=2, seed=1)
        made = [o for o in bpy.data.objects if o.name.startswith("Arrange_stack")]
        assert result == {"FINISHED"} and len(made) == 2

        # SHELF: two books on a board
        board = _box_source("Board", 0.6, 0.2, 0.02, (0.0, 3.0, 0.0))
        book = _box_source("Book", 0.04, 0.14, 0.2, (6.0, 6.0, 0.0))
        _select([board, crate, book], active=board)
        result = bpy.ops.arrange.stack(mode="SHELF", seed=2)
        assert result == {"FINISHED"}, result
        shelved = [o for o in bpy.data.objects if o.name.startswith("Arrange_shelf")]
        assert len(shelved) == 2, [o.name for o in shelved]

        # poll: one selected object is not enough
        _select([counter], active=counter)
        assert not bpy.ops.arrange.stack.poll(), "poll must require >= 2 selected"
    finally:
        arrange_addon.unregister()
    print("OK stack addon")


main()
