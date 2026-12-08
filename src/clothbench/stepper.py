"""Cloth assembly, implicit-Euler step, energies and pin bookkeeping."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

import numpy as np

from .mesh import BENDING, SHEAR, STRUCTURAL, Mesh, build_mesh
from .operators import FreeSystem, build_system
from .scene import Scene
from .solvers import SolveOptions, Solver, SolveResult


@dataclass(frozen=True)
class Cloth:
    """A scene resolved into geometry, springs and the SPD system."""

    scene: Scene
    mesh: Mesh
    spring_k: np.ndarray
    system: FreeSystem
    gravity_force: np.ndarray  # (3,) m * g, per vertex

    @property
    def n_vertices(self) -> int:
        return self.mesh.n_vertices

    @property
    def n_free(self) -> int:
        return self.system.n_free

    @property
    def free_vertices(self) -> np.ndarray:
        return self.system.free_vertices


def build_cloth(scene: Scene) -> Cloth:
    """Build the cloth for a scene (spring topology, stiffnesses, system)."""
    mesh = build_mesh(scene.rows, scene.cols, scene.spacing, scene.pins)
    stiffness = np.zeros(mesh.n_springs, dtype=np.float64)
    stiffness[mesh.spring_kind == STRUCTURAL] = scene.k_structural
    stiffness[mesh.spring_kind == SHEAR] = scene.k_shear
    stiffness[mesh.spring_kind == BENDING] = scene.k_bending
    system = build_system(
        mesh,
        stiffness,
        vertex_mass=scene.vertex_mass,
        dt=scene.dt,
        damping=scene.damping,
    )
    gravity_force = scene.vertex_mass * np.asarray(scene.gravity, dtype=np.float64)
    return Cloth(scene=scene, mesh=mesh, spring_k=stiffness, system=system, gravity_force=gravity_force)


def initial_state(cloth: Cloth) -> tuple[np.ndarray, np.ndarray]:
    """Rest positions with zero velocity and pinned vertices fixed."""
    x = cloth.mesh.positions.copy()
    v = np.zeros_like(x)
    return x, v


def spring_forces(cloth: Cloth, x: np.ndarray) -> np.ndarray:
    """Nonlinear spring forces ``-k (|d| - L0) unit(d)`` on every vertex.

    The sign follows ``f = -grad U`` with ``U = 0.5 k (|d| - L0)^2``: a stretched
    spring pulls its endpoints together. Getting this sign wrong turns the
    elastic potential upside down and the simulation explodes, which is why
    ``clothbench validate`` compares against a dense implicit step.
    """
    mesh = cloth.mesh
    d = x[mesh.springs_i] - x[mesh.springs_j]
    r = np.linalg.norm(d, axis=1)
    r_safe = np.where(r > 1e-12, r, 1.0)
    magnitude = -cloth.spring_k * (r - mesh.rest_length) / r_safe
    contrib = (magnitude[:, None] * d).reshape(-1)
    n = mesh.n_vertices
    force = np.bincount(mesh.idx_i3.reshape(-1), weights=contrib, minlength=3 * n)
    force -= np.bincount(mesh.idx_j3.reshape(-1), weights=contrib, minlength=3 * n)
    return force.reshape(n, 3)


def build_rhs(cloth: Cloth, x: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Right-hand side of the free-vertex implicit-Euler system.

    With ``A = alpha M + gamma K`` and ``alpha = 1/dt^2``,
    ``gamma = 1 + beta/dt``, the RHS is ``A x_n + M v_n/dt + f_spring + M g``
    restricted to the free vertices. Dirichlet terms cancel because pinned
    positions are unchanged (see ``operators`` module docs).
    """
    free = cloth.system.free_vertices
    mass = cloth.scene.vertex_mass
    rhs = cloth.system.apply(x[free])
    rhs += mass * v[free] / cloth.scene.dt
    rhs += spring_forces(cloth, x)[free]
    rhs += cloth.gravity_force
    return rhs


@dataclass(frozen=True)
class StepOutcome:
    """Result of one implicit step."""

    x: np.ndarray
    v: np.ndarray
    solve: SolveResult
    dense_max_abs_error: float | None
    solve_ms: float


def step(
    cloth: Cloth,
    x: np.ndarray,
    v: np.ndarray,
    initial_guess: np.ndarray,
    solver: Solver,
    options: SolveOptions,
    *,
    dense_reference: bool,
) -> StepOutcome:
    """Advance one frame and optionally compare against a dense direct solve.

    ``solve_ms`` times only ``solver.solve``. Building the right-hand side and
    the optional dense reference are diagnostics and stay outside the timed
    region, so solver timings are comparable across variants.
    """
    system = cloth.system
    rhs = build_rhs(cloth, x, v)
    started = perf_counter()
    result = solver.solve(system, rhs, initial_guess, options)
    solve_ms = (perf_counter() - started) * 1000.0

    x_new = x.copy()
    x_new[system.free_vertices] = result.solution
    v_new = np.zeros_like(v)
    v_new[system.free_vertices] = (
        x_new[system.free_vertices] - x[system.free_vertices]
    ) / cloth.scene.dt

    dense_error: float | None = None
    if dense_reference:
        reference = system.dense_solve(rhs)
        dense_error = float(np.max(np.abs(result.solution - reference)))

    return StepOutcome(
        x=x_new,
        v=v_new,
        solve=result,
        dense_max_abs_error=dense_error,
        solve_ms=solve_ms,
    )


def mechanical_energy(cloth: Cloth, x: np.ndarray, v: np.ndarray) -> dict[str, float]:
    """Kinetic, elastic, gravitational and total mechanical energy."""
    scene = cloth.scene
    mesh = cloth.mesh
    mass = scene.vertex_mass
    kinetic = 0.5 * mass * float(np.sum(v * v))
    r = np.linalg.norm(x[mesh.springs_i] - x[mesh.springs_j], axis=1)
    elastic = 0.5 * float(np.sum(cloth.spring_k * (r - mesh.rest_length) ** 2))
    # Potential energy is -m g.x; with g pointing down this grows upwards.
    potential = -mass * float(np.dot(np.asarray(scene.gravity), np.sum(x, axis=0)))
    return {
        "kinetic_energy": kinetic,
        "elastic_energy": elastic,
        "potential_energy": potential,
        "total_energy": kinetic + elastic + potential,
    }


def pin_drift(cloth: Cloth, x: np.ndarray) -> float:
    """Maximum Euclidean displacement of any pinned vertex from its rest position."""
    pins = cloth.mesh.pin_mask
    if not np.any(pins):
        return 0.0
    diff = x[pins] - cloth.mesh.positions[pins]
    return float(np.max(np.linalg.norm(diff, axis=1)))


def warm_guess(x: np.ndarray, previous_x: np.ndarray, free: np.ndarray) -> np.ndarray:
    """Linear extrapolation of the free-vertex positions."""
    return 2.0 * x[free] - previous_x[free]
