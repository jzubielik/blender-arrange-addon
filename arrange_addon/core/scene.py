"""Bar hero scene: three deterministic arrangements composed in one interior."""

from __future__ import annotations

from pathlib import Path

import bpy
from mathutils import Vector

from .assets import (
    add_bar_lights,
    make_bottle,
    make_counter,
    make_glass,
    make_room,
    make_shelf,
    make_stool,
    make_tray,
)
from .instancing import arrange
from .params import BarParams, RenderParams

_SHELF_LOC = (0.0, 1.8, 1.5)
_TRAY_LOC = (1.1, 0.15, 1.14)  # on the counter top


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
    obj.location = (-2.6, -2.9, 1.35)
    look_at = Vector((0.4, 0.4, 1.0))
    obj.rotation_euler = (look_at - obj.location).to_track_quat("-Z", "Y").to_euler()
    cam.dof.focus_distance = (look_at - obj.location).length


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
