"""Tests for the regular-grid mesh topology."""

from __future__ import annotations

import numpy as np
import pytest

from clothbench.mesh import (
    BENDING,
    SHEAR,
    STRUCTURAL,
    build_mesh,
    expected_spring_counts,
    vertex_index,
)


@pytest.mark.parametrize("rows,cols", [(2, 2), (3, 4), (12, 12), (12, 14)])
def test_spring_counts_match_closed_form(rows, cols):
    mesh = build_mesh(rows, cols, 0.04)
    assert mesh.spring_counts() == expected_spring_counts(rows, cols)
    assert mesh.n_springs == sum(expected_spring_counts(rows, cols).values())
    assert mesh.n_vertices == rows * cols


def test_positions_and_pins():
    mesh = build_mesh(3, 4, 0.05, pins=((0, 0), (2, 3)))
    assert mesh.n_vertices == 12
    np.testing.assert_allclose(mesh.positions[0], [0.0, 0.1, 0.0])
    np.testing.assert_allclose(mesh.positions[vertex_index(3, 4, 2, 3)], [0.15, 0.0, 0.0])
    assert mesh.pin_mask[0]
    assert mesh.pin_mask[11]
    assert int(mesh.pin_mask.sum()) == 2
    assert mesh.n_free == 10
    # every vertex index appears exactly once as a row
    assert mesh.positions.shape == (12, 3)


def test_rest_lengths_by_spring_kind():
    mesh = build_mesh(5, 5, 0.02)
    np.testing.assert_allclose(mesh.rest_length[mesh.spring_kind == STRUCTURAL], 0.02)
    np.testing.assert_allclose(mesh.rest_length[mesh.spring_kind == SHEAR], 0.02 * np.sqrt(2))
    np.testing.assert_allclose(mesh.rest_length[mesh.spring_kind == BENDING], 0.04)
    assert mesh.n_springs > 0


def test_color_classes_are_independent_sets():
    """Every spring must connect two different colours (needed by GS/SOR)."""
    mesh = build_mesh(12, 14, 0.02)
    colors_i = mesh.color[mesh.springs_i]
    colors_j = mesh.color[mesh.springs_j]
    assert not np.any(colors_i == colors_j)
    assert set(np.unique(mesh.color)) <= {0, 1, 2, 3, 4}


def test_spring_endpoints_are_in_range_and_distinct():
    mesh = build_mesh(4, 5, 0.01)
    assert mesh.springs_i.min() >= 0 and mesh.springs_i.max() < mesh.n_vertices
    assert mesh.springs_j.min() >= 0 and mesh.springs_j.max() < mesh.n_vertices
    assert not np.any(mesh.springs_i == mesh.springs_j)
    np.testing.assert_array_equal(mesh.idx_i3, 3 * mesh.springs_i[:, None] + np.arange(3))


def test_vertex_index_rejects_out_of_range():
    with pytest.raises(ValueError):
        vertex_index(3, 3, 3, 0)
    with pytest.raises(ValueError):
        vertex_index(3, 3, 0, -1)


def test_invalid_grid_and_spacing():
    with pytest.raises(ValueError):
        build_mesh(1, 4, 0.02)
    with pytest.raises(ValueError):
        build_mesh(4, 4, 0.0)
    with pytest.raises(ValueError):
        build_mesh(4, 4, float("nan"))


def test_2x2_grid_has_expected_topology():
    mesh = build_mesh(2, 2, 0.1)
    # 4 structural, 2 shear, 0 bending
    assert mesh.spring_counts() == {"structural": 4, "shear": 2, "bending": 0}
    assert (mesh.spring_kind == BENDING).sum() == 0
