"""Pure-Python tests for the parameter model — no bpy required."""

import json

import pytest

from arrange_addon.core.params import (
    BarParams,
    CurveParams,
    GridParams,
    LibraryParams,
    ParamsError,
    RadialParams,
    StackParams,
    StackPlatesParams,
    ShelfParams,
)


def test_defaults_are_valid():
    p = BarParams()
    p.validate()
    assert p.stools.count >= 1 and p.glasses.rows >= 1 and p.bottles.count >= 1


def test_json_roundtrip(tmp_path):
    p = BarParams()
    path = tmp_path / "p.json"
    path.write_text(json.dumps(p.to_dict()))
    assert BarParams.from_json(path) == p


def test_partial_dict_keeps_per_field_defaults():
    # glasses defaults differ from bare GridParams defaults — replace-merge must keep them
    p = BarParams.from_dict({"glasses": {"rows": 3}})
    assert p.glasses.rows == 3
    assert p.glasses.cols == BarParams().glasses.cols
    assert p.glasses.margin == BarParams().glasses.margin


def test_unknown_key_raises_with_key_name():
    with pytest.raises(ParamsError, match="rowz"):
        BarParams.from_dict({"glasses": {"rowz": 3}})


def test_unknown_top_level_key_raises():
    with pytest.raises(ParamsError, match="stoolz"):
        BarParams.from_dict({"stoolz": {}})


def test_malformed_json_raises_params_error(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{not json")
    with pytest.raises(ParamsError, match="not valid JSON"):
        BarParams.from_json(path)


def test_grid_validation():
    with pytest.raises(ParamsError, match="grid.rows"):
        GridParams(rows=0).validate("grid")
    with pytest.raises(ParamsError, match="grid.jitter"):
        GridParams(jitter=-0.1).validate("grid")


def test_curve_validation():
    with pytest.raises(ParamsError, match="stools.count"):
        CurveParams(count=0).validate("stools")
    with pytest.raises(ParamsError, match="stools.spacing"):
        CurveParams(spacing=-1.0).validate("stools")


def test_radial_validation():
    with pytest.raises(ParamsError, match="bottles.radius"):
        RadialParams(radius=0.0).validate("bottles")


def test_stack_params_defaults_valid():
    p = StackParams()
    p.validate("stack")
    assert (p.count, p.foot_samples, p.max_support_tilt) == (5, 3, 15.0)
    assert p.center_x is None and p.center_y is None


def test_stack_params_rejects_bad_values():
    for bad in (
        StackParams(count=0),
        StackParams(jitter=-0.1),
        StackParams(foot_samples=1),
        StackParams(max_support_tilt=0.0),
        StackParams(max_support_tilt=90.0),
    ):
        with pytest.raises(ParamsError):
            bad.validate("stack")


def test_shelf_params_defaults_valid():
    p = ShelfParams()
    p.validate("shelf")
    assert (p.gap, p.lean_angle, p.lean, p.lean_every) == (0.002, 12.0, "last", 4)


def test_shelf_params_rejects_bad_values():
    for bad in (
        ShelfParams(gap=-0.01),
        ShelfParams(lean_angle=-1.0),
        ShelfParams(lean_angle=90.0),
        ShelfParams(lean="sometimes"),
        ShelfParams(lean_every=1),
        ShelfParams(contact_samples=1),
    ):
        with pytest.raises(ParamsError):
            bad.validate("shelf")


def test_library_params_partial_merge_and_unknown_keys():
    p = LibraryParams.from_dict({"books": 8, "shelf": {"lean": "none"}})
    assert p.books == 8 and p.shelf.lean == "none"
    assert p.shelf.gap == LibraryParams().shelf.gap  # untouched default survives
    with pytest.raises(ParamsError):
        LibraryParams.from_dict({"bookz": 1})
    with pytest.raises(ParamsError):
        LibraryParams.from_dict({"shelf": {"lean": "sometimes"}})


def test_stack_plates_params_defaults():
    p = StackPlatesParams.from_dict({})
    assert p.plates.count >= 1
    with pytest.raises(ParamsError):
        StackPlatesParams.from_dict({"plates": {"count": 0}})
