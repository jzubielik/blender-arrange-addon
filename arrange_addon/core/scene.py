"""Bar hero scene: three deterministic arrangements composed in one interior."""

from __future__ import annotations

from pathlib import Path

import bpy
from mathutils import Vector

from ..bpy_support import run_shelf, run_stack
from .assets import (
    add_bar_lights,
    add_library_lights,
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
from .instancing import arrange
from .params import BarParams, LibraryParams, RenderParams, StackPlatesParams
from .placing import PlacementResult

_SHELF_LOC = (0.0, 1.8, 1.5)
_TRAY_LOC = (1.1, 0.15, 1.14)  # on the counter top

#: make_room's floor slab is min-Z-shifted to 0 by _to_object, so its TOP
#: surface sits at world z=0.05 (the slab is 0.05 m thick). Anything placed
#: "on the floor" must be lifted to this height, not to z=0.
_FLOOR_TOP = 0.05


def build_bar_scene(params: BarParams) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    make_room()
    counter, guide = make_counter("Bar")
    counter.location.y = 0.35
    guide.location.y = 0.35
    shelf = make_shelf("Shelf", location=_SHELF_LOC)
    tray = make_tray("Tray", location=_TRAY_LOC)

    stool = make_stool("Stool")
    glass = make_glass("Glass")
    bottle = make_bottle("Bottle")
    # source prototypes live off-camera; instances render regardless
    for i, proto in enumerate((stool, glass, bottle)):
        bpy.context.scene.collection.objects.link(proto)
        proto.location = (10.0 + i, 10.0, 0.0)

    arrange(stool, guide, "curve", params.stools)
    arrange(glass, shelf, "grid", params.glasses)
    arrange(bottle, tray, "radial", params.bottles)

    add_bar_lights()
    _setup_camera(params.render)
    _setup_world()


def _setup_camera(render: RenderParams) -> None:
    cam = bpy.data.cameras.new("Camera")
    cam.lens = 35.0
    cam.dof.use_dof = True
    cam.dof.aperture_fstop = render.fstop
    obj = bpy.data.objects.new("Camera", cam)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.scene.camera = obj
    obj.location = (-2.0, -2.7, 1.4)
    look_at = Vector((1.1, 0.5, 1.0))
    obj.rotation_euler = (look_at - obj.location).to_track_quat("-Z", "Y").to_euler()
    cam.dof.focus_distance = (look_at - obj.location).length


def build_library_scene(params: LibraryParams) -> PlacementResult:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    make_room()
    _parts, boards = make_bookshelf("Case", width=1.0, levels=2, location=(0.0, 1.6, _FLOOR_TOP))

    books = [make_book(f"Book.{i:02d}", seed=params.book_seed + i) for i in range(params.books)]
    suzanne = make_monkey("Suzanne", size=0.14)
    protos = books + [suzanne]
    for i, proto in enumerate(protos):
        bpy.context.scene.collection.objects.link(proto)
        proto.location = (10.0 + 0.2 * i, 10.0, 0.0)

    half = len(books) // 2
    level0 = books[:half] + [suzanne]  # Suzanne shelved among the books
    level1 = books[half:]
    placed: list = []
    skipped: list = []
    for lvl, (board, sources) in enumerate(zip(boards, (level0, level1))):
        res = run_shelf(sources, board, params.shelf, prefix=f"Arrange_shelf_L{lvl}")
        placed.extend(res.placed)
        skipped.extend(res.skipped)

    add_library_lights()
    _setup_library_camera(params.render)
    _setup_world()
    return PlacementResult(placed, skipped)


def _setup_library_camera(render: RenderParams) -> None:
    cam = bpy.data.cameras.new("Camera")
    cam.lens = 35.0
    cam.dof.use_dof = True
    cam.dof.aperture_fstop = render.fstop
    obj = bpy.data.objects.new("Camera", cam)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.scene.camera = obj
    obj.location = (1.4, -0.4, 0.55)
    look_at = Vector((0.0, 1.6, 0.35))
    obj.rotation_euler = (look_at - obj.location).to_track_quat("-Z", "Y").to_euler()
    cam.dof.focus_distance = (look_at - obj.location).length


def build_stack_plates_scene(params: StackPlatesParams) -> PlacementResult:
    build_bar_scene(BarParams())
    plate = make_plate("Plate")
    bpy.context.scene.collection.objects.link(plate)
    plate.location = (10.0, 12.0, 0.0)
    counter = bpy.data.objects["Bar"]
    return run_stack([plate], counter, params.plates)


def _setup_world() -> None:
    world = bpy.data.worlds.new("BarWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.02, 0.015, 0.01, 1.0)  # near-black warm
    bg.inputs["Strength"].default_value = 1.0
    bpy.context.scene.world = world


def configure_render(scene: bpy.types.Scene, render: RenderParams, gpu: bool = False) -> None:
    scene.render.engine = "CYCLES"
    scene.cycles.samples = render.samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x = render.resolution_x
    scene.render.resolution_y = render.resolution_y
    scene.view_settings.exposure = render.exposure  # AgX default transform
    scene.cycles.device = "CPU"
    if gpu:
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            prefs.compute_device_type = "ONEAPI"
            prefs.get_devices()
            for device in prefs.devices:
                device.use = True
            scene.cycles.device = "GPU"
        except Exception as exc:  # GPU is best-effort
            print(f"[arrange] GPU unavailable ({exc}); falling back to CPU")


def render_to(path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.scene.render.filepath = str(path)
    bpy.context.scene.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)
    return path
