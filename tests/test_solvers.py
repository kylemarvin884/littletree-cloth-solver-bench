"""Solver interface, convergence and cost-accounting tests."""

from __future__ import annotations

import numpy as np
import pytest

from clothbench.bench import RunConfig, run_benchmark
from clothbench.scene import load_scene_text
from clothbench.solvers import (
    SOLVERS,
    SolveOptions,
    SolverError,
    get_solver,
    register_solver,
)
from clothbench.stepper import build_cloth, build_rhs, initial_state


def _problem(make_scene, rows=10, cols=10, pins=((0, 0), (0, 9)), **overrides):
    scene = make_scene(rows=rows, cols=cols, pins=pins, **overrides)
    cloth = build_cloth(scene)
    x, v = initial_state(cloth)
    rhs = build_rhs(cloth, x, v)
    return cloth, rhs, x[cloth.system.free_vertices].copy()


@pytest.mark.parametrize("name", sorted(SOLVERS))
def test_each_solver_converges_and_reports_a_truthful_residual(name, make_scene):
    cloth, rhs, guess = _problem(make_scene)
    result = get_solver(name).solve(cloth.system, rhs, guess, SolveOptions(1e-8, 2000))
    assert result.converged and result.finite
    assert result.rel_residual <= 1e-8
    recomputed = float(np.linalg.norm(rhs - cloth.system.apply(result.solution)) / np.linalg.norm(rhs))
    assert recomputed == pytest.approx(result.rel_residual, rel=1e-6, abs=1e-14)
    assert result.history[0] >= result.history[-1]
    assert len(result.history) >= 1
    assert np.all(np.isfinite(result.solution))


def test_cg_matches_dense_direct_solve_within_tolerance(make_scene):
    cloth, rhs, guess = _problem(make_scene, rows=10, cols=10)
    result = get_solver("cg").solve(cloth.system, rhs, guess, SolveOptions(1e-12, 3000))
    dense = np.linalg.solve(cloth.system.dense_matrix(), rhs.reshape(-1)).reshape(
        cloth.system.n_free, 3
    )
    assert result.converged
    assert float(np.max(np.abs(result.solution - dense))) <= 1e-8


def test_pcg_matches_cg(make_scene):
    cloth, rhs, guess = _problem(make_scene)
    cg = get_solver("cg").solve(cloth.system, rhs, guess, SolveOptions(1e-10, 2000))
    pcg = get_solver("pcg").solve(cloth.system, rhs, guess, SolveOptions(1e-10, 2000))
    np.testing.assert_allclose(cg.solution, pcg.solution, rtol=1e-9, atol=1e-9)
    assert pcg.converged


def test_sor_with_omega_one_matches_gauss_seidel(make_scene):
    cloth, rhs, guess = _problem(make_scene, rows=8, cols=8, pins=((0, 0), (0, 7)))
    gs = get_solver("gs").solve(cloth.system, rhs, guess, SolveOptions(1e-9, 2000))
    sor = get_solver("sor").solve(
        cloth.system, rhs, guess, SolveOptions(1e-9, 2000, omega=1.0)
    )
    assert gs.iterations == sor.iterations
    np.testing.assert_allclose(gs.solution, sor.solution, rtol=1e-12, atol=1e-12)


def test_matvec_counts_reflect_the_implementations(make_scene):
    cloth, rhs, guess = _problem(make_scene)
    options = SolveOptions(1e-6, 50)
    jacobi = get_solver("jacobi").solve(cloth.system, rhs, guess, options)
    assert jacobi.matvecs == jacobi.iterations + 1
    cg = get_solver("cg").solve(cloth.system, rhs, guess, options)
    assert cg.matvecs == cg.iterations + 1
    gs = get_solver("gs").solve(cloth.system, rhs, guess, options)
    assert gs.matvecs == 1 + 5 * gs.iterations


def test_non_converged_solvers_are_marked(make_scene):
    cloth, rhs, guess = _problem(make_scene)
    result = get_solver("jacobi").solve(cloth.system, rhs, guess, SolveOptions(1e-30, 1))
    assert not result.converged
    assert result.iterations == 1
    assert len(result.history) == 2
    assert result.finite


def test_zero_tolerance_disables_early_exit(make_scene):
    cloth, rhs, guess = _problem(make_scene)
    result = get_solver("cg").solve(cloth.system, rhs, guess, SolveOptions(0.0, 3))
    assert result.iterations == 3
    assert not result.converged


def test_converged_immediately_when_guess_is_the_solution(make_scene):
    cloth, rhs, _guess = _problem(make_scene)
    exact = cloth.system.dense_solve(rhs)
    result = get_solver("cg").solve(cloth.system, rhs, exact, SolveOptions(1e-12, 10))
    assert result.iterations == 0
    assert result.converged
    assert result.matvecs == 1


def test_cg_uses_far_fewer_iterations_than_jacobi_on_20x20_hanging():
    scene = load_scene_text(
        """
name = "hanging20"
grid = [20, 20]
spacing = 0.04
vertex_mass = 0.02
gravity = [0.0, -9.81, 0.0]
dt = 0.01
frames = 3
damping = 0.02
[stiffness]
structural = 500.0
shear = 150.0
bending = 40.0
[pins]
vertices = [[0, 0], [0, 19]]
""",
        source="hanging20",
    )
    result = run_benchmark(
        scene,
        RunConfig(frames=3, solvers=("jacobi", "cg"), tolerance=1e-6, dense_limit=0),
    )
    by_solver = {variant.solver: variant for variant in result.variants}
    jacobi = [metric.iterations for metric in by_solver["jacobi"].frames]
    cg = [metric.iterations for metric in by_solver["cg"].frames]
    assert all(metric.converged for metric in by_solver["cg"].frames)
    assert all(metric.converged for metric in by_solver["jacobi"].frames)
    assert max(cg) * 4 < min(jacobi), f"CG {cg} vs Jacobi {jacobi}"


def test_invalid_options_are_rejected():
    for kwargs in (
        {"tolerance": -1.0},
        {"tolerance": float("nan")},
        {"max_iterations": 0},
        {"omega": 0.0},
        {"omega": 2.0},
    ):
        with pytest.raises(SolverError):
            SolveOptions(**kwargs)


def test_solver_rejects_bad_input_shapes(make_scene):
    cloth, rhs, guess = _problem(make_scene)
    solver = get_solver("cg")
    options = SolveOptions(1e-6, 10)
    with pytest.raises(SolverError):
        solver.solve(cloth.system, rhs[:-1], guess, options)
    with pytest.raises(SolverError):
        solver.solve(cloth.system, rhs, guess[:-1], options)
    with pytest.raises(SolverError):
        solver.solve(cloth.system, rhs * np.nan, guess, options)


def test_unknown_solver_is_reported():
    with pytest.raises(SolverError, match="unknown solver"):
        get_solver("newton")


def test_custom_solver_can_be_registered():
    class Wrapped:
        name = "test-wrapped-cg"

        def __init__(self):
            self._inner = get_solver("cg")

        def solve(self, system, b, x0, options):
            return self._inner.solve(system, b, x0, options)

    assert register_solver(Wrapped()) == "test-wrapped-cg"
    assert get_solver("test-wrapped-cg").name == "test-wrapped-cg"
    with pytest.raises(SolverError):
        register_solver(Wrapped())
    register_solver(Wrapped(), replace=True)
    with pytest.raises(SolverError):
        register_solver(object(), name="broken")
    with pytest.raises(SolverError):
        register_solver(Wrapped(), name="")
