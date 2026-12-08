"""Benchmark orchestration: run every solver over the same scene."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .metrics import BenchmarkResult, FrameMetric, VariantResult
from .policy import (
    PolicyFeedback,
    PolicyRequest,
    make_policy,
    policy_names,
)
from .scene import Scene
from .solvers import DEFAULT_SOLVERS, SolveOptions, SolverError, get_solver
from .stepper import (
    build_cloth,
    initial_state,
    mechanical_energy,
    pin_drift,
    step,
    warm_guess,
)

START_MODES = ("cold", "warm")


class ConfigError(ValueError):
    """Raised for invalid benchmark configuration values."""


@dataclass(frozen=True)
class RunConfig:
    """User-facing benchmark configuration (CLI values in one place)."""

    frames: int
    solvers: tuple[str, ...] = DEFAULT_SOLVERS
    tolerance: float = 1e-6
    max_iterations: int | None = None
    omega: float = 1.5
    start_modes: tuple[str, ...] = ("cold",)
    policy: str = "residual"
    policy_iterations: int = 100
    dense_limit: int = 700

    def __post_init__(self) -> None:
        if self.frames < 1:
            raise ConfigError(f"frames must be >= 1, got {self.frames}")
        if not np.isfinite(self.tolerance) or self.tolerance <= 0.0:
            raise ConfigError(f"tolerance must be finite and > 0, got {self.tolerance!r}")
        if self.max_iterations is not None and self.max_iterations < 1:
            raise ConfigError(f"max_iterations must be >= 1, got {self.max_iterations}")
        if not (0.0 < self.omega < 2.0) or not np.isfinite(self.omega):
            raise ConfigError(f"omega must be in (0, 2), got {self.omega!r}")
        if not self.solvers:
            raise ConfigError("at least one solver is required")
        for name in self.solvers:
            try:
                get_solver(name)
            except SolverError as exc:
                raise ConfigError(str(exc)) from exc
        for mode in self.start_modes:
            if mode not in START_MODES:
                raise ConfigError(f"start mode must be one of {START_MODES}, got {mode!r}")
        if self.policy not in policy_names():
            raise ConfigError(f"unknown policy {self.policy!r}")
        if self.policy_iterations < 1:
            raise ConfigError(f"policy_iterations must be >= 1, got {self.policy_iterations}")
        if self.dense_limit < 0:
            raise ConfigError(f"dense_limit must be >= 0, got {self.dense_limit}")


def _run_variant(
    cloth,
    *,
    solver_name: str,
    start_mode: str,
    config: RunConfig,
    max_iterations: int,
    dense_reference: bool,
) -> VariantResult:
    solver = get_solver(solver_name)
    policy = make_policy(
        config.policy,
        max_iterations=max_iterations,
        fixed_iterations=config.policy_iterations,
    )
    system = cloth.system
    free = system.free_vertices
    x, v = initial_state(cloth)
    previous_x = x.copy()

    metrics: list[FrameMetric] = []
    times: list[float] = []
    last_history: tuple[float, ...] = ()

    for frame in range(1, config.frames + 1):
        guess = (
            warm_guess(x, previous_x, free)
            if start_mode == "warm" and frame > 1
            else x[free].copy()
        )
        options: SolveOptions = policy.plan(
            PolicyRequest(
                frame=frame,
                frames=config.frames,
                tolerance=config.tolerance,
                max_iterations=max_iterations,
                omega=config.omega,
            )
        )
        if options.force_cold_start:
            guess = x[free].copy()

        outcome = step(
            cloth,
            x,
            v,
            guess,
            solver,
            options,
            dense_reference=dense_reference,
        )
        times.append(outcome.solve_ms)

        energies = mechanical_energy(cloth, outcome.x, outcome.v)
        metrics.append(
            FrameMetric(
                frame=frame,
                converged=outcome.solve.converged,
                iterations=outcome.solve.iterations,
                matvecs=outcome.solve.matvecs,
                rel_residual=outcome.solve.rel_residual,
                dense_max_abs_error=outcome.dense_max_abs_error,
                pin_drift=pin_drift(cloth, outcome.x),
                kinetic_energy=energies["kinetic_energy"],
                elastic_energy=energies["elastic_energy"],
                potential_energy=energies["potential_energy"],
                total_energy=energies["total_energy"],
            )
        )
        last_history = outcome.solve.history
        policy.observe(
            PolicyFeedback(
                frame=frame,
                iterations=outcome.solve.iterations,
                converged=outcome.solve.converged,
                rel_residual=outcome.solve.rel_residual,
            )
        )

        previous_x = x
        x, v = outcome.x, outcome.v

    return VariantResult(
        solver=solver_name,
        start_mode=start_mode,
        policy=config.policy,
        frames=metrics,
        residual_history=last_history,
        final_positions=x,
        solve_times_ms=times,
    )


def run_benchmark(scene: Scene, config: RunConfig) -> BenchmarkResult:
    """Run all requested solver/start-mode combinations on one scene."""
    cloth = build_cloth(scene)
    system = cloth.system
    max_iterations = config.max_iterations or 4 * cloth.n_vertices
    dense_reference = config.dense_limit > 0 and system.n_dof <= config.dense_limit

    variants: list[VariantResult] = []
    for solver_name in config.solvers:
        for start_mode in config.start_modes:
            variants.append(
                _run_variant(
                    cloth,
                    solver_name=solver_name,
                    start_mode=start_mode,
                    config=config,
                    max_iterations=max_iterations,
                    dense_reference=dense_reference,
                )
            )

    return BenchmarkResult(
        scene=scene,
        mesh=cloth.mesh,
        frames=config.frames,
        tolerance=config.tolerance,
        max_iterations=max_iterations,
        omega=config.omega,
        policy=config.policy,
        policy_iterations=config.policy_iterations,
        dense_limit=config.dense_limit,
        dense_reference=dense_reference,
        variants=variants,
    )
