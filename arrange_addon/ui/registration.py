"""register()/unregister() for all UI classes (called by the package root)."""

from __future__ import annotations

import bpy

from .operators import ARRANGE_OT_place, ARRANGE_OT_stack
from .panel import ARRANGE_PT_panel

_CLASSES = (ARRANGE_OT_place, ARRANGE_OT_stack, ARRANGE_PT_panel)


def register() -> None:
    for cls in _CLASSES:
        bpy.utils.register_class(cls)


def unregister() -> None:
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
