"""Parameter model — one source of truth for defaults and validation.

Pure Python (no bpy). Partial dicts merge over the per-field default
INSTANCES via dataclasses.replace, so e.g. BarParams' glasses keep their
bar-specific defaults when JSON overrides a single field.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path


class ParamsError(ValueError):
    """A parameter file or value is invalid (message is user-readable)."""


@dataclass(frozen=True)
class GridParams:
    rows: int = 2
    cols: int = 4
    margin: float = 0.05  # m, inset from the target's top-plane edges
    jitter: float = 0.0  # m, max random XY offset per instance (seeded)
    seed: int = 7

    def validate(self, name: str) -> None:
        if self.rows < 1:
            raise ParamsError(f"{name}.rows must be >= 1, got {self.rows}")
        if self.cols < 1:
            raise ParamsError(f"{name}.cols must be >= 1, got {self.cols}")
        if self.margin < 0:
            raise ParamsError(f"{name}.margin must be >= 0, got {self.margin}")
        if self.jitter < 0:
            raise ParamsError(f"{name}.jitter must be >= 0, got {self.jitter}")


@dataclass(frozen=True)
class CurveParams:
    count: int = 5
    spacing: float | None = None  # m; when set, count is derived from curve length
    align_tangent: bool = True  # yaw follows the curve direction
    offset: float = 0.0  # m, lateral offset (left of travel direction)

    def validate(self, name: str) -> None:
        if self.count < 1:
            raise ParamsError(f"{name}.count must be >= 1, got {self.count}")
        if self.spacing is not None and self.spacing <= 0:
            raise ParamsError(f"{name}.spacing must be > 0, got {self.spacing}")


@dataclass(frozen=True)
class RadialParams:
    count: int = 7
    radius: float = 0.28
    start_angle_deg: float = 0.0
    face_center: bool = True

    def validate(self, name: str) -> None:
        if self.count < 1:
            raise ParamsError(f"{name}.count must be >= 1, got {self.count}")
        if self.radius <= 0:
            raise ParamsError(f"{name}.radius must be > 0, got {self.radius}")


@dataclass(frozen=True)
class RenderParams:
    resolution_x: int = 1920
    resolution_y: int = 1080
    samples: int = 256
    exposure: float = -0.4  # AgX view-transform exposure
    fstop: float = 2.8  # camera DOF aperture

    def validate(self) -> None:
        if self.resolution_x < 16 or self.resolution_y < 16:
            raise ParamsError("render.resolution_x/y must be >= 16")
        if self.samples < 1:
            raise ParamsError(f"render.samples must be >= 1, got {self.samples}")
        if self.fstop <= 0:
            raise ParamsError(f"render.fstop must be > 0, got {self.fstop}")


@dataclass(frozen=True)
class BarParams:
    stools: CurveParams = field(default_factory=lambda: CurveParams(count=5, offset=0.0))
    glasses: GridParams = field(
        default_factory=lambda: GridParams(rows=2, cols=6, margin=0.06, jitter=0.008, seed=11)
    )
    bottles: RadialParams = field(default_factory=lambda: RadialParams(count=7, radius=0.24))
    render: RenderParams = field(default_factory=RenderParams)

    def validate(self) -> None:
        self.stools.validate("stools")
        self.glasses.validate("glasses")
        self.bottles.validate("bottles")
        self.render.validate()

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "BarParams":
        base = cls()
        _reject_unknown(data, {f.name for f in fields(cls)}, "params")
        kwargs: dict = {}
        for key, value in data.items():
            default_inst = getattr(base, key)
            if hasattr(default_inst, "__dataclass_fields__"):
                _reject_unknown(value, set(default_inst.__dataclass_fields__), key)
                kwargs[key] = replace(default_inst, **value)
            else:
                kwargs[key] = value
        params = replace(base, **kwargs)
        params.validate()
        return params

    @classmethod
    def from_json(cls, path: Path) -> "BarParams":
        try:
            data = json.loads(Path(path).read_text())
        except json.JSONDecodeError as exc:
            raise ParamsError(f"{path} is not valid JSON: {exc}") from exc
        return cls.from_dict(data)


def _reject_unknown(data: dict, known: set[str], where: str) -> None:
    unknown = sorted(set(data) - known)
    if unknown:
        raise ParamsError(f"unknown key(s) {unknown} in '{where}' (known: {sorted(known)})")
