"""Integration tests: implicit stepping, pin handling and mechanical energy."""

from __future__ import annotations

import itertools

import numpy as np
import pytest

from clothbench.bench import RunConfig, run_benchmark
from clothbench.scene import load_builtin
from clothbench.solvers import SolveOptions, get_solver
from clothbench.stepper import (
    build_cloth,
    initial_state,
    mechanical_energy,
    pin_drift,
    step,
)


def test_pins_do_not_drift_over_120_frames():
    scene = load_builtin("hanging")
    result = run_benchmark(
        scene, RunConfig(frames=120, solvers=("cg",), tolerance=1e-8, dense_limit=0)
    )
    variant = result.variants[0]
    assert len(variant.frames) == 120
    assert all(metric.converged for metric in variant.frames)
    drift = max(metric.pin_drift for metric in variant.frames)
    assert drift <= 1e-12
    np.testing.assert_array_equal(
        variant.final_positions[result.mesh.pin_mask],
        result.mesh.positions[result.mesh.pin_mask],
    )


@pytest.mark.parametrize("solver", ["cg", "jacobi"])
def test_damped_scene_energy_never_increases(solver):
    scene = load_builtin("drape")
    result = run_benchmark(
        scene,
        RunConfig(frames=120, solvers=(solver,), tolerance=1e-8, dense_limit=0),
    )
    frames = result.variants[0].frames
    energies = [metric.total_energy for metric in frames]
    assert all(np.isfinite(energies))
    for previous, current in itertools.pairwise(energies):
        assert current <= previous + 1e-9, f"energy increased from {previous} to {current}"
    assert energies[-1] < energies[0]


def test_energy_components_sum_and_potential_sign(make_scene):
    cloth = build_cloth(make_scene(rows=4, cols=4, pins=((0, 0), (0, 3))))
    x, v = initial_state(cloth)
    energies = mechanical_energy(cloth, x, v)
    assert energies["kinetic_energy"] == 0.0
    assert energies["elastic_energy"] == pytest.approx(0.0, abs=1e-12)
    expected_potential = -cloth.scene.vertex_mass * float(
        np.dot(np.asarray(cloth.scene.gravity), x.sum(axis=0))
    )
    assert energies["potential_energy"] == pytest.approx(expected_potential, rel=1e-12)
    assert energies["total_energy"] == pytest.approx(
        energies["kinetic_energy"]
        + energies["elastic_energy"]
        + energies["potential_energy"],
        rel=1e-12,
    )
    assert energies["potential_energy"] > 0.0


def test_one_frame_matches_the_dense_reference(make_scene):
    scene = make_scene(rows=8, cols=8, pins=((0, 0), (0, 7)))
    cloth = build_cloth(scene)
    x, v = initial_state(cloth)
    system = cloth.system
    options = SolveOptions(1e-12, 3000)
    outcome = step(
        cloth,
        x,
        v,
        x[system.free_vertices].copy(),
        get_solver("cg"),
        options,
        dense_reference=True,
    )
    assert outcome.dense_max_abs_error is not None
    assert outcome.dense_max_abs_error <= 1e-8
    assert outcome.solve.converged


def test_warm_start_produces_a_finite_trajectory():
    scene = load_builtin("hanging")
    result = run_benchmark(
        scene,
        RunConfig(frames=5, solvers=("cg",), start_modes=("warm",), dense_limit=0),
    )
    variant = result.variants[0]
    assert variant.start_mode == "warm"
    assert all(np.isfinite(metric.total_energy) for metric in variant.frames)
    assert all(metric.pin_drift == 0.0 for metric in variant.frames)
    assert all(metric.iterations >= 0 for metric in variant.frames)


def test_pin_drift_is_zero_for_an_unpinned_cloth(make_scene):
    scene = make_scene(pins=())
    cloth = build_cloth(scene)
    x, _ = initial_state(cloth)
    assert pin_drift(cloth, x) == 0.0
