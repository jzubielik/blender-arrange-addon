# Blender Arrange Demo

A Blender 5.1 add-on that places one object onto another in three modes — grid on top, along a curve, or radially — driven by a pure-Python dual-use core that works identically in the UI panel and from the headless CLI.

## Renders

Three preset scenes rendered at 256 samples with AgX tone-mapping:

| `bar_default` | `bar_cozy` | `bar_party` |
|---|---|---|
| ![bar_default](renders/bar_default.png) | ![bar_cozy](renders/bar_cozy.png) | ![bar_party](renders/bar_party.png) |
| 5 stools · 2×6 glasses · 7 bottles | 3 stools · 1×5 glasses · 5 bottles · f/1.8 DOF | 7 stools · 3×8 glasses · 10 bottles |

## Stack & Shelf

Two ray-cast-driven modes: **Stack** drops elements onto whatever is below
(resting height from BVH ray casts, sloped supports rejected by a fitted
support plane), **Shelf** packs elements side by side with true contact and a
parametric lean — the contact point comes from lateral casts, so books can
lean on a Suzanne bookend as easily as on each other. All spatial relations
go through one injected `SupportQuery` interface: the same algorithms run
against Blender's BVH in production and an analytic box world in pytest.

| `library_default` | `library_seed` | `stack_plates` |
|---|---|---|
| ![library_default](renders/library_default.png) | ![library_seed](renders/library_seed.png) | ![stack_plates](renders/stack_plates.png) |

```bash
blender --background --factory-startup --python-exit-code 1 \
  --python arrange_addon/headless/run.py -- \
  --params examples/library_default.json --render out/library.png --gpu
```

## UI Panel

![Arrange panel with 3×4 cone grid](renders/ui_panel.png)

*View3D → N → Arrange tab. Three modes, F9 redo panel for live tweaking.
A second "Stack / Shelf" section runs the ray-cast placement modes over a
multi-selection (sources) plus one active object (target).*

## Install

```bash
make zip   # → dist/arrange_addon.zip
```

Then in Blender: Edit ▸ Preferences ▸ Add-ons ▸ Install…, select `dist/arrange_addon.zip`, enable "Arrange Demo", then select a source + target object (target must be active) and use the N-panel ▸ Arrange tab.

## Architecture

```
arrange_addon/
  core/
    params.py       # Pure-Python dataclasses — no bpy, fully pytest-testable
    layout.py       # Placement math: grid / polyline / radial (pure)
    instancing.py   # Geometry Nodes instancer built in code
    support.py      # SupportQuery interface + BoxWorld pytest stub (pure)
    placing.py      # Stack & shelf algorithms over an injected SupportQuery
    assets.py       # Procedural bar/library props (bmesh) + lights
    scene.py        # Bar & library hero scene assembly
  bpy_support.py    # BVH adapter for SupportQuery + stack/shelf entrypoints
  ui/
    panel.py        # N-sidebar panel (bl_category = "Arrange")
    operators.py    # ARRANGE_OT_place / ARRANGE_OT_stack — wraps core, F9 redo
    registration.py # register() / unregister()
  headless/
    run.py          # CLI entrypoint (blender --background --python run.py)
examples/
  bar_default.json     # Default preset (5 stools, 2×6 glasses, 7 bottles)
  bar_cozy.json        # Intimate setting (3 stools, soft DOF)
  bar_party.json       # Busy bar (7 stools, 3×8 glasses grid)
  library_default.json # 20 books packed onto a two-level shelf, Suzanne bookend
  stack_plates.json    # 6 plates stacked on the bar counter (ray-cast Stack mode)
```

## How it works

1. **Params** (`core/params.py`) — frozen dataclasses with `from_dict` / `from_json`. Partial JSON merges over per-field defaults via `dataclasses.replace`. Unknown keys are rejected.

2. **Layout math** (`core/layout.py`) — pure functions returning `list[Placement]`. No Blender dependency; tested with plain pytest.

3. **GN instancer** (`core/instancing.py`) — builds a Geometry Nodes group in code, creates a points mesh with a `yaw` FLOAT attribute, attaches it via `Instance on Points`. One modifier, zero external assets.

4. **Operator** (`ui/operators.py`) — poll requires exactly two selected objects with one active. Calls `arrange()`, reports instance count, registers with `REGISTER + UNDO` for F9 redo.

5. **Headless** (`headless/run.py`) — same `arrange()` + `scene.py` pipeline, no GUI needed.

## CLI

```bash
blender --background --factory-startup --python-exit-code 1 \
  --python arrange_addon/headless/run.py -- \
  --params examples/bar_cozy.json --render out/bar_cozy.png --gpu
```

Exit codes: `0` ok · `1` unexpected error · `2` bad params.

`--gpu` targets Cycles' oneAPI backend (Intel GPUs) and falls back to CPU with a warning
on other hardware — adjust `configure_render()` for CUDA/OptiX/HIP. Add
`--blend out/scene.blend` to save the generated scene for inspection in the Blender UI.

## Make targets

```bash
make docker-build   # build the pinned Docker image
make format         # ruff format (lint + fix)
make lint           # ruff format --check + ruff check
make test           # pytest (pure-Python tests, no bpy)
make bpy-one        # blender --background --python FILE=…
make bpy-test       # blender --background tests in Docker
make render         # render PARAMS=… OUT=…
make smoke          # ci_smoke.json quick render
make ci             # docker-build lint test bpy-test smoke
make zip            # bundle add-on → dist/arrange_addon.zip
make ui-shot        # host Blender + xvfb → renders/ui_panel.png
```

## Running tests locally

```bash
make ci             # full suite identical to CI
```

All checks run inside the pinned Docker image (`blender-arrange-addon`) so the local result matches Gitea Actions exactly.
