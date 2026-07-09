"""Run inside Blender: make bpy-one FILE=tests/bpy/test_headless_library.py"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import bpy  # noqa: E402

from arrange_addon.core.params import LibraryParams, StackPlatesParams  # noqa: E402
from arrange_addon.core.scene import (  # noqa: E402
    build_library_scene,
    build_stack_plates_scene,
)


def main():
    # LibraryParams.from_json would reject the top-level "scene" key —
    # stripping it is run.py's job, so mimic that here.
    import json

    raw = json.loads((ROOT / "examples" / "library_smoke.json").read_text())
    raw.pop("scene")
    params = LibraryParams.from_dict(raw)
    res = build_library_scene(params)
    assert len(res.placed) >= params.books // 2, (len(res.placed), res.skipped)
    shelved = [o for o in bpy.data.objects if o.name.startswith("Arrange_shelf_")]
    assert len(shelved) == len(res.placed)
    assert bpy.context.scene.camera is not None

    res2 = build_stack_plates_scene(StackPlatesParams())
    assert len(res2.placed) >= 3, (len(res2.placed), res2.skipped)
    zs = [pl.position[2] for _i, pl in res2.placed]
    assert zs == sorted(zs), zs  # plates climb
    print("OK headless library")


main()
