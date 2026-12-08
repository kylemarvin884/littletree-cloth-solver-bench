"""Deterministic regular-grid mass-spring cloth topology.

Vertex ``(row, col)`` has index ``row * cols + col``. Row 0 is the top edge of
the cloth, so the cloth hangs downwards along negative ``y``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

STRUCTURAL = 0
SHEAR = 1
BENDING = 2
SPRING_KIND_NAMES: tuple[str, str, str] = ("structural", "shear", "bending")

# Five-colouring of the grid graph with distance-1 and distance-2 axis edges
# and both distance-(1,1) shear diagonals. The linear colour
# ``(row + 2 * col) mod 5`` changes along every edge direction, so each colour
# class is an independent set and Gauss-Seidel can update it in place with
# vectorised arithmetic.
COLOR_COUNT = 5


@dataclass(frozen=True)
class Mesh:
    """Static cloth geometry and spring topology.

    All arrays are indexed by spring for ``springs_*``/``rest_length`` and by
    vertex for the remaining fields.
    """

    rows: int
    cols: int
    spacing: float
    positions: np.ndarray  # (n, 3) rest positions, float64
    pin_mask: np.ndarray  # (n,) bool
    springs_i: np.ndarray  # (s,) int64, first endpoint
    springs_j: np.ndarray  # (s,) int64, second endpoint
    spring_kind: np.ndarray  # (s,) int8, one of STRUCTURAL/SHEAR/BENDING
    rest_length: np.ndarray  # (s,) float64
    color: np.ndarray  # (n,) int8 in [0, COLOR_COUNT)
    idx_i3: np.ndarray  # (s, 3) int64, flat dof indices of endpoint i
    idx_j3: np.ndarray  # (s, 3) int64, flat dof indices of endpoint j

    @property
    def n_vertices(self) -> int:
        return int(self.positions.shape[0])

    @property
    def n_springs(self) -> int:
        return int(self.springs_i.shape[0])

    @property
    def free_mask(self) -> np.ndarray:
        return ~self.pin_mask

    @property
    def n_free(self) -> int:
        return int(np.count_nonzero(self.free_mask))

    def spring_counts(self) -> dict[str, int]:
        """Number of springs per kind, in a stable key order."""
        counts = {name: 0 for name in SPRING_KIND_NAMES}
        for kind in self.spring_kind:
            counts[SPRING_KIND_NAMES[int(kind)]] += 1
        return counts


def expected_spring_counts(rows: int, cols: int) -> dict[str, int]:
    """Closed-form spring counts used by tests and validation."""
    structural = rows * (cols - 1) + (rows - 1) * cols
    shear = 2 * (rows - 1) * (cols - 1)
    bending = rows * max(cols - 2, 0) + max(rows - 2, 0) * cols
    return {"structural": structural, "shear": shear, "bending": bending}


def vertex_index(rows: int, cols: int, row: int, col: int) -> int:
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(f"grid coordinate ({row}, {col}) outside {rows}x{cols}")
    return row * cols + col


def build_mesh(
    rows: int,
    cols: int,
    spacing: float,
    pins: tuple[tuple[int, int], ...] = (),
) -> Mesh:
    """Build the mesh, spring topology and rest lengths.

    Parameters are validated by :mod:`clothbench.scene`; this function assumes a
    sane grid of at least 2x2 and a positive spacing.
    """
    if rows < 2 or cols < 2:
        raise ValueError(f"grid must be at least 2x2, got {rows}x{cols}")
    if not spacing > 0.0 or not np.isfinite(spacing):
        raise ValueError(f"spacing must be a positive finite number, got {spacing!r}")

    n = rows * cols
    rr, cc = np.meshgrid(np.arange(rows), np.arange(cols), indexing="ij")
    positions = np.stack(
        [
            cc.astype(np.float64) * spacing,
            (rows - 1 - rr).astype(np.float64) * spacing,
            np.zeros_like(cc, dtype=np.float64),
        ],
        axis=-1,
    ).reshape(n, 3)

    pin_mask = np.zeros(n, dtype=bool)
    for row, col in pins:
        pin_mask[vertex_index(rows, cols, row, col)] = True

    springs_i: list[int] = []
    springs_j: list[int] = []
    kinds: list[int] = []

    def add(a: int, b: int, kind: int) -> None:
        springs_i.append(a)
        springs_j.append(b)
        kinds.append(kind)

    for row in range(rows):
        for col in range(cols):
            base = vertex_index(rows, cols, row, col)
            if col + 1 < cols:
                add(base, base + 1, STRUCTURAL)
            if row + 1 < rows:
                add(base, base + cols, STRUCTURAL)

    for row in range(rows - 1):
        for col in range(cols - 1):
            add(
                vertex_index(rows, cols, row, col),
                vertex_index(rows, cols, row + 1, col + 1),
                SHEAR,
            )
            add(
                vertex_index(rows, cols, row + 1, col),
                vertex_index(rows, cols, row, col + 1),
                SHEAR,
            )

    for row in range(rows):
        for col in range(cols - 2):
            add(vertex_index(rows, cols, row, col), vertex_index(rows, cols, row, col + 2), BENDING)
    for row in range(rows - 2):
        for col in range(cols):
            add(vertex_index(rows, cols, row, col), vertex_index(rows, cols, row + 2, col), BENDING)

    si = np.asarray(springs_i, dtype=np.int64)
    sj = np.asarray(springs_j, dtype=np.int64)
    kind = np.asarray(kinds, dtype=np.int8)
    rest_length = np.linalg.norm(positions[si] - positions[sj], axis=1)

    comps = np.arange(3, dtype=np.int64)
    idx_i3 = 3 * si[:, None] + comps[None, :]
    idx_j3 = 3 * sj[:, None] + comps[None, :]

    color = ((rr + 2 * cc) % COLOR_COUNT).astype(np.int8).reshape(n)

    return Mesh(
        rows=rows,
        cols=cols,
        spacing=spacing,
        positions=positions,
        pin_mask=pin_mask,
        springs_i=si,
        springs_j=sj,
        spring_kind=kind,
        rest_length=rest_length,
        color=color,
        idx_i3=idx_i3,
        idx_j3=idx_j3,
    )
