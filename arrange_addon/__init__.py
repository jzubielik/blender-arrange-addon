"""Arrange Demo — deterministic placement add-on with a dual-use core.

The same `core/` functions drive the interactive operator and the headless
CLI (`headless/run.py`). `bpy` is imported lazily so `core.params` and
`core.layout` stay importable (and pytest-testable) outside Blender.
"""

from __future__ import annotations

bl_info = {
    "name": "Arrange Demo",
    "author": "jz",
    "version": (1, 0, 0),
    "blender": (5, 1, 0),
    "location": "View3D ▸ Sidebar (N) ▸ Arrange",
    "description": "Place one object on another: grid on top, along a curve, or radially.",
    "category": "Object",
}


def register() -> None:
    from .ui import registration

    registration.register()


def unregister() -> None:
    from .ui import registration

    registration.unregister()
