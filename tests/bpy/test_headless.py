"""Run inside Blender: make bpy-one FILE=tests/bpy/test_headless.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import bpy  # noqa: E402
import math  # noqa: E402

from arrange_addon.core.instancing import count_instances  # noqa: E402
from arrange_addon.core.params import BarParams  # noqa: E402
from arrange_addon.core.scene import build_bar_scene, configure_render, render_to  # noqa: E402


def main():
    params = BarParams.from_json(Path("examples/ci_smoke.json"))
    build_bar_scene(params)

    names = {o.name for o in bpy.context.scene.objects}
    for expected in ("Arrange_curve", "Arrange_grid", "Arrange_radial"):
        assert any(n.startswith(expected) for n in names), f"missing {expected} in {names}"
    assert count_instances() >= 3 + 6 + 5
    cam = bpy.context.scene.camera
    assert cam is not None and cam.data.dof.use_dof, "camera with DOF required"

    configure_render(bpy.context.scene, params.render, gpu=False)
    assert bpy.context.scene.render.resolution_x == 320
    # Blender stores floats as 32-bit; use tolerance for comparison
    assert math.isclose(
        bpy.context.scene.view_settings.exposure, params.render.exposure, rel_tol=1e-6
    )
    out = render_to(Path("out/test_smoke.png"))
    assert out.exists() and out.stat().st_size > 1000
    print("OK headless")


main()
