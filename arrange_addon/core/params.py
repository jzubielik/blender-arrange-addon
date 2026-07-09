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
class StackParams:
    count: int = 5
    jitter: float = 0.0  # m, max random XY offset per element (seeded)
    foot_samples: int = 3  # N×N footprint sampling for drop casts
    max_support_tilt: float = 15.0  # deg, fitted support-plane tilt above which we skip
    center_x: float | None = None  # m, stack centre; None = target bbox centre
    center_y: float | None = None
    seed: int = 0

    def validate(self, name: str) -> None:
        if self.count < 1:
            raise ParamsError(f"{name}.count must be >= 1, got {self.count}")
        if self.jitter < 0:
            raise ParamsError(f"{name}.jitter must be >= 0, got {self.jitter}")
        if self.foot_samples < 2:
            raise ParamsError(f"{name}.foot_samples must be >= 2, got {self.foot_samples}")
        if not 0 < self.max_support_tilt < 90:
            raise ParamsError(
                f"{name}.max_support_tilt must be in (0, 90), got {self.max_support_tilt}"
            )


@dataclass(frozen=True)
class ShelfParams:
    gap: float = 0.002  # m between neighbours; 0 = touching
    lean_angle: float = 12.0  # deg
    lean: str = "last"  # none | last | every_n
    lean_every: int = 4
    contact_samples: int = 4  # N×N face sampling (corners added) for contact casts
    seed: int = 0

    def validate(self, name: str) -> None:
        if self.gap < 0:
            raise ParamsError(f"{name}.gap must be >= 0, got {self.gap}")
        if not 0 <= self.lean_angle < 90:
            raise ParamsError(f"{name}.lean_angle must be in [0, 90), got {self.lean_angle}")
        if self.lean not in ("none", "last", "every_n"):
            raise ParamsError(f"{name}.lean must be none|last|every_n, got {self.lean!r}")
        if self.lean_every < 2:
            raise ParamsError(f"{name}.lean_every must be >= 2, got {self.lean_every}")
        if self.contact_samples < 2:
            raise ParamsError(f"{name}.contact_samples must be >= 2, got {self.contact_samples}")


@dataclass(frozen=True)
class RenderParams:
    resolution_x: int = 1920
    resolution_y: int = 1080
    samples: int = 256
    exposure: float = -0.2  # AgX view-transform exposure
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
        return _merge_from_dict(cls, data)

    @classmethod
    def from_json(cls, path: Path) -> "BarParams":
        return _load_json(cls, path)


@dataclass(frozen=True)
class LibraryParams:
    books: int = 20
    book_seed: int = 3
    shelf: ShelfParams = field(
        default_factory=lambda: ShelfParams(lean="every_n", lean_every=5, gap=0.001, seed=2)
    )
    render: RenderParams = field(default_factory=RenderParams)

    def validate(self) -> None:
        if self.books < 1:
            raise ParamsError(f"books must be >= 1, got {self.books}")
        self.shelf.validate("shelf")
        self.render.validate()

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "LibraryParams":
        return _merge_from_dict(cls, data)

    @classmethod
    def from_json(cls, path: Path) -> "LibraryParams":
        return _load_json(cls, path)


@dataclass(frozen=True)
class StackPlatesParams:
    plates: StackParams = field(
        default_factory=lambda: StackParams(
            count=6, jitter=0.004, foot_samples=5, seed=4, center_x=0.55, center_y=0.15
        )
    )
    render: RenderParams = field(default_factory=RenderParams)

    def validate(self) -> None:
        self.plates.validate("plates")
        self.render.validate()

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "StackPlatesParams":
        return _merge_from_dict(cls, data)

    @classmethod
    def from_json(cls, path: Path) -> "StackPlatesParams":
        return _load_json(cls, path)


def _reject_unknown(data: dict, known: set[str], where: str) -> None:
    unknown = sorted(set(data) - known)
    if unknown:
        raise ParamsError(f"unknown key(s) {unknown} in '{where}' (known: {sorted(known)})")


def _merge_from_dict(cls, data: dict):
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


def _load_json(cls, path: Path):
    try:
        data = json.loads(Path(path).read_text())
    except json.JSONDecodeError as exc:
        raise ParamsError(f"{path} is not valid JSON: {exc}") from exc
    return _merge_from_dict(cls, data)
