"""Matrix-free spring operator and the SPD system restricted to free vertices.

The implicit step solves ``A x = b`` with ``A = M/dt^2 + (1 + beta/dt) K``,
where ``K`` is the weighted spring Laplacian

    (K x)_i = sum_j k_ij (x_i - x_j)

and ``M = m I``. ``K`` is constant for a given cloth (spring stiffnesses do not
depend on positions), symmetric positive semi-definite and sparse. We never
assemble it during the benchmark; only :meth:`FreeSystem.dense_matrix` does so,
for the dense reference solution used as ground truth.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .mesh import Mesh

# Smallest denominator used when normalising degenerate springs.
_EPS = 1e-12


class SystemError(ValueError):
    """Raised when the linear system is malformed (e.g. fully pinned cloth)."""


@dataclass
class FreeSystem:
    """SPD system ``A_ff y = b`` over the free (unpinned) vertices.

    Vectors are shaped ``(n_free, 3)``: one row per free vertex, one column per
    spatial dimension. This keeps the system independent of how the caller
    orders the unknowns.
    """

    mesh: Mesh
    spring_k: np.ndarray  # (s,) stiffness per spring
    vertex_mass: float
    alpha: float  # 1/dt^2
    gamma: float  # 1 + damping/dt
    free_vertices: np.ndarray  # (n_free,) vertex ids
    diag: np.ndarray = field(init=False, repr=False)  # (n_free, 3) diagonal of A
    colors: tuple[np.ndarray, ...] = field(init=False, repr=False)  # local free indices per colour class
    _local: np.ndarray = field(init=False, repr=False)
    _idx_i3: np.ndarray = field(init=False, repr=False)
    _idx_j3: np.ndarray = field(init=False, repr=False)
    _weights: np.ndarray = field(init=False, repr=False)
    _dense: np.ndarray | None = field(default=None, init=False, repr=False)
    _cholesky: np.ndarray | None = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        mesh = self.mesh
        n_free = int(self.free_vertices.size)
        if n_free == 0:
            raise SystemError("every vertex is pinned; there is nothing to solve")
        local = np.full(mesh.n_vertices, -1, dtype=np.int64)
        local[self.free_vertices] = np.arange(n_free, dtype=np.int64)
        self._local = local

        weights = self.gamma * np.asarray(self.spring_k, dtype=np.float64)
        self._weights = weights

        dead = 3 * n_free
        comps = np.arange(3, dtype=np.int64)
        ii = local[mesh.springs_i]
        jj = local[mesh.springs_j]
        self._idx_i3 = np.where(ii[:, None] >= 0, 3 * ii[:, None] + comps[None, :], dead)
        self._idx_j3 = np.where(jj[:, None] >= 0, 3 * jj[:, None] + comps[None, :], dead)

        degree = np.bincount(mesh.springs_i, weights=self.spring_k, minlength=mesh.n_vertices)
        degree += np.bincount(mesh.springs_j, weights=self.spring_k, minlength=mesh.n_vertices)
        diag_full = self.alpha * self.vertex_mass + self.gamma * degree
        self.diag = np.repeat(diag_full[self.free_vertices][:, None], 3, axis=1)

        color_of_free = mesh.color[self.free_vertices]
        self.colors = tuple(
            np.flatnonzero(color_of_free == color).astype(np.int64)
            for color in range(int(color_of_free.max()) + 1)
        )

    @property
    def n_free(self) -> int:
        return int(self.free_vertices.size)

    @property
    def n_dof(self) -> int:
        return 3 * self.n_free

    # ------------------------------------------------------------------ core
    def apply(self, y: np.ndarray) -> np.ndarray:
        """Return ``A y`` for a free-vector ``y`` of shape ``(n_free, 3)``."""
        y = np.asarray(y, dtype=np.float64)
        if y.shape != (self.n_free, 3):
            raise SystemError(f"expected vector of shape {(self.n_free, 3)}, got {y.shape}")
        mesh = self.mesh
        x = np.zeros((mesh.n_vertices, 3), dtype=np.float64)
        x[self.free_vertices] = y
        diff = x[mesh.springs_i] - x[mesh.springs_j]
        contrib = (self._weights[:, None] * diff).reshape(-1)
        n = self.n_dof
        acc = np.bincount(self._idx_i3.reshape(-1), weights=contrib, minlength=n + 1)[:n]
        acc -= np.bincount(self._idx_j3.reshape(-1), weights=contrib, minlength=n + 1)[:n]
        out = acc.reshape(self.n_free, 3)
        out += (self.alpha * self.vertex_mass) * y
        return out

    def residual(self, b: np.ndarray, y: np.ndarray) -> np.ndarray:
        return b - self.apply(y)

    def dense_matrix(self) -> np.ndarray:
        """Assemble ``A_ff`` densely (cached). Only used for reference solves."""
        if self._dense is not None:
            return self._dense
        mesh = self.mesh
        n = self.n_dof
        if n == 0:
            raise SystemError("empty system")
        comps = np.arange(3, dtype=np.int64)
        ii = self._local[mesh.springs_i]
        jj = self._local[mesh.springs_j]
        w = self._weights
        fi = ii >= 0
        fj = jj >= 0
        both = fi & fj

        rows: list[np.ndarray] = []
        cols: list[np.ndarray] = []
        vals: list[np.ndarray] = []

        ri = (3 * ii[fi])[:, None] + comps[None, :]
        rows.append(ri.reshape(-1))
        cols.append(ri.reshape(-1))
        vals.append(np.repeat(w[fi], 3))

        rj = (3 * jj[fj])[:, None] + comps[None, :]
        rows.append(rj.reshape(-1))
        cols.append(rj.reshape(-1))
        vals.append(np.repeat(w[fj], 3))

        oi = (3 * ii[both])[:, None] + comps[None, :]
        oj = (3 * jj[both])[:, None] + comps[None, :]
        rows.append(oi.reshape(-1))
        cols.append(oj.reshape(-1))
        vals.append(np.repeat(-w[both], 3))
        rows.append(oj.reshape(-1))
        cols.append(oi.reshape(-1))
        vals.append(np.repeat(-w[both], 3))

        keys = np.concatenate(rows) * n + np.concatenate(cols)
        dense = np.bincount(keys, weights=np.concatenate(vals), minlength=n * n).reshape(n, n)
        dense[np.diag_indices(n)] += self.alpha * self.vertex_mass
        self._dense = dense
        return dense

    def dense_cholesky(self) -> np.ndarray:
        """Cached lower Cholesky factor of the (constant) dense matrix."""
        if self._cholesky is None:
            try:
                self._cholesky = np.linalg.cholesky(self.dense_matrix())
            except np.linalg.LinAlgError as exc:  # pragma: no cover - structurally impossible
                raise SystemError(f"dense matrix is not positive definite: {exc}") from exc
        return self._cholesky

    def dense_solve(self, b: np.ndarray) -> np.ndarray:
        """Solve ``A_ff y = b`` with the cached Cholesky factorisation.

        ``A_ff`` is constant for a scene, so factorising once and solving two
        triangular systems per frame is far cheaper than refactorising with
        ``numpy.linalg.solve`` on every frame.
        """
        rhs = np.asarray(b, dtype=np.float64).reshape(self.n_dof)
        if not np.all(np.isfinite(rhs)):
            raise SystemError("dense reference received non-finite right-hand side")
        lower = self.dense_cholesky()
        n = self.n_dof
        diag = np.diag(lower)
        solution = rhs.copy()
        for row in range(n):
            solution[row] = (solution[row] - lower[row, :row] @ solution[:row]) / diag[row]
        for row in range(n - 1, -1, -1):
            solution[row] = (solution[row] - lower[row + 1 :, row] @ solution[row + 1 :]) / diag[row]
        if not np.all(np.isfinite(solution)):
            raise SystemError("dense reference solve produced non-finite values")
        return solution.reshape(self.n_free, 3)

    def check_symmetric(self, rel_tol: float = 1e-10) -> bool:
        """Check the assembled matrix is symmetric (used by ``clothbench validate``)."""
        dense = self.dense_matrix()
        return bool(np.allclose(dense, dense.T, rtol=0.0, atol=rel_tol * np.abs(dense).max()))


def build_system(
    mesh: Mesh,
    spring_k: np.ndarray,
    *,
    vertex_mass: float,
    dt: float,
    damping: float,
) -> FreeSystem:
    """Create the SPD system for an implicit Euler step."""
    if not dt > 0.0 or not np.isfinite(dt):
        raise SystemError(f"dt must be a positive finite number, got {dt!r}")
    if vertex_mass <= 0.0 or not np.isfinite(vertex_mass):
        raise SystemError(f"vertex_mass must be positive and finite, got {vertex_mass!r}")
    if damping < 0.0 or not np.isfinite(damping):
        raise SystemError(f"damping must be non-negative and finite, got {damping!r}")
    spring_k = np.asarray(spring_k, dtype=np.float64)
    if spring_k.shape != (mesh.n_springs,):
        raise SystemError(
            f"expected {mesh.n_springs} spring stiffnesses, got {spring_k.shape[0]}"
        )
    if np.any(spring_k < 0.0) or not np.all(np.isfinite(spring_k)):
        raise SystemError("spring stiffnesses must be finite and non-negative")

    free_vertices = np.flatnonzero(~mesh.pin_mask).astype(np.int64)
    alpha = 1.0 / (dt * dt)
    gamma = 1.0 + damping / dt

    return FreeSystem(
        mesh=mesh,
        spring_k=spring_k,
        vertex_mass=float(vertex_mass),
        alpha=float(alpha),
        gamma=float(gamma),
        free_vertices=free_vertices,
    )
