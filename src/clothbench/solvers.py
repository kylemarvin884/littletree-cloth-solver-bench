"""Classic iterative solvers with a common, benchmark-friendly interface.

All solvers operate on the SPD system ``A_ff y = b`` produced by
:class:`clothbench.operators.FreeSystem`. They never build the matrix, and they
report the same metrics: iterations (solver-specific definition), matrix-vector
products actually performed, the final relative residual and its history.

The relative residual is ``||b - A y||_2 / ||b||_2``. Jacobi and the coloured
relaxations recompute it from scratch after every update; CG and PCG report the
recurrence residual, which the tests cross-check against a fresh recomputation.

Gauss-Seidel and SOR update vertices in five colour classes (see
:mod:`clothbench.mesh`). Each class is an independent set for structural,
shear and bending springs, so a colour-wise vectorised update performs exactly
the in-place Gauss-Seidel update. One reported iteration is one full sweep over
the five colours.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

import numpy as np

from .operators import FreeSystem


class SolverError(ValueError):
    """Raised for invalid solver options or inputs."""


@dataclass(frozen=True)
class SolveOptions:
    """Per-frame solve budget.

    ``tolerance == 0`` disables early exit: the solver runs until
    ``max_iterations`` or a numerically exact residual.
    """

    tolerance: float = 1e-6
    max_iterations: int = 100
    omega: float = 1.5
    force_cold_start: bool = False

    def __post_init__(self) -> None:
        if not np.isfinite(self.tolerance) or self.tolerance < 0.0:
            raise SolverError(f"tolerance must be finite and >= 0, got {self.tolerance!r}")
        if self.max_iterations < 1:
            raise SolverError(f"max_iterations must be >= 1, got {self.max_iterations}")
        if not (0.0 < self.omega < 2.0) or not np.isfinite(self.omega):
            raise SolverError(f"omega must be in (0, 2), got {self.omega!r}")


@dataclass(frozen=True)
class SolveResult:
    """Outcome of one solve. ``history`` includes the initial residual."""

    solution: np.ndarray
    iterations: int
    matvecs: int
    rel_residual: float
    converged: bool
    finite: bool
    history: tuple[float, ...] = field(repr=False)


class Solver(Protocol):
    name: str

    def solve(
        self,
        system: FreeSystem,
        b: np.ndarray,
        x0: np.ndarray,
        options: SolveOptions,
    ) -> SolveResult: ...


def _prepare(system: FreeSystem, b: np.ndarray, x0: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    rhs = np.asarray(b, dtype=np.float64)
    guess = np.asarray(x0, dtype=np.float64)
    expected = (system.n_free, 3)
    if rhs.shape != expected:
        raise SolverError(f"b must have shape {expected}, got {rhs.shape}")
    if guess.shape != expected:
        raise SolverError(f"x0 must have shape {expected}, got {guess.shape}")
    if not np.all(np.isfinite(rhs)):
        raise SolverError("b contains non-finite values")
    return rhs, guess.copy()


def _b_norm(b: np.ndarray) -> float:
    return float(np.linalg.norm(b))


class JacobiSolver:
    """Weighted Jacobi (diagonal preconditioned Richardson)."""

    name = "jacobi"

    def solve(
        self, system: FreeSystem, b: np.ndarray, x0: np.ndarray, options: SolveOptions
    ) -> SolveResult:
        b, y = _prepare(system, b, x0)
        bn = _b_norm(b)
        residual = b - system.apply(y)
        matvecs = 1
        rel = float(np.linalg.norm(residual)) / bn if bn else 0.0
        history = [rel]
        converged = rel <= options.tolerance
        iterations = 0
        while not converged and iterations < options.max_iterations and np.isfinite(rel):
            iterations += 1
            y += residual / system.diag
            if not np.all(np.isfinite(y)):
                rel = float("inf")
                break
            residual = b - system.apply(y)
            matvecs += 1
            rel = float(np.linalg.norm(residual)) / bn if bn else 0.0
            history.append(rel)
            converged = rel <= options.tolerance
        return SolveResult(
            solution=y,
            iterations=iterations,
            matvecs=matvecs,
            rel_residual=float(rel),
            converged=bool(converged and np.isfinite(rel)),
            finite=bool(np.isfinite(rel) and np.all(np.isfinite(y))),
            history=tuple(history),
        )


class _ColouredRelaxation:
    """Shared implementation for red-black (4-colour) GS/SOR."""

    name = "relaxation"

    def solve(
        self, system: FreeSystem, b: np.ndarray, x0: np.ndarray, options: SolveOptions
    ) -> SolveResult:
        b, y = _prepare(system, b, x0)
        bn = _b_norm(b)
        residual = b - system.apply(y)
        matvecs = 1
        rel = float(np.linalg.norm(residual)) / bn if bn else 0.0
        history = [rel]
        converged = rel <= options.tolerance
        iterations = 0
        while not converged and iterations < options.max_iterations and np.isfinite(rel):
            iterations += 1
            for active in system.colors:
                if active.size == 0:
                    continue
                y[active] += options.omega * residual[active] / system.diag[active]
                if not np.all(np.isfinite(y)):
                    rel = float("inf")
                    break
                # Refresh the residual after the partial update; it is reused by
                # the next colour and by the convergence check after the sweep.
                residual = b - system.apply(y)
                matvecs += 1
            if not np.isfinite(rel):
                break
            rel = float(np.linalg.norm(residual)) / bn if bn else 0.0
            history.append(rel)
            converged = rel <= options.tolerance
        return SolveResult(
            solution=y,
            iterations=iterations,
            matvecs=matvecs,
            rel_residual=float(rel),
            converged=bool(converged and np.isfinite(rel)),
            finite=bool(np.isfinite(rel) and np.all(np.isfinite(y))),
            history=tuple(history),
        )


class GaussSeidelSolver(_ColouredRelaxation):
    name = "gs"

    def solve(
        self, system: FreeSystem, b: np.ndarray, x0: np.ndarray, options: SolveOptions
    ) -> SolveResult:
        return super().solve(system, b, x0, SolveOptions(options.tolerance, options.max_iterations, 1.0))


class SORSolver(_ColouredRelaxation):
    name = "sor"

    def solve(
        self, system: FreeSystem, b: np.ndarray, x0: np.ndarray, options: SolveOptions
    ) -> SolveResult:
        return super().solve(system, b, x0, options)


class ConjugateGradientSolver:
    """Standard matrix-free conjugate gradient."""

    name = "cg"
    preconditioned = False

    def solve(
        self, system: FreeSystem, b: np.ndarray, x0: np.ndarray, options: SolveOptions
    ) -> SolveResult:
        b, y = _prepare(system, b, x0)
        bn = _b_norm(b)
        matvecs = 1
        residual = b - system.apply(y)
        if self.preconditioned:
            z = residual / system.diag
        else:
            z = residual
        direction = z.copy()
        rz = float(np.sum(residual * z))
        rel = float(np.linalg.norm(residual)) / bn if bn else 0.0
        history = [rel]
        converged = rel <= options.tolerance
        iterations = 0
        while not converged and iterations < options.max_iterations and np.isfinite(rel):
            iterations += 1
            applied = system.apply(direction)
            matvecs += 1
            denom = float(np.sum(direction * applied))
            if not np.isfinite(denom) or denom <= 0.0:
                rel = float("inf")
                break
            step = rz / denom
            y += step * direction
            residual -= step * applied
            new_rel = float(np.linalg.norm(residual)) / bn if bn else 0.0
            history.append(new_rel)
            if not np.isfinite(new_rel):
                rel = new_rel
                break
            rel = new_rel
            if rel <= options.tolerance:
                converged = True
                break
            if self.preconditioned:
                z = residual / system.diag
                new_rz = float(np.sum(residual * z))
            else:
                new_rz = float(np.sum(residual * residual))
            if new_rz == 0.0:
                converged = True
                break
            if not np.isfinite(new_rz):
                rel = float("inf")
                break
            beta = new_rz / rz
            direction = z + beta * direction
            rz = new_rz
        return SolveResult(
            solution=y,
            iterations=iterations,
            matvecs=matvecs,
            rel_residual=float(rel),
            converged=bool(converged and np.isfinite(rel)),
            finite=bool(np.isfinite(rel) and np.all(np.isfinite(y))),
            history=tuple(history),
        )


class PCGJacobiSolver(ConjugateGradientSolver):
    """Conjugate gradient with a Jacobi (diagonal) preconditioner."""

    name = "pcg"
    preconditioned = True


DEFAULT_SOLVERS: tuple[str, ...] = ("jacobi", "gs", "sor", "cg", "pcg")

SOLVERS: dict[str, Solver] = {
    "jacobi": JacobiSolver(),
    "gs": GaussSeidelSolver(),
    "sor": SORSolver(),
    "cg": ConjugateGradientSolver(),
    "pcg": PCGJacobiSolver(),
}


def get_solver(name: str) -> Solver:
    try:
        return SOLVERS[name]
    except KeyError:
        available = ", ".join(sorted(SOLVERS))
        raise SolverError(f"unknown solver {name!r}; available: {available}") from None


def register_solver(solver: Solver, *, name: str | None = None, replace: bool = False) -> str:
    """Register a custom solver so ``run`` and :func:`run_benchmark` can use it.

    A solver only needs a ``name`` attribute and a
    ``solve(system, b, x0, options) -> SolveResult`` method; see
    :class:`Solver`. Registration is process-local and happens before the
    benchmark starts.
    """
    solver_name = name or getattr(solver, "name", None)
    if not isinstance(solver_name, str) or not solver_name.strip():
        raise SolverError("solver must expose a non-empty string name")
    if not callable(getattr(solver, "solve", None)):
        raise SolverError("solver must define a callable solve() method")
    if solver_name in SOLVERS and not replace:
        raise SolverError(f"solver {solver_name!r} is already registered")
    SOLVERS[solver_name] = solver
    return solver_name
