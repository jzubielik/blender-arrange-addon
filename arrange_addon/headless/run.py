"""Headless entrypoint — the pipeline side of the dual-use core.

    blender --background --factory-startup --python-exit-code 1 \
        --python arrange_addon/headless/run.py -- \
        --params examples/bar_default.json --render out/bar.png [--blend out/bar.blend] [--gpu]

Exit codes: 0 ok, 1 unexpected error (via --python-exit-code), 2 bad params.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def _parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="arrange-headless")
    parser.add_argument("--params", required=True, help="JSON parameter file")
    parser.add_argument("--render", help="render the scene to this PNG path")
    parser.add_argument("--blend", help="save the built scene to this .blend path")
    parser.add_argument("--gpu", action="store_true", help="render on GPU (oneAPI)")
    return parser.parse_args(argv)


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    args = _parse(argv)

    import bpy

    from arrange_addon.core.params import BarParams, ParamsError
    from arrange_addon.core.scene import build_bar_scene, configure_render, render_to

    try:
        params = BarParams.from_json(Path(args.params))
    except (ParamsError, FileNotFoundError) as exc:
        print(f"[arrange] invalid params: {exc}", file=sys.stderr)
        sys.exit(2)

    build_bar_scene(params)
    configure_render(bpy.context.scene, params.render, gpu=args.gpu)
    if args.blend:
        Path(args.blend).parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(Path(args.blend).resolve()))
        print(f"[arrange] saved blend: {args.blend}")
    if args.render:
        out = render_to(Path(args.render))
        print(f"[arrange] rendered: {out}")


if __name__ == "__main__":
    main()
