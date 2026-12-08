"""Matrix-free operator tests, including the SPD and dense-agreement checks."""

from __future__ import annotations

import numpy as np
import pytest

from clothbench.mesh import build_mesh
from clothbench.operators import SystemError, build_system
from clothbench.stepper import build_cloth


def _deterministic_vectors(n_free: int) -> tuple[np.ndarray, np.ndarray]:
    index = np.arange(n_free * 3, dtype=np.float64)
    return (
        np.sin(index * 0.37).reshape(n_free, 3),
        np.cos(index * 0.11).reshape(n_free, 3),
    )


def test_matvec_matches_dense_matrix(make_scene):
    cloth = build_cloth(make_scene(rows=5, cols=6, pins=((0, 0), (0, 5))))
    system = cloth.system
    y, z = _deterministic_vectors(system.n_free)
    applied = system.apply(y)
    dense = system.dense_matrix()
    np.testing.assert_allclose(applied.reshape(-1), dense @ y.reshape(-1), rtol=1e-12, atol=1e-9)
    # symmetry in the vector inner product
    assert np.sum(y * system.apply(z)) == pytest.approx(np.sum(z * applied), rel=1e-10, abs=1e-9)


def test_diagonal_matches_dense_matrix(make_scene):
    cloth = build_cloth(make_scene(rows=4, cols=4, pins=((0, 0), (0, 3))))
    system = cloth.system
    dense = system.dense_matrix()
    np.testing.assert_allclose(system.diag.reshape(-1), np.diag(dense), rtol=1e-12)


def test_dense_matrix_is_symmetric_and_spd(make_scene):
    cloth = build_cloth(make_scene(rows=5, cols=5, pins=((0, 0), (0, 4))))
    system = cloth.system
    assert system.check_symmetric()
    dense = system.dense_matrix()
    np.testing.assert_allclose(dense, dense.T)
    np.linalg.cholesky(dense)  # raises if not positive definite
    assert np.all(np.linalg.eigvalsh(dense) > 0)


def test_dense_solve_matches_numpy_solve(make_scene):
    cloth = build_cloth(make_scene(rows=5, cols=5, pins=((0, 0), (0, 4))))
    system = cloth.system
    rng = np.random.default_rng(7)
    rhs = rng.standard_normal((system.n_free, 3))
    via_cholesky = system.dense_solve(rhs)
    via_numpy = np.linalg.solve(system.dense_matrix(), rhs.reshape(-1)).reshape(system.n_free, 3)
    np.testing.assert_allclose(via_cholesky, via_numpy, rtol=1e-11, atol=1e-12)


def test_zero_vector_maps_to_zero(make_scene):
    system = build_cloth(make_scene()).system
    result = system.apply(np.zeros((system.n_free, 3)))
    np.testing.assert_array_equal(result, 0.0)


def test_shape_and_rhs_validation(make_scene):
    system = build_cloth(make_scene()).system
    with pytest.raises(SystemError):
        system.apply(np.zeros((system.n_free + 1, 3)))
    with pytest.raises(SystemError):
        system.dense_solve(np.zeros((system.n_free, 3)) * np.nan)


def test_all_pinned_cloth_is_rejected(make_scene):
    scene = make_scene(rows=2, cols=2, pins=((0, 0), (0, 1), (1, 0), (1, 1)))
    with pytest.raises(SystemError, match="pinned"):
        build_cloth(scene)


def test_build_system_validates_inputs(make_scene):
    mesh = build_mesh(3, 3, 0.02)
    stiffness = np.ones(mesh.n_springs)
    with pytest.raises(SystemError):
        build_system(mesh, stiffness, vertex_mass=0.1, dt=0.0, damping=0.0)
    with pytest.raises(SystemError):
        build_system(mesh, stiffness, vertex_mass=0.0, dt=0.01, damping=0.0)
    with pytest.raises(SystemError):
        build_system(mesh, stiffness, vertex_mass=0.1, dt=0.01, damping=-1.0)
    with pytest.raises(SystemError):
        build_system(mesh, stiffness[:-1], vertex_mass=0.1, dt=0.01, damping=0.0)
    with pytest.raises(SystemError):
        build_system(mesh, -stiffness, vertex_mass=0.1, dt=0.01, damping=0.0)


def test_operator_scales_linearly_with_stiffness(make_scene):
    soft = build_cloth(make_scene(k_structural=100.0, k_shear=0.0, k_bending=0.0)).system
    stiff = build_cloth(make_scene(k_structural=300.0, k_shear=0.0, k_bending=0.0)).system
    y, _ = _deterministic_vectors(soft.n_free)
    np.testing.assert_allclose(stiff.apply(y), 3.0 * soft.apply(y) - 2.0 * soft.alpha * soft.vertex_mass * y)
