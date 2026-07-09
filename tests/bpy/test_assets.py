"""Run inside Blender: make bpy-one FILE=tests/bpy/test_assets.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import bpy  # noqa: E402

from arrange_addon.core.assets import (  # noqa: E402
    add_bar_lights,
    make_book,
    make_bookshelf,
    make_bottle,
    make_counter,
    make_glass,
    make_monkey,
    make_plate,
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

    # --- stack/shelf assets ---
    b1, b2 = make_book("BookA", seed=1), make_book("BookB", seed=2)
    for b in (b1, b2):
        assert b.type == "MESH" and len(b.data.polygons) > 0
        assert len(b.data.materials) == 2, "book needs cover + pages"
        assert _zmin(b) > -0.001, f"book base at Z=0, got {_zmin(b)}"
    d1 = tuple(round(v, 5) for v in b1.dimensions)
    d2 = tuple(round(v, 5) for v in b2.dimensions)
    assert d1 != d2, "different seeds must give different book dimensions"

    parts, boards = make_bookshelf("Case", width=0.9, levels=2, location=(0.0, 0.0, 0.0))
    bpy.context.view_layer.update()
    assert len(boards) == 2 and all(b in parts for b in boards)
    for board in boards:
        assert board.type == "MESH" and abs(board.dimensions.x - 0.9) < 1e-5

    def _ztop(obj):
        return max((obj.matrix_world @ v.co).z for v in obj.data.vertices)

    case_zmin = min(_zmin(p) for p in parts)
    assert abs(case_zmin) < 1e-4, f"case must stand on the floor, min-Z={case_zmin}"
    assert abs(_ztop(boards[0]) - 0.05) < 1e-4, f"plinth top, got {_ztop(boards[0])}"
    assert abs(_ztop(boards[1]) - 0.36) < 1e-4, f"level-1 top, got {_ztop(boards[1])}"

    plate = make_plate("PlateA")
    assert plate.type == "MESH" and _zmin(plate) > -0.001
    assert plate.dimensions.z < plate.dimensions.x, "plate must be flat"

    monkey = make_monkey("Suzy", size=0.16)
    assert monkey.type == "MESH" and len(monkey.data.polygons) > 100
    assert _zmin(monkey) > -0.001, "suzanne base at Z=0"

    print("OK assets")


main()
