"""Placement math — pure Python, the pytest heart of the demo."""

import math

import pytest

from arrange_addon.core.layout import (
    Placement,
    grid_placements,
    polyline_placements,
    radial_placements,
)
from arrange_addon.core.params import CurveParams, GridParams, ParamsError, RadialParams


def test_grid_single_cell_is_centered():
    [p] = grid_placements(2.0, 1.0, 0.9, GridParams(rows=1, cols=1))
    assert p.position == (0.0, 0.0, 0.9) and p.yaw == 0.0


def test_grid_2x2_no_margin_hits_corners():
    ps = grid_placements(2.0, 2.0, 0.0, GridParams(rows=2, cols=2, margin=0.0))
    got = sorted((round(p.position[0], 6), round(p.position[1], 6)) for p in ps)
    assert got == [(-1.0, -1.0), (-1.0, 1.0), (1.0, -1.0), (1.0, 1.0)]


def test_grid_count_and_z():
    ps = grid_placements(3.0, 1.5, 1.1, GridParams(rows=3, cols=5, margin=0.1))
    assert len(ps) == 15 and all(p.position[2] == 1.1 for p in ps)


def test_grid_jitter_is_seeded_and_bounded():
    p = GridParams(rows=2, cols=2, margin=0.0, jitter=0.05, seed=3)
    a = grid_placements(2.0, 2.0, 0.0, p)
    b = grid_placements(2.0, 2.0, 0.0, p)
    clean = grid_placements(2.0, 2.0, 0.0, GridParams(rows=2, cols=2, margin=0.0))
    assert a == b, "same seed must reproduce"
    for pj, pc in zip(a, clean):
        assert abs(pj.position[0] - pc.position[0]) <= 0.05 + 1e-9
        assert abs(pj.position[1] - pc.position[1]) <= 0.05 + 1e-9


def test_grid_margin_too_large_raises():
    with pytest.raises(ParamsError, match="margin"):
        grid_placements(1.0, 1.0, 0.0, GridParams(rows=2, cols=2, margin=0.6))


def test_polyline_straight_centered_spacing():
    line = [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0)]
    ps = polyline_placements(line, CurveParams(count=4))
    xs = [round(p.position[0], 6) for p in ps]
    assert xs == [1.25, 3.75, 6.25, 8.75]
    assert all(p.yaw == 0.0 for p in ps)  # tangent = +X


def test_polyline_spacing_overrides_count():
    line = [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0)]
    ps = polyline_placements(line, CurveParams(count=1, spacing=2.5))
    assert len(ps) == 4


def test_polyline_lateral_offset_is_left_of_travel():
    line = [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0)]
    [p] = polyline_placements(line, CurveParams(count=1, offset=1.0))
    assert round(p.position[1], 6) == 1.0  # +X travel → left = +Y


def test_polyline_yaw_follows_tangent():
    line = [(0.0, 0.0, 0.0), (0.0, 5.0, 0.0)]  # travel +Y
    [p] = polyline_placements(line, CurveParams(count=1))
    assert math.isclose(p.yaw, math.pi / 2)


def test_radial_positions_and_facing():
    ps = radial_placements(0.7, RadialParams(count=4, radius=2.0, start_angle_deg=0.0))
    assert [tuple(round(c, 6) for c in p.position) for p in ps] == [
        (2.0, 0.0, 0.7),
        (0.0, 2.0, 0.7),
        (-2.0, 0.0, 0.7),
        (0.0, -2.0, 0.7),
    ]
    assert math.isclose(ps[0].yaw, math.pi)  # +X asset front turned toward center


def test_radial_no_facing():
    ps = radial_placements(0.0, RadialParams(count=3, radius=1.0, face_center=False))
    assert all(p.yaw == 0.0 for p in ps)


def test_placement_is_frozen():
    p = Placement(position=(0, 0, 0), yaw=0.0)
    with pytest.raises(Exception):
        p.yaw = 1.0


def test_placement_tilt_defaults_to_zero():
    p = Placement(position=(1.0, 2.0, 3.0), yaw=0.5)
    assert p.tilt == 0.0
    leaned = Placement(position=(0.0, 0.0, 0.0), tilt=-0.2)
    assert leaned.tilt == -0.2 and leaned.yaw == 0.0
